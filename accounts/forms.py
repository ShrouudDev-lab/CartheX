from django import forms
from django.conf import settings
from django.contrib.auth.forms import AuthenticationForm, PasswordResetForm, UserCreationForm
from django.core.exceptions import ValidationError

from . import security
from .models import User, canonical_phone_validator, normalize_phone

LOCKED_MSG = 'Trop de tentatives. Réessayez dans 15 minutes.'


class RegisterForm(UserCreationForm):
    phone = forms.CharField(
        label='Téléphone', max_length=20,
        help_text='Numéro tunisien à 8 chiffres. Un code SMS vous sera envoyé.',
        widget=forms.TextInput(attrs={'inputmode': 'tel', 'autocomplete': 'tel-national', 'placeholder': '22 123 456'}),
    )
    email = forms.EmailField(label='E-mail', required=False,
                             widget=forms.EmailInput(attrs={'autocomplete': 'email'}))

    class Meta:
        model = User
        fields = ('username', 'email', 'phone', 'password1', 'password2')

    def clean_username(self):
        username = super().clean_username()
        name = security.clean_text(username)
        if name != username:
            raise ValidationError('Le nom d’utilisateur contient des caractères invisibles.')
        if security.looks_official(name):
            raise ValidationError('Ce nom est réservé.')
        # "Amen" and "amen" must not be two different people.
        if User.objects.filter(username__iexact=name).exists():
            raise ValidationError('Ce nom d’utilisateur est déjà pris.')
        return name

    def clean_phone(self):
        phone = normalize_phone(self.cleaned_data['phone'])
        canonical_phone_validator(phone)
        # Only a verified number is reserved: an unverified sign-up cannot squat it.
        if User.objects.filter(phone=phone, phone_verified=True).exists():
            raise ValidationError('Ce numéro est déjà utilisé.')
        return phone


class LoginForm(AuthenticationForm):
    """Shows a clear message while locked. The lock itself lives in ThrottledModelBackend."""

    error_messages = {
        # Same message whether the account exists or not: no username enumeration.
        'invalid_login': 'Nom d’utilisateur ou mot de passe incorrect. Attention aux majuscules.',
        'inactive': 'Ce compte est désactivé.',
    }

    def clean(self):
        if security.login_locked(self.request, self.data.get('username')):
            raise ValidationError(LOCKED_MSG, code='locked')
        return super().clean()


class ThrottledPasswordResetForm(PasswordResetForm):
    def __init__(self, *args, request=None, **kwargs):
        self.request = request
        super().__init__(*args, **kwargs)

    def clean(self):
        data = super().clean()
        ip = security.client_ip(self.request)
        email = (data.get('email') or '').lower()
        L = settings.RESET_LIMITS
        if not (security.consume('reset_ip', ip, L['per_ip'], 3600)
                and security.consume('reset_email', email, L['per_email'], 3600)):
            raise ValidationError('Trop de demandes. Réessayez dans une heure.')
        return data


class CodeForm(forms.Form):
    code = forms.RegexField(
        r'^\d{6}$', label='Code reçu par SMS', max_length=6,
        error_messages={'invalid': 'Le code contient 6 chiffres.'},
        widget=forms.TextInput(attrs={'inputmode': 'numeric', 'autocomplete': 'one-time-code',
                                      'pattern': r'\d{6}', 'placeholder': '••••••'}),
    )
