import os
import uuid

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Count, Q
from django.urls import reverse

from .places import GOVERNORATE_CHOICES


def photo_path(instance, filename):
    ext = os.path.splitext(filename)[1].lower() or '.jpg'
    return f'listings/{uuid.uuid4().hex}{ext}'  # random name: never the uploader's filename


def thumb_path(instance, filename):
    return f'listings/t/{uuid.uuid4().hex}.jpg'


class Category(models.Model):
    name = models.CharField(max_length=60, unique=True)
    slug = models.SlugField(max_length=60, unique=True)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['position', 'name']
        verbose_name = 'catégorie'

    def __str__(self):
        return self.name


class ListingQuerySet(models.QuerySet):
    def public(self):
        """What buyers may see: published by an active, verified seller and not withdrawn."""
        return self.filter(
            status__in=[Listing.Status.ACTIVE, Listing.Status.RESERVED],
            seller__is_active=True,
            seller__seller_profile__status='approved',
        )

    def for_cards(self):
        return (self.select_related('category', 'seller', 'seller__seller_profile')
                .prefetch_related('photos')
                .annotate(like_total=Count('likes', distinct=True)))


class Listing(models.Model):
    class Status(models.TextChoices):
        ACTIVE = 'active', 'En vente'
        RESERVED = 'reserved', 'Réservé'
        SOLD = 'sold', 'Vendu'
        ARCHIVED = 'archived', 'Retiré par le vendeur'
        HIDDEN = 'hidden', 'Retiré par la modération'

    class Condition(models.TextChoices):
        NEW = 'new', 'Neuf, jamais servi'
        LIKE_NEW = 'like_new', 'Comme neuf'
        GOOD = 'good', 'Bon état'
        FAIR = 'fair', 'État correct, traces d’usage'
        PARTS = 'parts', 'Pour pièces / à réparer'

    seller = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='listings')
    title = models.CharField('Titre', max_length=80)
    description = models.TextField('Description', max_length=2000)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name='listings', verbose_name='Catégorie')
    condition = models.CharField('État', max_length=10, choices=Condition.choices)
    # Tunisian dinar has 3 decimals (millimes). One unit per listing: there is no quantity.
    price = models.DecimalField('Prix (DT)', max_digits=10, decimal_places=3,
                                validators=[MinValueValidator(1), MaxValueValidator(500000)])
    city = models.CharField('Gouvernorat', max_length=30, choices=GOVERNORATE_CHOICES, default='Gafsa')
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)
    moderation_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ListingQuerySet.as_manager()

    class Meta:
        ordering = ['-created_at', '-id']
        verbose_name = 'annonce'
        indexes = [models.Index(fields=['status', '-created_at']), models.Index(fields=['city', 'status'])]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse('listings:detail', args=[self.pk])

    @property
    def cover(self):
        photos = list(self.photos.all())
        return photos[0] if photos else None

    @property
    def is_public(self) -> bool:
        return (self.status in {self.Status.ACTIVE, self.Status.RESERVED}
                and self.seller.is_active and self.seller.is_verified_seller)

    @property
    def can_be_ordered(self) -> bool:
        return self.status == self.Status.ACTIVE and self.is_public

    @property
    def editable(self) -> bool:
        # No changes while a buyer holds it: the price they accepted must not move.
        return self.status == self.Status.ACTIVE


class ListingPhoto(models.Model):
    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, related_name='photos')
    image = models.ImageField(upload_to=photo_path)
    thumb = models.ImageField(upload_to=thumb_path)
    width = models.PositiveIntegerField(default=0)
    height = models.PositiveIntegerField(default=0)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['position', 'id']

    def delete_files(self):
        for f in (self.image, self.thumb):
            if f:
                f.storage.delete(f.name)


class Like(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='likes')
    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, related_name='likes')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['user', 'listing'], name='one_like_per_user')]
        ordering = ['-created_at']


class CommentQuerySet(models.QuerySet):
    def visible(self):
        return self.filter(hidden=False)


class Comment(models.Model):
    """Public question or remark under a listing. The seller's replies are marked as such."""

    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, related_name='comments')
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='comments')
    body = models.TextField('Commentaire', max_length=600)
    hidden = models.BooleanField(default=False)
    hidden_reason = models.CharField(max_length=200, blank=True)
    hidden_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                                  blank=True, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    objects = CommentQuerySet.as_manager()

    class Meta:
        ordering = ['created_at', 'id']
        verbose_name = 'commentaire'

    @property
    def by_seller(self) -> bool:
        return self.author_id == self.listing.seller_id


def liked_ids(user, listings):
    if not user.is_authenticated:
        return set()
    ids = [x.pk for x in listings]
    return set(Like.objects.filter(user=user, listing_id__in=ids).values_list('listing_id', flat=True))
