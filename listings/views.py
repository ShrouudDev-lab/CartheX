from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Avg, Count
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from accounts import security

from .forms import CatalogueForm, CommentForm, ListingForm
from .images import save_photos
from .models import Category, Comment, Like, Listing, liked_ids

PER_PAGE = 24


def safe_next(request, fallback):
    nxt = request.POST.get('next') or request.GET.get('next')
    if nxt and url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()},
                                               require_https=request.is_secure()):
        return nxt
    return fallback


def verified_seller_required(view):
    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        if not request.user.is_verified_seller:
            messages.error(request, 'Seuls les vendeurs vérifiés peuvent publier. Faites d’abord vérifier votre identité.')
            return redirect('sellers:apply' if not getattr(request.user, 'seller_profile', None) else 'sellers:status')
        return view(request, *args, **kwargs)
    return wrapper


def seller_rating(seller):
    from orders.models import Review
    agg = Review.objects.filter(seller=seller, hidden=False).aggregate(avg=Avg('rating'), n=Count('id'))
    return {'avg': agg['avg'], 'count': agg['n']}


# ---------------------------------------------------------------- catalogue
def catalogue(request):
    form = CatalogueForm(request.GET or None)
    qs = Listing.objects.public().for_cards()
    qs = form.filtered(qs) if request.GET else qs.order_by('-created_at', '-id')
    page = Paginator(qs, PER_PAGE).get_page(request.GET.get('page'))
    params = request.GET.copy()
    params.pop('page', None)
    return render(request, 'listings/catalogue.html', {
        'form': form, 'page': page, 'listings': page.object_list,
        'liked': liked_ids(request.user, page.object_list),
        'categories': Category.objects.annotate(n=Count('listings')).order_by('position'),
        'querystring': params.urlencode(), 'total': page.paginator.count,
    })


def detail(request, pk):
    listing = get_object_or_404(Listing.objects.select_related('category', 'seller', 'seller__seller_profile'), pk=pk)
    user = request.user
    owner = user.is_authenticated and listing.seller_id == user.pk
    staff = user.is_authenticated and user.is_reviewer
    if not (listing.is_public or owner or staff):
        raise Http404
    comments = listing.comments.select_related('author', 'author__seller_profile')
    if not staff:
        comments = comments.visible()
    my_order = None
    if user.is_authenticated:
        from orders.models import Order
        my_order = Order.objects.filter(listing=listing, buyer=user).exclude(status=Order.Status.CANCELLED).first()
    similar = (Listing.objects.public().for_cards().filter(category=listing.category, status=Listing.Status.ACTIVE)
               .exclude(pk=listing.pk)[:4])
    return render(request, 'listings/detail.html', {
        'listing': listing, 'photos': listing.photos.all(), 'comments': comments,
        'comment_form': CommentForm(), 'owner': owner, 'staff': staff,
        'liked': user.is_authenticated and Like.objects.filter(user=user, listing=listing).exists(),
        'like_count': listing.likes.count(), 'rating': seller_rating(listing.seller),
        'similar': similar, 'similar_liked': liked_ids(user, similar), 'my_order': my_order,
    })


# ---------------------------------------------------------------- seller side
@verified_seller_required
def create(request):
    form = ListingForm(request.POST or None, request.FILES or None,
                       initial={'city': _default_city(request.user)})
    if request.method == 'POST' and form.is_valid():
        if not security.consume('listing_day', str(request.user.pk), settings.LISTING_LIMITS['per_user_day'], 86400):
            messages.error(request, 'Vous avez publié beaucoup d’annonces aujourd’hui. Réessayez demain.')
            return redirect('listings:mine')
        with transaction.atomic():
            listing = form.save(commit=False)
            listing.seller = request.user
            listing.save()
            save_photos(listing, form.cleaned_data['photos'])
        messages.success(request, 'Annonce publiée. Elle est visible dans le catalogue.')
        return redirect(listing)
    return render(request, 'listings/form.html', {'form': form, 'creating': True})


def _default_city(user):
    from .places import closest_governorate
    return closest_governorate(user.city)


@login_required
def edit(request, pk):
    listing = get_object_or_404(Listing, pk=pk, seller=request.user)
    if not listing.editable:
        messages.error(request, 'Cette annonce ne peut plus être modifiée (réservée, vendue ou retirée).')
        return redirect(listing)
    form = ListingForm(request.POST or None, request.FILES or None, instance=listing, editing=True)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            locked = Listing.objects.select_for_update().get(pk=pk)
            if not locked.editable:  # a buyer reserved it while the seller was typing
                messages.error(request, 'Un acheteur vient de réserver cet article : modification annulée.')
                return redirect(listing)
            form.save()
            if form.cleaned_data['photos']:
                old = list(listing.photos.all())
                for p in old:
                    p.delete()
                transaction.on_commit(lambda: [p.delete_files() for p in old])
                save_photos(listing, form.cleaned_data['photos'])
        messages.success(request, 'Annonce mise à jour.')
        return redirect(listing)
    return render(request, 'listings/form.html', {'form': form, 'listing': listing, 'creating': False})


@login_required
@require_POST
def archive(request, pk):
    with transaction.atomic():
        listing = get_object_or_404(Listing.objects.select_for_update(), pk=pk, seller=request.user)
        if listing.status != Listing.Status.ACTIVE:
            messages.error(request, 'Seule une annonce en vente peut être retirée. Annulez d’abord la réservation.')
            return redirect(listing)
        listing.status = Listing.Status.ARCHIVED
        listing.save(update_fields=['status', 'updated_at'])
    messages.success(request, 'Annonce retirée du catalogue.')
    return redirect('listings:mine')


@login_required
@require_POST
def republish(request, pk):
    if not request.user.is_verified_seller:
        raise PermissionDenied
    with transaction.atomic():
        listing = get_object_or_404(Listing.objects.select_for_update(), pk=pk, seller=request.user)
        if listing.status != Listing.Status.ARCHIVED:
            messages.error(request, 'Cette annonce ne peut pas être remise en vente.')
            return redirect('listings:mine')
        listing.status = Listing.Status.ACTIVE
        listing.save(update_fields=['status', 'updated_at'])
    messages.success(request, 'Annonce remise en vente.')
    return redirect(listing)


@login_required
def mine(request):
    listings = (Listing.objects.filter(seller=request.user).select_related('category')
                .prefetch_related('photos').annotate(like_total=Count('likes', distinct=True),
                                                     comment_total=Count('comments', distinct=True)))
    counts = {s: 0 for s in Listing.Status.values}
    for x in listings:
        counts[x.status] += 1
    return render(request, 'listings/mine.html', {'listings': listings, 'counts': counts})


# ---------------------------------------------------------------- social
@login_required
@require_POST
def like(request, pk):
    listing = get_object_or_404(Listing.objects.public(), pk=pk)
    if not security.consume('like_hour', str(request.user.pk), settings.LIKE_LIMITS['per_user_hour'], 3600):
        messages.error(request, 'Trop d’actions. Réessayez dans un moment.')
        return redirect(safe_next(request, listing.get_absolute_url()))
    deleted, _ = Like.objects.filter(user=request.user, listing=listing).delete()
    if not deleted:
        try:
            Like.objects.create(user=request.user, listing=listing)
        except IntegrityError:  # double click
            pass
    return redirect(safe_next(request, listing.get_absolute_url()))


@login_required
def favorites(request):
    listings = (Listing.objects.filter(likes__user=request.user).public().for_cards()
                .order_by('-likes__created_at'))
    return render(request, 'listings/favorites.html', {'listings': listings, 'liked': {x.pk for x in listings}})


@login_required
@require_POST
def comment(request, pk):
    listing = get_object_or_404(Listing.objects.public(), pk=pk)
    url = listing.get_absolute_url() + '#commentaires'
    if not request.user.phone_verified and listing.seller_id != request.user.pk:
        messages.error(request, 'Vérifiez votre téléphone pour commenter.')
        return redirect(url)
    form = CommentForm(request.POST)
    if not form.is_valid():
        messages.error(request, ' '.join(form.errors.get('body', ['Commentaire invalide.'])))
        return redirect(url)
    if not security.consume('comment_10min', str(request.user.pk), settings.COMMENT_LIMITS['per_user_10min'], 600):
        messages.error(request, 'Trop de commentaires d’affilée. Réessayez dans quelques minutes.')
        return redirect(url)
    Comment.objects.create(listing=listing, author=request.user, body=form.cleaned_data['body'])
    messages.success(request, 'Commentaire publié.')
    return redirect(url)


@login_required
@require_POST
def comment_delete(request, pk):
    c = get_object_or_404(Comment, pk=pk, author=request.user)
    url = c.listing.get_absolute_url() + '#commentaires'
    c.delete()
    messages.success(request, 'Commentaire supprimé.')
    return redirect(url)
