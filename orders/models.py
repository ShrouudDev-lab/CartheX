"""Reservation of the single unit, then cash on delivery (COD).

    pending ──(agent calls the buyer)──> confirmed ──(seller sends)──> shipped ──> delivered
       └───────────────── cancelled <───────────────┘ (refused at the door, too)

The listing follows the order: reserved while an order is open, sold once delivered,
back on sale when the order is cancelled.
"""
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, transaction
from django.urls import reverse


class OrderError(Exception):
    pass


class Order(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'En attente de confirmation'
        CONFIRMED = 'confirmed', 'Confirmée par téléphone'
        SHIPPED = 'shipped', 'Expédiée'
        DELIVERED = 'delivered', 'Livrée et payée'
        CANCELLED = 'cancelled', 'Annulée'

    OPEN = ('pending', 'confirmed', 'shipped')

    listing = models.ForeignKey('listings.Listing', on_delete=models.PROTECT, related_name='orders')
    buyer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='orders')
    seller = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='sales')
    # Snapshots: what the buyer accepted stays true even if the listing changes later.
    title = models.CharField(max_length=80)
    price = models.DecimalField(max_digits=10, decimal_places=3)
    full_name = models.CharField('Nom complet', max_length=80)
    phone = models.CharField(max_length=14)
    city = models.CharField('Gouvernorat', max_length=30)
    address = models.CharField('Adresse de livraison', max_length=200)
    note = models.CharField('Indication pour le livreur', max_length=200, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    cancel_reason = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at', '-id']
        verbose_name = 'commande'
        constraints = [
            # Database-level guarantee: one unit, so at most one open order per listing.
            models.UniqueConstraint(fields=['listing'], condition=models.Q(status__in=['pending', 'confirmed', 'shipped']),
                                    name='one_open_order_per_listing'),
        ]

    def __str__(self):
        return f'Commande #{self.pk} — {self.title}'

    def get_absolute_url(self):
        return reverse('orders:detail', args=[self.pk])

    @property
    def is_open(self):
        return self.status in self.OPEN

    @property
    def reference(self):
        return f'CX-{self.pk:06d}'

    def address_visible_to(self, user) -> bool:
        """The seller sees the full address only once the buyer confirmed by phone."""
        if user.pk == self.buyer_id or user.can_handle_orders or user.is_admin:
            return True
        return user.pk == self.seller_id and self.status in {self.Status.CONFIRMED, self.Status.SHIPPED, self.Status.DELIVERED}

    # ---------------------------------------------------------------- creation
    @classmethod
    def reserve(cls, listing, buyer, *, full_name, city, address, note=''):
        from listings.models import Listing

        with transaction.atomic():
            locked = Listing.objects.select_for_update().select_related('seller').get(pk=listing.pk)
            if not buyer.can_order:
                raise OrderError('Vérifiez votre téléphone avant de commander.')
            if locked.seller_id == buyer.pk:
                raise OrderError('Vous ne pouvez pas commander votre propre article.')
            if not locked.can_be_ordered:
                raise OrderError('Cet article vient d’être réservé par quelqu’un d’autre ou n’est plus en vente.')
            open_count = cls.objects.select_for_update().filter(buyer=buyer, status__in=cls.OPEN).count()
            if open_count >= settings.ORDER_MAX_OPEN_PER_BUYER:
                raise OrderError(f'Vous avez déjà {open_count} commandes en cours. Attendez leur livraison avant d’en passer une autre.')
            order = cls.objects.create(
                listing=locked, buyer=buyer, seller=locked.seller, title=locked.title, price=locked.price,
                full_name=full_name, phone=buyer.phone, city=city, address=address, note=note,
            )
            locked.status = Listing.Status.RESERVED
            locked.save(update_fields=['status', 'updated_at'])
            OrderEvent.objects.create(order=order, status=order.status, actor=buyer, note='Article réservé')
        return order

    # ---------------------------------------------------------------- transitions
    ACTIONS = {
        # action: (allowed from, new status, label)
        'confirm': (('pending',), 'confirmed', 'Confirmée avec l’acheteur par téléphone'),
        'ship': (('confirmed',), 'shipped', 'Remise au livreur'),
        'deliver': (('confirmed', 'shipped'), 'delivered', 'Livrée, paiement reçu'),
        'received': (('shipped',), 'delivered', 'Reçue par l’acheteur'),
        'cancel': (('pending', 'confirmed', 'shipped'), 'cancelled', 'Annulée'),
    }

    def allowed_actions(self, user):
        """Which buttons this person gets on this order."""
        if not user.is_authenticated or not user.is_active:
            return []
        acts = []
        agent = user.can_handle_orders
        if agent and user.pk not in (self.buyer_id, self.seller_id):
            acts += [a for a in ('confirm', 'deliver', 'cancel') if self.status in self.ACTIONS[a][0]]
        if user.pk == self.seller_id:
            if self.status == 'confirmed':
                acts.append('ship')
            if self.status in ('pending', 'confirmed'):
                acts.append('cancel')
        if user.pk == self.buyer_id:
            if self.status == 'shipped':
                acts.append('received')
            if self.status == 'pending':
                acts.append('cancel')
        return list(dict.fromkeys(acts))

    def apply(self, user, action, reason=''):
        from listings.models import Listing

        reason = (reason or '').strip()
        with transaction.atomic():
            order = type(self).objects.select_for_update().get(pk=self.pk)
            if action not in order.allowed_actions(user):
                raise PermissionError('Action non autorisée sur cette commande.')
            sources, target, label = self.ACTIONS[action]
            if order.status not in sources:
                raise OrderError('Cette commande a déjà changé de statut.')
            if action == 'cancel' and user.pk != order.buyer_id and not reason:
                raise OrderError('Indiquez le motif de l’annulation.')
            order.status = target
            if action == 'cancel':
                order.cancel_reason = reason or 'Annulée par l’acheteur'
            order.save(update_fields=['status', 'cancel_reason', 'updated_at'])
            listing = Listing.objects.select_for_update().get(pk=order.listing_id)
            if target == 'delivered':
                listing.status = Listing.Status.SOLD
            elif target == 'cancelled' and listing.status == Listing.Status.RESERVED:
                listing.status = Listing.Status.ACTIVE
            listing.save(update_fields=['status', 'updated_at'])
            OrderEvent.objects.create(order=order, status=target, actor=user, note=reason or label)
        self.status, self.cancel_reason = order.status, order.cancel_reason
        return order

    @classmethod
    def cancel_open_for_listing(cls, listing, actor, reason):
        """Moderation removed the listing: release any buyer holding it."""
        with transaction.atomic():
            for order in cls.objects.select_for_update().filter(listing=listing, status__in=cls.OPEN):
                order.status = cls.Status.CANCELLED
                order.cancel_reason = reason
                order.save(update_fields=['status', 'cancel_reason', 'updated_at'])
                OrderEvent.objects.create(order=order, status=order.status, actor=actor, note=reason)


class OrderEvent(models.Model):
    """Append-only history of an order."""

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='events')
    status = models.CharField(max_length=10, choices=Order.Status.choices)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    note = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-id']

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise PermissionError('Historique en lecture seule.')
        super().save(*args, **kwargs)


class Review(models.Model):
    """The buyer rates the seller once the order is delivered. One review per order."""

    order = models.OneToOneField(Order, on_delete=models.CASCADE, related_name='review')
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='reviews_written')
    seller = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='reviews')
    rating = models.PositiveSmallIntegerField('Note', validators=[MinValueValidator(1), MaxValueValidator(5)])
    comment = models.TextField('Votre avis', max_length=600, blank=True)
    hidden = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'avis'
        verbose_name_plural = 'avis'
        constraints = [models.CheckConstraint(condition=models.Q(rating__gte=1, rating__lte=5), name='rating_1_to_5')]
