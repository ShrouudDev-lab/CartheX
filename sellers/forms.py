import os

from django import forms
from django.conf import settings
from django.core.exceptions import ValidationError

# extension -> required first bytes of the file
SIGNATURES = {
    '.jpg': b'\xff\xd8\xff',
    '.jpeg': b'\xff\xd8\xff',
    '.png': b'\x89PNG\r\n\x1a\n',
    '.pdf': b'%PDF',
}


def validate_document(f):
    ext = os.path.splitext(f.name)[1].lower()
    if ext not in SIGNATURES:
        raise ValidationError('Formats acceptés : JPG, PNG ou PDF.')
    if f.size > settings.ID_DOC_MAX_BYTES:
        raise ValidationError('Fichier trop lourd (5 Mo maximum).')
    head = f.read(8)
    f.seek(0)
    if not head.startswith(SIGNATURES[ext]):
        raise ValidationError('Le contenu du fichier ne correspond pas à son format.')


class ApplyForm(forms.Form):
    display_name = forms.CharField(label='Nom affiché sur vos annonces', max_length=60)
    bio = forms.CharField(label='Présentation (facultatif)', max_length=500, required=False,
                          widget=forms.Textarea(attrs={'rows': 3}))
    id_front = forms.FileField(label='Pièce d’identité — recto', validators=[validate_document],
                               help_text='JPG, PNG ou PDF, 5 Mo maximum.')
    id_back = forms.FileField(label='Pièce d’identité — verso', validators=[validate_document])


class DecisionForm(forms.Form):
    CHOICES = [
        ('approved', 'Approuver'),
        ('correction', 'Demander des corrections'),
        ('rejected', 'Refuser'),
    ]
    decision = forms.ChoiceField(choices=CHOICES, widget=forms.RadioSelect, label='Décision')
    reason = forms.CharField(label='Motif (obligatoire sauf approbation)', required=False,
                             widget=forms.Textarea(attrs={'rows': 3}))

    def clean(self):
        data = super().clean()
        if data.get('decision') in {'rejected', 'correction'} and not (data.get('reason') or '').strip():
            self.add_error('reason', 'Un motif est obligatoire pour ce choix.')
        return data
