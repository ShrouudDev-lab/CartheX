import io
import os
import re

from django import forms
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import InMemoryUploadedFile

from accounts.security import clean_text, looks_official

# extension -> required first bytes of the file
SIGNATURES = {
    '.jpg': b'\xff\xd8\xff',
    '.jpeg': b'\xff\xd8\xff',
    '.png': b'\x89PNG\r\n\x1a\n',
    '.pdf': b'%PDF-',
}

# PDF names that run code, open links/files or hide attachments. An ID scan needs none of them.
PDF_ACTIVE = re.compile(rb'/(JavaScript|JS|Launch|OpenAction|AA|EmbeddedFile|RichMedia|XFA|SubmitForm|ImportData|GoToR|GoToE)\b')


def _check_basics(f):
    ext = os.path.splitext(f.name)[1].lower()
    if ext not in SIGNATURES:
        raise ValidationError('Formats acceptés : JPG, PNG ou PDF.')
    if f.size > settings.ID_DOC_MAX_BYTES:
        raise ValidationError('Fichier trop lourd (5 Mo maximum).')
    f.seek(0)
    head = f.read(8)
    f.seek(0)
    if not head.startswith(SIGNATURES[ext]):
        raise ValidationError('Le contenu du fichier ne correspond pas à son format.')
    return ext


def _reencode_image(f, ext):
    """Decode and re-encode the picture.

    - drops EXIF/XMP metadata (GPS position of the seller's home, phone model…)
    - destroys anything appended or hidden in the file (polyglots, scripts)
    - refuses decompression bombs and broken files
    """
    from PIL import Image, ImageOps, UnidentifiedImageError

    Image.MAX_IMAGE_PIXELS = settings.ID_DOC_MAX_PIXELS
    try:
        with Image.open(f) as probe:
            probe.verify()
        f.seek(0)
        with Image.open(f) as img:
            if img.format not in {'JPEG', 'PNG'}:
                raise ValidationError('Le contenu du fichier ne correspond pas à son format.')
            if img.width * img.height > settings.ID_DOC_MAX_PIXELS:
                raise ValidationError('Image trop grande.')
            img = ImageOps.exif_transpose(img)
            out = io.BytesIO()
            if ext == '.png':
                img = img.convert('RGBA' if 'A' in img.getbands() else 'RGB')
                img.save(out, format='PNG', optimize=True)
                ctype = 'image/png'
            else:
                img.convert('RGB').save(out, format='JPEG', quality=90, optimize=True)
                ctype = 'image/jpeg'
    except ValidationError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError, ValueError):
        raise ValidationError('Image illisible ou corrompue.')
    size = out.tell()
    out.seek(0)
    return InMemoryUploadedFile(out, 'file', f'document{ext}', ctype, size, None)


def _check_pdf(f):
    f.seek(0)
    data = f.read()
    f.seek(0)
    if b'%%EOF' not in data[-2048:]:
        raise ValidationError('PDF incomplet ou corrompu.')
    # Note: names hidden inside compressed object streams are not seen here; reviewers still
    # open PDFs in the browser's sandboxed viewer, never in a desktop reader.
    if PDF_ACTIVE.search(data):
        raise ValidationError('Ce PDF contient du contenu actif (scripts, liens ou pièces jointes). Envoyez une photo ou un scan simple.')
    return f


def clean_document(f):
    ext = _check_basics(f)
    if ext == '.pdf':
        return _check_pdf(f)
    return _reencode_image(f, ext)


def validate_document(f):
    """Kept for callers that only need yes/no validation."""
    clean_document(f)


class DocumentField(forms.FileField):
    def clean(self, data, initial=None):
        f = super().clean(data, initial)
        return clean_document(f) if f else f


class ApplyForm(forms.Form):
    display_name = forms.CharField(label='Nom affiché sur vos annonces', max_length=60)
    bio = forms.CharField(label='Présentation (facultatif)', max_length=500, required=False,
                          widget=forms.Textarea(attrs={'rows': 3}))
    id_front = DocumentField(label='Pièce d’identité — recto',
                             help_text='Les quatre coins de la carte visibles, texte lisible. La position GPS de la photo est supprimée.',
                             widget=forms.ClearableFileInput(attrs={'accept': '.jpg,.jpeg,.png,.pdf'}))
    id_back = DocumentField(label='Pièce d’identité — verso',
                            widget=forms.ClearableFileInput(attrs={'accept': '.jpg,.jpeg,.png,.pdf'}))

    def clean_display_name(self):
        name = clean_text(self.cleaned_data['display_name'])
        if len(name) < 2:
            raise ValidationError('Nom trop court.')
        if looks_official(name):
            raise ValidationError('Ce nom pourrait faire croire à un compte officiel CartheX.')
        return name

    def clean_bio(self):
        return clean_text(self.cleaned_data.get('bio', ''), multiline=True)


class DecisionForm(forms.Form):
    CHOICES = [
        ('approved', 'Approuver'),
        ('correction', 'Demander des corrections'),
        ('rejected', 'Refuser'),
    ]
    decision = forms.ChoiceField(choices=CHOICES, widget=forms.RadioSelect, label='Décision')
    reason = forms.CharField(label='Motif (obligatoire sauf approbation)', required=False, max_length=1000,
                             widget=forms.Textarea(attrs={'rows': 3}))

    def clean_reason(self):
        return clean_text(self.cleaned_data.get('reason', ''), multiline=True)

    def clean(self):
        data = super().clean()
        if data.get('decision') in {'rejected', 'correction'} and not (data.get('reason') or '').strip():
            self.add_error('reason', 'Un motif est obligatoire pour ce choix.')
        return data
