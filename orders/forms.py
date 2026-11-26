from django import forms
from django.core.exceptions import ValidationError

from accounts.security import clean_text
from listings.places import GOVERNORATE_CHOICES

from .models import Review


class ReserveForm(forms.Form):
    full_name = forms.CharField(label='Nom complet', max_length=80)
    city = forms.ChoiceField(label='Gouvernorat', choices=GOVERNORATE_CHOICES)
    address = forms.CharField(label='Adresse de livraison', max_length=200,
                              help_text='Rue, numéro, quartier, délégation.')
    note = forms.CharField(label='Indication pour le livreur (facultatif)', max_length=200, required=False,
                           widget=forms.TextInput(attrs={'placeholder': 'Ex. à côté de la pharmacie, 2e étage'}))

    def clean_full_name(self):
        v = clean_text(self.cleaned_data['full_name'])
        if len(v) < 3:
            raise ValidationError('Nom trop court.')
        return v

    def clean_address(self):
        v = clean_text(self.cleaned_data['address'])
        if len(v) < 6:
            raise ValidationError('Adresse trop courte pour le livreur.')
        return v

    def clean_note(self):
        return clean_text(self.cleaned_data.get('note', ''))


class ActionForm(forms.Form):
    action = forms.ChoiceField(choices=[(a, a) for a in ('confirm', 'ship', 'deliver', 'received', 'cancel')])
    reason = forms.CharField(required=False, max_length=300)

    def clean_reason(self):
        return clean_text(self.cleaned_data.get('reason', ''))


class ReviewForm(forms.ModelForm):
    rating = forms.TypedChoiceField(label='Note', coerce=int, widget=forms.RadioSelect,
                                    choices=[(5, '5 — Excellent'), (4, '4 — Très bien'), (3, '3 — Correct'),
                                             (2, '2 — Décevant'), (1, '1 — À éviter')])

    class Meta:
        model = Review
        fields = ['rating', 'comment']
        widgets = {'comment': forms.Textarea(attrs={'rows': 3, 'maxlength': 600,
                                                    'placeholder': 'L’article était-il conforme ? Le vendeur était-il réactif ?'})}

    def clean_comment(self):
        return clean_text(self.cleaned_data.get('comment', ''), multiline=True)
