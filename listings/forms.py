from decimal import Decimal

from django import forms
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db.models import Q

from accounts.security import clean_text, looks_official

from .images import ACCEPT, process_photo
from .models import Category, Comment, Listing
from .places import GOVERNORATE_CHOICES


class MultiplePhotoInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class PhotosField(forms.FileField):
    widget = MultiplePhotoInput

    def __init__(self, *args, **kwargs):
        kwargs.setdefault('widget', MultiplePhotoInput(attrs={'accept': ACCEPT, 'multiple': True}))
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        files = [f for f in (data if isinstance(data, (list, tuple)) else [data]) if f]
        if not files:
            if self.required:
                raise ValidationError('Ajoutez au moins une photo.')
            return []
        if len(files) > settings.LISTING_MAX_PHOTOS:
            raise ValidationError(f'{settings.LISTING_MAX_PHOTOS} photos maximum.')  # read at request time
        processed, errors = [], []
        for f in files:
            super().clean(f, initial)
            try:
                processed.append(process_photo(f))
            except ValidationError as e:
                errors.append(f'{f.name[:40]} : {e.messages[0]}')
        if errors:
            raise ValidationError(errors)
        return processed


class ListingForm(forms.ModelForm):
    photos = PhotosField(
        label='Photos', required=True,
        help_text=f'1 à {settings.LISTING_MAX_PHOTOS} photos, JPG, PNG ou WebP, 4 Mo chacune. La première sert de couverture. '
                  'La position GPS et les infos du téléphone sont supprimées.')

    class Meta:
        model = Listing
        fields = ['title', 'category', 'condition', 'price', 'city', 'description']
        widgets = {
            'description': forms.Textarea(attrs={'rows': 6, 'maxlength': 2000}),
            'title': forms.TextInput(attrs={'maxlength': 80, 'placeholder': 'Ex. iPhone 12, 128 Go, bleu'}),
            'price': forms.NumberInput(attrs={'min': 1, 'step': '0.001', 'inputmode': 'decimal'}),
        }
        help_texts = {
            'description': 'État réel, défauts, accessoires fournis. Pas de numéro de téléphone : les acheteurs réservent sur CartheX.',
            'price': 'Prix final payé à la livraison, en dinars.',
        }

    def __init__(self, *args, editing=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['category'].queryset = Category.objects.all()
        self.fields['category'].empty_label = 'Choisir…'
        self.fields['condition'].choices = [('', 'Choisir…')] + list(Listing.Condition.choices)
        if editing:
            self.fields['photos'].required = False
            self.fields['photos'].label = 'Remplacer les photos (facultatif)'
            self.fields['photos'].help_text = 'Si vous choisissez de nouvelles photos, elles remplacent toutes les anciennes.'

    def clean_title(self):
        title = clean_text(self.cleaned_data['title'])
        if len(title) < 4:
            raise ValidationError('Titre trop court.')
        if looks_official(title):
            raise ValidationError('Ce titre pourrait faire croire à une annonce officielle CartheX.')
        return title

    def clean_description(self):
        text = clean_text(self.cleaned_data['description'], multiline=True)
        if len(text) < 15:
            raise ValidationError('Décrivez l’article en quelques phrases (15 caractères minimum).')
        return text

    def clean_price(self):
        price = self.cleaned_data['price']
        return price.quantize(Decimal('0.001'))


class CommentForm(forms.ModelForm):
    class Meta:
        model = Comment
        fields = ['body']
        labels = {'body': 'Votre commentaire'}
        widgets = {'body': forms.Textarea(attrs={'rows': 3, 'maxlength': 600,
                                                 'placeholder': 'Une question sur l’article ? Le vendeur vous répond ici.'})}

    def clean_body(self):
        body = clean_text(self.cleaned_data['body'], multiline=True)
        if len(body) < 2:
            raise ValidationError('Commentaire vide.')
        return body


SORTS = [
    ('recent', 'Plus récentes'),
    ('price_asc', 'Prix croissant'),
    ('price_desc', 'Prix décroissant'),
    ('popular', 'Plus aimées'),
]


class CatalogueForm(forms.Form):
    """GET filters. Invalid values are ignored, never an error page."""

    q = forms.CharField(label='Rechercher', required=False, max_length=80,
                        widget=forms.TextInput(attrs={'type': 'search', 'placeholder': 'Téléphone, vélo, canapé…'}))
    categorie = forms.ModelChoiceField(label='Catégorie', queryset=Category.objects.all(), required=False,
                                       to_field_name='slug', empty_label='Toutes')
    ville = forms.ChoiceField(label='Gouvernorat', required=False, choices=[('', 'Toute la Tunisie')] + GOVERNORATE_CHOICES)
    etat = forms.ChoiceField(label='État', required=False, choices=[('', 'Tous')] + list(Listing.Condition.choices))
    prix_min = forms.DecimalField(label='Prix min.', required=False, min_value=0, max_digits=10, decimal_places=3,
                                  widget=forms.NumberInput(attrs={'placeholder': '0', 'min': 0}))
    prix_max = forms.DecimalField(label='Prix max.', required=False, min_value=0, max_digits=10, decimal_places=3,
                                  widget=forms.NumberInput(attrs={'placeholder': 'Max', 'min': 0}))
    tri = forms.ChoiceField(label='Trier', required=False, choices=SORTS)
    dispo = forms.BooleanField(label='Disponibles seulement', required=False)

    def filtered(self, qs):
        self.is_valid()
        data = self.cleaned_data  # Django keeps only the fields that validated
        q = clean_text(data.get('q') or '')
        for word in q.split()[:6]:
            qs = qs.filter(Q(title__icontains=word) | Q(description__icontains=word)
                           | Q(category__name__icontains=word))
        if data.get('categorie'):
            qs = qs.filter(category=data['categorie'])
        if data.get('ville'):
            qs = qs.filter(city=data['ville'])
        if data.get('etat'):
            qs = qs.filter(condition=data['etat'])
        if data.get('prix_min') is not None:
            qs = qs.filter(price__gte=data['prix_min'])
        if data.get('prix_max') is not None:
            qs = qs.filter(price__lte=data['prix_max'])
        if data.get('dispo'):
            qs = qs.filter(status=Listing.Status.ACTIVE)
        order = {
            'price_asc': ['price', '-id'], 'price_desc': ['-price', '-id'],
            'popular': ['-like_total', '-created_at'],
        }.get(data.get('tri') or 'recent', ['-created_at', '-id'])
        return qs.order_by(*order)

    @property
    def active_filters(self) -> int:
        if not self.is_bound or not hasattr(self, 'cleaned_data'):
            return 0
        return sum(1 for k in ('categorie', 'ville', 'etat', 'prix_min', 'prix_max', 'dispo')
                   if self.cleaned_data.get(k) not in (None, '', False))
