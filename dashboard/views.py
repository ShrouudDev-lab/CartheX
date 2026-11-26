from datetime import timedelta
from functools import wraps

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncDate
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.security import clean_text
from listings.models import Comment, Listing
from listings.views import safe_next
from orders.models import Order, Review
from sellers.models import SellerProfile

from .forms import ReasonForm, RoleForm
from .models import ModerationAction

User = get_user_model()
K = ModerationAction.Kind


def _gate(check):
    def deco(view):
        @wraps(view)
        @login_required
        def wrapper(request, *args, **kwargs):
            if not check(request.user):
                raise PermissionDenied
            return view(request, *args, **kwargs)
        return wrapper
    return deco


dashboard_required = _gate(lambda u: u.has_dashboard)
moderator_required = _gate(lambda u: u.is_reviewer)
admin_required = _gate(lambda u: u.is_admin)
orders_required = _gate(lambda u: u.can_handle_orders)


def _daily(qs, field, days=14):
    """Counts per day for the last `days` days, oldest first, zero-filled."""
    today = timezone.localdate()
    start = today - timedelta(days=days - 1)
    rows = (qs.filter(**{f'{field}__date__gte': start}).annotate(d=TruncDate(field))
            .values('d').annotate(n=Count('id')))
    counts = {r['d']: r['n'] for r in rows}
    series = [(start + timedelta(days=i), counts.get(start + timedelta(days=i), 0)) for i in range(days)]
    return _bars(series)


def _bars(series, width=560, height=150, gap=6):
    """Geometry for a small single-series SVG bar chart (no inline styles: CSP-safe)."""
    top = max([n for _, n in series] + [1])
    slot = width / len(series)
    bars = []
    for i, (day, n) in enumerate(series):
        h = 0 if n == 0 else max(4, round((height - 24) * n / top))
        bars.append({
            'x': round(i * slot + gap / 2, 1), 'w': round(slot - gap, 1), 'y': height - 20 - h, 'h': h,
            'n': n, 'day': day, 'label': i in (0, len(series) // 2, len(series) - 1),
            'tx': round(i * slot + slot / 2, 1),
        })
    return {'bars': bars, 'total': sum(n for _, n in series), 'max': top, 'width': width, 'height': height,
            'base': height - 20, 'label_y': height - 4}


@dashboard_required
def overview(request):
    u = request.user
    now = timezone.now()
    month_start = timezone.localtime(now).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    delivered_month = Order.objects.filter(status=Order.Status.DELIVERED, updated_at__gte=month_start)
    kpis = {
        'members': User.objects.filter(is_active=True).count(),
        'members_week': User.objects.filter(date_joined__gte=now - timedelta(days=7)).count(),
        'phones': User.objects.filter(phone_verified=True).count(),
        'sellers': SellerProfile.objects.filter(status=SellerProfile.Status.APPROVED).count(),
        'sellers_pending': SellerProfile.objects.filter(status=SellerProfile.Status.PENDING).count(),
        'listings': Listing.objects.public().count(),
        'listings_week': Listing.objects.filter(created_at__gte=now - timedelta(days=7)).count(),
        'orders_pending': Order.objects.filter(status=Order.Status.PENDING).count(),
        'orders_open': Order.objects.filter(status__in=Order.OPEN).count(),
        'delivered_month': delivered_month.count(),
        'gmv_month': delivered_month.aggregate(s=Sum('price'))['s'] or 0,
        'comments_week': Comment.objects.filter(created_at__gte=now - timedelta(days=7)).count(),
    }
    ctx = {
        'kpis': kpis, 'section': 'overview',
        'signups': _daily(User.objects.all(), 'date_joined'),
        'orders_chart': _daily(Order.objects.all(), 'created_at'),
        'pending_sellers': SellerProfile.objects.filter(status=SellerProfile.Status.PENDING).select_related('user')[:5] if u.is_reviewer else [],
        'pending_orders': Order.objects.filter(status=Order.Status.PENDING).select_related('buyer', 'seller')[:5] if u.can_handle_orders else [],
        'recent_comments': Comment.objects.select_related('author', 'listing').order_by('-created_at')[:5] if u.is_reviewer else [],
        'journal': ModerationAction.objects.select_related('actor')[:6] if u.is_admin else [],
    }
    return render(request, 'dashboard/overview.html', ctx)


# ---------------------------------------------------------------- seller files
@moderator_required
def sellers(request):
    status = request.GET.get('statut', 'pending')
    qs = SellerProfile.objects.select_related('user').annotate(n_listings=Count('user__listings'))
    if status in SellerProfile.Status.values:
        qs = qs.filter(status=status)
    q = clean_text(request.GET.get('q', ''))[:60]
    if q:
        qs = qs.filter(Q(display_name__icontains=q) | Q(user__username__icontains=q))
    counts = dict(SellerProfile.objects.values_list('status').annotate(n=Count('id')))
    page = Paginator(qs.order_by('updated_at' if status == 'pending' else '-updated_at'), 30).get_page(request.GET.get('page'))
    return render(request, 'dashboard/sellers.html', {
        'section': 'sellers', 'page': page, 'status': status, 'q': q, 'counts': counts,
        'statuses': SellerProfile.Status.choices,
    })


# ---------------------------------------------------------------- users
@admin_required
def users(request):
    qs = User.objects.select_related('seller_profile').annotate(
        n_listings=Count('listings', distinct=True), n_orders=Count('orders', distinct=True)).order_by('-date_joined')
    q = clean_text(request.GET.get('q', ''))[:60]
    if q:
        qs = qs.filter(Q(username__icontains=q) | Q(phone__icontains=q) | Q(email__icontains=q))
    role = request.GET.get('role', '')
    if role in User.Role.values:
        qs = qs.filter(role=role)
    state = request.GET.get('etat', '')
    if state == 'suspendu':
        qs = qs.filter(is_active=False)
    elif state == 'non_verifie':
        qs = qs.filter(phone_verified=False, is_active=True)
    elif state == 'vendeur':
        qs = qs.filter(seller_profile__status='approved')
    page = Paginator(qs, 30).get_page(request.GET.get('page'))
    return render(request, 'dashboard/users.html', {
        'section': 'users', 'page': page, 'q': q, 'role': role, 'state': state, 'roles': User.Role.choices,
    })


def _can_manage(actor, target):
    if target.pk == actor.pk:
        return False, 'Vous ne pouvez pas modifier votre propre compte ici.'
    if target.is_superuser and not actor.is_superuser:
        return False, 'Seul un super-administrateur peut modifier ce compte.'
    if target.role == User.Role.ADMIN and not actor.is_superuser:
        return False, 'Seul un super-administrateur peut modifier un administrateur.'
    return True, ''


@admin_required
def user_detail(request, pk):
    target = get_object_or_404(User.objects.select_related('seller_profile'), pk=pk)
    ok, why = _can_manage(request.user, target)
    return render(request, 'dashboard/user_detail.html', {
        'section': 'users', 'target': target, 'can_manage': ok, 'why': why,
        'role_form': RoleForm(initial={'role': target.role}, actor=request.user),
        'reason_form': ReasonForm(),
        'listings': target.listings.order_by('-created_at')[:10],
        'orders': target.orders.order_by('-created_at')[:10],
        'sales': target.sales.order_by('-created_at')[:10],
        'actions': ModerationAction.objects.filter(target_user=target).select_related('actor')[:10],
    })


@admin_required
@require_POST
def user_role(request, pk):
    target = get_object_or_404(User, pk=pk)
    ok, why = _can_manage(request.user, target)
    form = RoleForm(request.POST, actor=request.user)
    if not ok:
        messages.error(request, why)
    elif form.is_valid() and form.cleaned_data['role'] != target.role:
        old = target.get_role_display()
        target.role = form.cleaned_data['role']
        target.save(update_fields=['role'])
        ModerationAction.log(request.user, K.ROLE, f'{target.username} : {old} → {target.get_role_display()}', target)
        messages.success(request, f'Rôle de {target.username} : {target.get_role_display()}.')
    elif not form.is_valid():
        messages.error(request, 'Rôle non autorisé.')
    return redirect('dashboard:user', pk=pk)


@admin_required
@require_POST
def user_active(request, pk):
    target = get_object_or_404(User, pk=pk)
    ok, why = _can_manage(request.user, target)
    form = ReasonForm(request.POST)
    if not ok:
        messages.error(request, why)
        return redirect('dashboard:user', pk=pk)
    if target.is_active:
        if not form.is_valid():
            messages.error(request, 'Un motif est obligatoire pour suspendre un compte.')
            return redirect('dashboard:user', pk=pk)
        target.is_active = False
        target.save(update_fields=['is_active'])
        ModerationAction.log(request.user, K.DEACTIVATE, target.username, target, form.cleaned_data['reason'])
        messages.success(request, f'Compte {target.username} suspendu : ses annonces ne sont plus visibles.')
    else:
        target.is_active = True
        target.save(update_fields=['is_active'])
        ModerationAction.log(request.user, K.REACTIVATE, target.username, target, clean_text(request.POST.get('reason', '')))
        messages.success(request, f'Compte {target.username} réactivé.')
    return redirect('dashboard:user', pk=pk)


# ---------------------------------------------------------------- listings
@moderator_required
def listings(request):
    qs = Listing.objects.select_related('seller', 'category').prefetch_related('photos').annotate(
        n_comments=Count('comments', distinct=True), n_likes=Count('likes', distinct=True))
    status = request.GET.get('statut', '')
    if status in Listing.Status.values:
        qs = qs.filter(status=status)
    q = clean_text(request.GET.get('q', ''))[:60]
    if q:
        qs = qs.filter(Q(title__icontains=q) | Q(seller__username__icontains=q))
    page = Paginator(qs, 30).get_page(request.GET.get('page'))
    return render(request, 'dashboard/listings.html', {
        'section': 'listings', 'page': page, 'status': status, 'q': q, 'statuses': Listing.Status.choices,
        'reason_form': ReasonForm(),
    })


@moderator_required
@require_POST
def listing_moderate(request, pk):
    back = safe_next(request, '/tableau-de-bord/annonces/')
    with transaction.atomic():
        listing = get_object_or_404(Listing.objects.select_for_update(), pk=pk)
        if listing.status == Listing.Status.HIDDEN:
            listing.status = Listing.Status.ACTIVE
            listing.moderation_reason = ''
            listing.save(update_fields=['status', 'moderation_reason', 'updated_at'])
            ModerationAction.log(request.user, K.RESTORE_LISTING, f'#{listing.pk} {listing.title}', listing.seller)
            messages.success(request, 'Annonce rétablie.')
            return redirect(back)
        if listing.status == Listing.Status.SOLD:
            messages.error(request, 'Une annonce vendue ne peut pas être retirée.')
            return redirect(back)
        form = ReasonForm(request.POST)
        if not form.is_valid():
            messages.error(request, 'Un motif est obligatoire pour retirer une annonce.')
            return redirect(back)
        reason = form.cleaned_data['reason']
        Order.cancel_open_for_listing(listing, request.user, f'Annonce retirée par la modération : {reason}')
        listing.status = Listing.Status.HIDDEN
        listing.moderation_reason = reason
        listing.save(update_fields=['status', 'moderation_reason', 'updated_at'])
        ModerationAction.log(request.user, K.HIDE_LISTING, f'#{listing.pk} {listing.title}', listing.seller, reason)
    messages.success(request, 'Annonce retirée du catalogue.')
    return redirect(back)


# ---------------------------------------------------------------- comments & reviews
@moderator_required
def comments(request):
    show = request.GET.get('vue', 'tous')
    qs = Comment.objects.select_related('author', 'listing', 'hidden_by').order_by('-created_at')
    if show == 'masques':
        qs = qs.filter(hidden=True)
    page = Paginator(qs, 30).get_page(request.GET.get('page'))
    return render(request, 'dashboard/comments.html', {
        'section': 'comments', 'page': page, 'show': show,
        'reviews': Review.objects.select_related('author', 'seller', 'order').order_by('-created_at')[:20],
    })


@moderator_required
@require_POST
def comment_moderate(request, pk):
    c = get_object_or_404(Comment.objects.select_related('author', 'listing'), pk=pk)
    reason = clean_text(request.POST.get('reason', ''))[:200]
    if c.hidden:
        c.hidden, c.hidden_reason, c.hidden_by = False, '', None
        kind = K.RESTORE_COMMENT
    else:
        c.hidden, c.hidden_reason, c.hidden_by = True, reason or 'Contraire aux règles', request.user
        kind = K.HIDE_COMMENT
    c.save(update_fields=['hidden', 'hidden_reason', 'hidden_by'])
    ModerationAction.log(request.user, kind, f'Commentaire de {c.author.username} sur #{c.listing_id}', c.author, reason)
    messages.success(request, 'Commentaire masqué.' if c.hidden else 'Commentaire rétabli.')
    return redirect(safe_next(request, '/tableau-de-bord/commentaires/'))


@moderator_required
@require_POST
def review_hide(request, pk):
    r = get_object_or_404(Review.objects.select_related('author'), pk=pk)
    r.hidden = not r.hidden
    r.save(update_fields=['hidden'])
    if r.hidden:
        ModerationAction.log(request.user, K.HIDE_REVIEW, f'Avis de {r.author.username} ({r.rating}/5)', r.author,
                             clean_text(request.POST.get('reason', ''))[:200])
    messages.success(request, 'Avis masqué.' if r.hidden else 'Avis rétabli.')
    return redirect('dashboard:comments')


# ---------------------------------------------------------------- COD orders
@orders_required
def orders(request):
    status = request.GET.get('statut', 'pending')
    qs = Order.objects.select_related('buyer', 'seller', 'listing')
    if status in Order.Status.values:
        qs = qs.filter(status=status)
    q = clean_text(request.GET.get('q', ''))[:60]
    if q:
        qs = qs.filter(Q(title__icontains=q) | Q(buyer__username__icontains=q) | Q(phone__icontains=q)
                       | Q(seller__username__icontains=q))
    counts = dict(Order.objects.values_list('status').annotate(n=Count('id')))
    page = Paginator(qs.order_by('created_at' if status == 'pending' else '-updated_at'), 30).get_page(request.GET.get('page'))
    for o in page.object_list:
        o.my_actions = o.allowed_actions(request.user)
    return render(request, 'dashboard/orders.html', {
        'section': 'orders', 'page': page, 'status': status, 'q': q, 'counts': counts,
        'statuses': Order.Status.choices,
    })


# ---------------------------------------------------------------- journal
@admin_required
def journal(request):
    page = Paginator(ModerationAction.objects.select_related('actor', 'target_user'), 50).get_page(request.GET.get('page'))
    return render(request, 'dashboard/journal.html', {'section': 'journal', 'page': page})
