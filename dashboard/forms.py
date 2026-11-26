from django import forms
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError

from accounts.security import clean_text

User = get_user_model()


class RoleForm(forms.Form):
    role = forms.ChoiceField(label='Rôle')

    def __init__(self, *args, actor=None, **kwargs):
        super().__init__(*args, **kwargs)
        choices = list(User.Role.choices)
        if not (actor and actor.is_superuser):
            # Only a superuser can create another administrator: no privilege chain.
            choices = [c for c in choices if c[0] != User.Role.ADMIN]
        self.fields['role'].choices = choices


class ReasonForm(forms.Form):
    reason = forms.CharField(label='Motif', max_length=300,
                             widget=forms.TextInput(attrs={'placeholder': 'Motif (obligatoire)'}))

    def clean_reason(self):
        v = clean_text(self.cleaned_data['reason'])
        if len(v) < 3:
            raise ValidationError('Motif trop court.')
        return v
