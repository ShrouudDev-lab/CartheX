from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from functools import wraps

from accounts.security import client_ip

from .forms import ApplyForm, DecisionForm
from .models import DocumentAccessLog, SellerDocument, SellerProfile

User = get_user_model()
Status = SellerProfile.Status


def reviewer_required(view):
    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        if not request.user.is_reviewer:
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return wrapper


@login_required
def apply(request):
    user = request.user
    if not user.phone_verified:
        messages.error(request, 'Vérifiez d’abord votre téléphone.')
        return redirect('accounts:verify_phone')
    profile = getattr(user, 'seller_profile', None)
    if profile and not profile.can_resubmit:
        return redirect('sellers:status')
    initial = {'display_name': profile.display_name, 'bio': profile.bio} if profile else {}
    form = ApplyForm(request.POST or None, request.FILES or None, initial=initial)
    if request.method == 'POST' and form.is_valid():
        try:
            SellerProfile.submit(user, **form.cleaned_data)
        except ValueError as e:  # e.g. double click: the first submission already went through
            messages.error(request, str(e))
            return redirect('sellers:status')
        messages.success(request, 'Dossier envoyé. Un modérateur va l’examiner.')
        return redirect('sellers:status')
    return render(request, 'sellers/apply.html', {
        'form': form, 'profile': profile, 'retention_days': settings.ID_DOC_RETENTION_DAYS,
    })


@login_required
def status(request):
    profile = getattr(request.user, 'seller_profile', None)
    if not profile:
        return redirect('sellers:apply')
    return render(request, 'sellers/status.html', {'profile': profile, 'events': profile.events.select_related('actor')})


@reviewer_required
def review_list(request):
    pending = SellerProfile.objects.filter(status=Status.PENDING).select_related('user')
    return render(request, 'sellers/review_list.html', {'pending': pending})


@reviewer_required
def review_detail(request, pk):
    profile = get_object_or_404(SellerProfile.objects.select_related('user'), pk=pk)
    form = DecisionForm(request.POST or None)
    if request.method == 'POST' and profile.user_id == request.user.pk:
        raise PermissionDenied
    own = profile.user_id == request.user.pk
    if request.method == 'POST' and form.is_valid():
        try:
            profile.decide(request.user, form.cleaned_data['decision'], form.cleaned_data['reason'])
        except PermissionError:
            raise PermissionDenied
        except ValueError as e:
            messages.error(request, str(e))
        else:
            messages.success(request, 'Décision enregistrée.')
            return redirect('sellers:review_list')
    return render(request, 'sellers/review_detail.html', {
        'profile': profile, 'form': form, 'own': own,
        'documents': profile.documents.all(), 'events': profile.events.select_related('actor'),
    })


@login_required
def document_download(request, pk):
    doc = get_object_or_404(SellerDocument.objects.select_related('profile'), pk=pk)
    if doc.profile.user_id != request.user.pk and not request.user.is_reviewer:
        raise Http404  # do not reveal that the document exists
    try:
        handle = doc.file.open('rb')
    except FileNotFoundError:
        raise Http404
    DocumentAccessLog.record(doc, request.user, client_ip(request))
    response = FileResponse(handle, content_type=doc.content_type)
    response['Content-Disposition'] = f'inline; filename="document-{doc.pk}{doc.extension}"'
    response['Cache-Control'] = 'private, no-store, max-age=0'
    response['X-Content-Type-Options'] = 'nosniff'
    response['Referrer-Policy'] = 'no-referrer'
    response['X-Robots-Tag'] = 'noindex, nofollow, noarchive'
    if doc.extension != '.pdf':
        # Even if a crafted file slipped through, it is shown as a sandboxed, script-less image.
        response['Content-Security-Policy'] = "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; sandbox"
    return response


def public_profile(request, username):
    profile = get_object_or_404(
        SellerProfile.objects.select_related('user'), user__username=username, status=Status.APPROVED
    )
    from listings.models import Listing, liked_ids
    from listings.views import seller_rating
    from orders.models import Review
    listings = list(Listing.objects.public().for_cards().filter(seller=profile.user))
    return render(request, 'sellers/profile.html', {
        'profile': profile, 'listings': listings, 'liked': liked_ids(request.user, listings),
        'rating': seller_rating(profile.user),
        'reviews': Review.objects.filter(seller=profile.user, hidden=False).select_related('author', 'order')[:20],
        'sold': Listing.objects.filter(seller=profile.user, status=Listing.Status.SOLD).count(),
    })
