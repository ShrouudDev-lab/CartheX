from django import forms
from django.contrib.auth.forms import UserCreationForm

from .models import User, normalize_phone, phone_validator


class RegisterForm(UserCreationForm):
    phone = forms.CharField(
        label='Téléphone', max_length=24,
        help_text='Numéro tunisien à 8 chiffres. Un code SMS vous sera envoyé.',
    )
    email = forms.EmailField(label='E-mail', required=False)

    class Meta:
        model = User
        fields = ('username', 'email', 'phone', 'password1', 'password2')

    def clean_phone(self):
        phone = normalize_phone(self.cleaned_data['phone'])  # accepts spaces, dots, dashes
        phone_validator(phone)
        if User.objects.filter(phone=phone).exists():
            raise forms.ValidationError('Ce numéro est déjà utilisé.')
        return phone


class CodeForm(forms.Form):
    code = forms.RegexField(
        r'^\d{6}$', label='Code reçu par SMS', max_length=6,
        error_messages={'invalid': 'Le code contient 6 chiffres.'},
    )
