"""Small JSON REST API for listings (mini-project DevOps).

Reads are public. Writes use HTTP Basic auth (stateless, so no cookie/CSRF is involved) and are
restricted to verified sellers acting on their own listings. Over the network, serve it behind HTTPS.
"""
import base64
import binascii
import json

from django import forms
from django.contrib.auth import authenticate
from django.db import connection
from django.db.models import ProtectedError, Q
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from .models import Category, Listing
from .places import GOVERNORATE_CHOICES


def _err(status, message, **extra):
    return JsonResponse({'error': message, **extra}, status=status)


def _basic_user(request):
    header = request.META.get('HTTP_AUTHORIZATION', '')
    scheme, _, token = header.partition(' ')
    if scheme.lower() != 'basic' or not token:
        return None
    try:
        username, _, password = base64.b64decode(token).decode('utf-8').partition(':')
    except (binascii.Error, UnicodeDecodeError):
        return None
    return authenticate(request, username=username, password=password)


def _body(request):
    try:
        data = json.loads(request.body or b'{}')
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def serialize(listing):
    return {
        'id': listing.pk,
        'title': listing.title,
        'description': listing.description,
        'category': {'id': listing.category_id, 'name': listing.category.name},
        'condition': listing.condition,
        'condition_label': listing.get_condition_display(),
        'price': f'{listing.price:.3f}',
        'city': listing.city,
        'status': listing.status,
        'seller': listing.seller.username,
        'created_at': listing.created_at.isoformat(),
    }


class ListingAPIForm(forms.ModelForm):
    class Meta:
        model = Listing
        fields = ['title', 'description', 'category', 'condition', 'price', 'city']


def _form_errors(form):
    return {field: [e['message'] for e in errs] for field, errs in form.errors.get_json_data().items()}


@require_http_methods(['GET'])
def health(request):
    with connection.cursor() as cursor:
        cursor.execute('SELECT 1')
    return JsonResponse({'status': 'ok', 'database': connection.vendor})


@require_http_methods(['GET'])
def categories(request):
    return JsonResponse({'results': [{'id': c.pk, 'name': c.name} for c in Category.objects.all()],
                         'cities': [c for c, _ in GOVERNORATE_CHOICES],
                         'conditions': [{'value': v, 'label': l} for v, l in Listing.Condition.choices]})


@csrf_exempt
@require_http_methods(['GET', 'POST'])
def collection(request):
    if request.method == 'GET':
        qs = Listing.objects.public().select_related('category', 'seller')
        q = request.GET.get('q', '').strip()
        if q:
            qs = qs.filter(Q(title__icontains=q) | Q(description__icontains=q))
        if request.GET.get('category', '').isdigit():
            qs = qs.filter(category_id=int(request.GET['category']))
        return JsonResponse({'results': [serialize(x) for x in qs[:100]]})

    user = _basic_user(request)
    if user is None:
        return _err(401, 'Authentication required (HTTP Basic).')
    if not user.is_verified_seller:
        return _err(403, 'Only verified sellers can publish listings.')
    today = timezone.localdate()
    if Listing.objects.filter(seller=user, created_at__date=today).count() >= 20:
        return _err(429, 'Daily listing limit reached.')
    data = _body(request)
    if data is None:
        return _err(400, 'Body must be a JSON object.')
    form = ListingAPIForm(data)
    if not form.is_valid():
        return _err(400, 'Invalid data.', fields=_form_errors(form))
    listing = form.save(commit=False)
    listing.seller = user
    listing.save()
    return JsonResponse(serialize(listing), status=201)


@csrf_exempt
@require_http_methods(['GET', 'PUT', 'PATCH', 'DELETE'])
def item(request, pk):
    if request.method == 'GET':
        listing = Listing.objects.public().select_related('category', 'seller').filter(pk=pk).first()
        if not listing:
            return _err(404, 'Listing not found.')
        return JsonResponse(serialize(listing))

    user = _basic_user(request)
    if user is None:
        return _err(401, 'Authentication required (HTTP Basic).')
    listing = Listing.objects.select_related('category', 'seller').filter(pk=pk, seller=user).first()
    if not listing:  # same answer for "missing" and "someone else's": nothing leaks
        return _err(404, 'Listing not found.')

    if request.method == 'DELETE':
        try:
            listing.delete()
        except ProtectedError:
            return _err(409, 'This listing has orders and cannot be deleted. Withdraw it instead.')
        return JsonResponse({}, status=204)

    if not listing.editable:
        return _err(409, 'A listing can only be changed while it is on sale.')
    data = _body(request)
    if data is None:
        return _err(400, 'Body must be a JSON object.')
    if request.method == 'PATCH':  # partial update: keep current values for omitted fields
        current = {'title': listing.title, 'description': listing.description, 'category': listing.category_id,
                   'condition': listing.condition, 'price': listing.price, 'city': listing.city}
        data = {**current, **data}
    form = ListingAPIForm(data, instance=listing)
    if not form.is_valid():
        return _err(400, 'Invalid data.', fields=_form_errors(form))
    return JsonResponse(serialize(form.save()))


@csrf_exempt
@require_http_methods(['GET'])
def me(request):
    user = _basic_user(request)
    if user is None:
        return _err(401, 'Authentication required (HTTP Basic).')
    return JsonResponse({'username': user.username, 'is_verified_seller': user.is_verified_seller})
