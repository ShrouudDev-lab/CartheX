from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from .forms import CodeForm, RegisterForm
from .models import PhoneVerification
from .sms import send_sms


def home(request):
    return render(request, 'home.html')


def _send_code(request, user) -> bool:
    if not user.phone:
        return False
    if PhoneVerification.sends_in_last_hour(user) >= settings.PHONE_CODE_MAX_SENDS_PER_HOUR:
        messages.error(request, 'Trop de codes demandés. Réessayez dans une heure.')
        return False
    _, code = PhoneVerification.issue(user)
    send_sms(user.phone, f'CartheX : votre code de vérification est {code}. Valable {settings.PHONE_CODE_TTL_MINUTES} min.')
    return True


def register(request):
    if request.user.is_authenticated:
        return redirect('home')
    form = RegisterForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        login(request, user)
        _send_code(request, user)
        messages.success(request, 'Compte créé. Entrez le code reçu par SMS.')
        return redirect('accounts:verify_phone')
    return render(request, 'accounts/register.html', {'form': form})


@login_required
def verify_phone(request):
    user = request.user
    if user.phone_verified or not user.phone:
        return redirect('home')
    form = CodeForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        record = user.phone_codes.filter(phone=user.phone, used=False).first()
        if record and record.verify(form.cleaned_data['code']):
            user.phone_verified = True
            user.save(update_fields=['phone_verified'])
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
