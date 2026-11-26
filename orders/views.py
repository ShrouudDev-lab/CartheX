from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts import security
from listings.models import Listing
from listings.places import closest_governorate
from listings.views import safe_next

from .forms import ActionForm, ReserveForm, ReviewForm
from .models import Order, OrderError, Review

ACTION_DONE = {
    'confirm': 'Commande confirmée. Le vendeur peut préparer l’envoi.',
    'ship': 'Commande marquée comme expédiée.',
    'deliver': 'Commande livrée. L’article est vendu.',
    'received': 'Merci ! Vous pouvez maintenant laisser un avis sur le vendeur.',
    'cancel': 'Commande annulée. L’article est de nouveau en vente.',
}


@login_required
def reserve(request, listing_pk):
    listing = get_object_or_404(Listing.objects.public().select_related('seller__seller_profile'), pk=listing_pk)
    user = request.user
    if not user.can_order:
        messages.error(request, 'Vérifiez votre téléphone pour pouvoir commander (paiement à la livraison).')
        return redirect('accounts:verify_phone' if user.phone else listing.get_absolute_url())
    if listing.seller_id == user.pk:
        messages.error(request, 'C’est votre propre annonce.')
        return redirect(listing)
    if not listing.can_be_ordered:
        messages.error(request, 'Cet article est déjà réservé.')
        return redirect(listing)
    initial = {'full_name': user.get_full_name() or '', 'city': closest_governorate(user.city)}
    form = ReserveForm(request.POST or None, initial=initial)
    if request.method == 'POST' and form.is_valid():
        if not security.consume('order_day', str(user.pk), settings.ORDER_LIMITS['per_user_day'], 86400):
            messages.error(request, 'Trop de commandes aujourd’hui. Réessayez demain.')
            return redirect(listing)
        try:
            order = Order.reserve(listing, user, **form.cleaned_data)
        except OrderError as e:
            messages.error(request, str(e))
            return redirect(listing)
        except IntegrityError:  # two buyers in the same instant: the database keeps one
            messages.error(request, 'Cet article vient d’être réservé par quelqu’un d’autre.')
            return redirect(listing)
        messages.success(request, f'Article réservé ({order.reference}). Un agent CartheX va vous appeler pour confirmer.')
        return redirect(order)
    return render(request, 'orders/reserve.html', {'listing': listing, 'form': form})


@login_required
def my_orders(request):
    orders = Order.objects.filter(buyer=request.user).select_related('listing', 'seller__seller_profile').prefetch_related('listing__photos')
    return render(request, 'orders/list.html', {'orders': orders, 'mode': 'buyer'})


@login_required
def my_sales(request):
    orders = Order.objects.filter(seller=request.user).select_related('listing', 'buyer').prefetch_related('listing__photos')
    return render(request, 'orders/list.html', {'orders': orders, 'mode': 'seller'})


def _order_for(request, pk):
    order = get_object_or_404(Order.objects.select_related('listing', 'buyer', 'seller', 'seller__seller_profile'), pk=pk)
    u = request.user
    if u.pk not in (order.buyer_id, order.seller_id) and not (u.can_handle_orders or u.is_admin):
        raise Http404
    return order


@login_required
def detail(request, pk):
    order = _order_for(request, pk)
    review = Review.objects.filter(order=order).first()
    can_review = (order.status == Order.Status.DELIVERED and order.buyer_id == request.user.pk and review is None)
    return render(request, 'orders/detail.html', {
        'order': order, 'events': order.events.select_related('actor'),
        'actions': order.allowed_actions(request.user), 'show_address': order.address_visible_to(request.user),
        'review': review, 'review_form': ReviewForm() if can_review else None,
        'role': 'buyer' if order.buyer_id == request.user.pk else 'seller' if order.seller_id == request.user.pk else 'staff',
    })


@login_required
@require_POST
def action(request, pk):
    order = _order_for(request, pk)
    form = ActionForm(request.POST)
    back = safe_next(request, order.get_absolute_url())
    if not form.is_valid():
        messages.error(request, 'Action invalide.')
        return redirect(back)
    act = form.cleaned_data['action']
    try:
        order.apply(request.user, act, form.cleaned_data['reason'])
    except PermissionError:
        messages.error(request, 'Vous ne pouvez pas faire cette action sur cette commande.')
    except OrderError as e:
        messages.error(request, str(e))
    else:
        messages.success(request, ACTION_DONE[act])
    return redirect(back)


@login_required
@require_POST
def review(request, pk):
    order = get_object_or_404(Order, pk=pk, buyer=request.user)
    if order.status != Order.Status.DELIVERED or Review.objects.filter(order=order).exists():
        messages.error(request, 'Avis impossible pour cette commande.')
        return redirect(order)
    form = ReviewForm(request.POST)
    if form.is_valid():
        r = form.save(commit=False)
        r.order, r.author, r.seller = order, request.user, order.seller
        try:
            r.save()
        except IntegrityError:
            pass
        else:
            messages.success(request, 'Merci pour votre avis. Il apparaît sur la page du vendeur.')
    else:
        messages.error(request, 'Choisissez une note de 1 à 5.')
    return redirect(order)
