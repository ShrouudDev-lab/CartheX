from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.cache import cache_control
from django.views.decorators.http import require_GET, require_POST

from . import security
from .forms import CodeForm, LoginForm, RegisterForm, ThrottledPasswordResetForm
from .models import PhoneVerification
from .sms import send_sms


def home(request):
    from django.db.models import Count
    from listings.models import Category, Comment, Listing, liked_ids
    from orders.models import Order

    user = request.user
    public = Listing.objects.public().for_cards()
    ctx = {'categories': Category.objects.all()}
    if not user.is_authenticated:
        latest = list(public.filter(status=Listing.Status.ACTIVE)[:10])
        ctx.update(latest=latest, liked=set())
        return render(request, 'home.html', ctx)

    from listings.places import closest_governorate
    city = closest_governorate(user.city)
    latest = list(public.filter(status=Listing.Status.ACTIVE).exclude(seller=user)[:10])
    nearby = list(public.filter(status=Listing.Status.ACTIVE, city=city).exclude(seller=user)[:4])
    popular = list(public.filter(status=Listing.Status.ACTIVE).exclude(seller=user)
                   .filter(like_total__gt=0).order_by('-like_total', '-created_at')[:4])
    favorites = list(public.filter(likes__user=user).order_by('-likes__created_at')[:4])
    open_orders = list(Order.objects.filter(buyer=user, status__in=Order.OPEN).select_related('listing')[:3])
    seller = user.is_verified_seller
    ctx.update(
        city=city, latest=latest, nearby=nearby, popular=popular, favorites=favorites,
        liked=liked_ids(user, latest + nearby + popular + favorites), open_orders=open_orders,
        to_review=Order.objects.filter(buyer=user, status=Order.Status.DELIVERED, review__isnull=True).count(),
        stats={
            'orders': Order.objects.filter(buyer=user, status__in=Order.OPEN).count(),
            'favorites': user.likes.count(),
            'listings': user.listings.filter(status__in=[Listing.Status.ACTIVE, Listing.Status.RESERVED]).count() if seller else 0,
            'sales_pending': Order.objects.filter(seller=user, status__in=Order.OPEN).count() if seller else 0,
        },
        seller=seller,
        questions=(Comment.objects.visible().filter(listing__seller=user).exclude(author=user)
                   .select_related('author', 'listing').order_by('-created_at')[:4]) if seller else [],
    )
    return render(request, 'home.html', ctx)


@login_required
def space(request):
    """Mon espace: everything a member owns in one place."""
    from listings.models import Listing
    from orders.models import Order

    user = request.user
    return render(request, 'accounts/space.html', {
        'orders': Order.objects.filter(buyer=user).select_related('listing')[:5],
        'sales': Order.objects.filter(seller=user).select_related('listing')[:5],
        'listings': user.listings.prefetch_related('photos')[:6],
        'n_listings': user.listings.exclude(status=Listing.Status.ARCHIVED).count(),
        'n_favorites': user.likes.count(),
        'n_orders': Order.objects.filter(buyer=user).count(),
        'n_sales': Order.objects.filter(seller=user).count(),
        'profile': getattr(user, 'seller_profile', None),
    })


def _sms_allowed(request, user) -> bool:
    """Every SMS costs money: cap it per account, per number, per IP and per day."""
    if PhoneVerification.sends_in_last_hour(user) >= settings.PHONE_CODE_MAX_SENDS_PER_HOUR:
        return False
    L = settings.SMS_LIMITS
    ip = security.client_ip(request)
    checks = [
        ('sms_phone', user.phone, L['per_phone_hour'], 3600),
        ('sms_ip', ip, L['per_ip_hour'], 3600),
        ('sms_global', 'all', L['global_day'], 86400),
    ]
    if any(security.limited(scope, ident, limit) for scope, ident, limit, _ in checks):
        return False
    for scope, ident, _, window in checks:
        security.hit(scope, ident, window)
    return True


def _send_code(request, user) -> bool:
    if not user.phone:
        return False
    if not _sms_allowed(request, user):
        messages.error(request, 'Trop de codes demandés. Réessayez dans une heure.')
        return False
    _, code = PhoneVerification.issue(user)
    send_sms(user.phone, f'CartheX : votre code de vérification est {code}. Valable {settings.PHONE_CODE_TTL_MINUTES} min. Ne le partagez avec personne.')
    return True


def register(request):
    if request.user.is_authenticated:
        return redirect('home')
    form = RegisterForm(request.POST or None)
    if request.method == 'POST':
        ip = security.client_ip(request)
        if security.limited('register_ip', ip, settings.REGISTER_LIMIT_PER_IP_HOUR):
            messages.error(request, 'Trop d’inscriptions depuis cette connexion. Réessayez plus tard.')
            return render(request, 'accounts/register.html', {'form': form}, status=429)
        if form.is_valid():
            security.hit('register_ip', ip, 3600)
            user = form.save()
            login(request, user, backend='accounts.security.ThrottledModelBackend')
            _send_code(request, user)
            messages.success(request, 'Compte créé. Entrez le code reçu par SMS.')
            return redirect('accounts:verify_phone')
    return render(request, 'accounts/register.html', {'form': form})


class LoginView(auth_views.LoginView):
    template_name = 'accounts/login.html'
    authentication_form = LoginForm
    redirect_authenticated_user = True


class PasswordResetView(auth_views.PasswordResetView):
    form_class = ThrottledPasswordResetForm

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), 'request': self.request}


@login_required
def verify_phone(request):
    user = request.user
    if user.phone_verified or not user.phone:
        return redirect('home')
    form = CodeForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        if not security.consume('verify_user', str(user.pk), settings.PHONE_VERIFY_MAX_PER_HOUR, 3600):
            messages.error(request, 'Trop de tentatives. Réessayez dans une heure.')
            return render(request, 'accounts/verify_phone.html', {'form': form}, status=429)
        record = user.phone_codes.filter(phone=user.phone, used=False).first()
        if record and record.verify(form.cleaned_data['code']):
            try:
                with transaction.atomic():
                    if user.phone_taken_by_other():
                        raise IntegrityError
                    user.phone_verified = True
                    user.save(update_fields=['phone_verified'])
            except IntegrityError:
                user.phone_verified = False
                messages.error(request, 'Ce numéro est déjà rattaché à un autre compte vérifié.')
                return redirect('home')
            messages.success(request, 'Téléphone vérifié. Vous pouvez commander.')
            return redirect('home')
        messages.error(request, 'Code incorrect, expiré ou trop de tentatives. Demandez un nouveau code.')
    return render(request, 'accounts/verify_phone.html', {'form': form})


@login_required
@require_POST
def resend_code(request):
    if not request.user.phone_verified and _send_code(request, request.user):
        messages.success(request, 'Nouveau code envoyé.')
    return redirect('accounts:verify_phone')


@require_GET
@cache_control(max_age=86400, public=True)
def security_txt(request):
    lines = [
        f'Contact: {settings.SECURITY_CONTACT}',
        f'Expires: {settings.SECURITY_TXT_EXPIRES}',
        'Preferred-Languages: fr, ar, en',
        f'Canonical: {request.build_absolute_uri()}',
    ]
    return HttpResponse('\n'.join(lines) + '\n', content_type='text/plain; charset=utf-8')
