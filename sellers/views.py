from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from functools import wraps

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
        SellerProfile.submit(user, **form.cleaned_data)
        messages.success(request, 'Dossier envoyé. Un modérateur va l’examiner.')
        return redirect('sellers:status')
    return render(request, 'sellers/apply.html', {'form': form, 'profile': profile})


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
    DocumentAccessLog.objects.create(document=doc, user=request.user)
    response = FileResponse(handle, content_type=doc.content_type)
    response['Content-Disposition'] = f'inline; filename="document-{doc.pk}{doc.extension}"'
    response['Cache-Control'] = 'private, no-store'
    response['X-Content-Type-Options'] = 'nosniff'
    return response


def public_profile(request, username):
    profile = get_object_or_404(
        SellerProfile.objects.select_related('user'), user__username=username, status=Status.APPROVED
    )
    return render(request, 'sellers/profile.html', {'profile': profile})
