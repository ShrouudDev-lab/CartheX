import os
import uuid
from datetime import timedelta

from django.conf import settings
from django.db import models, transaction
from django.utils import timezone

from .storage import private_storage


def document_path(instance, filename):
    ext = os.path.splitext(filename)[1].lower()
    return f'ids/{uuid.uuid4().hex}{ext}'  # random name: never the original filename


class SellerProfile(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'En attente de vérification'
        APPROVED = 'approved', 'Vérifié'
        REJECTED = 'rejected', 'Refusé'
        CORRECTION = 'correction', 'Corrections demandées'

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='seller_profile'
    )
    display_name = models.CharField('Nom affiché', max_length=60)
    bio = models.TextField('Présentation', max_length=500, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    docs_expire_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['created_at']

    def __str__(self):
        return f'{self.display_name} ({self.get_status_display()})'

    @property
    def is_verified(self) -> bool:
        return self.status == self.Status.APPROVED

    @property
    def can_resubmit(self) -> bool:
        return self.status in {self.Status.REJECTED, self.Status.CORRECTION}

    # ---- actions -------------------------------------------------------
    @classmethod
    @transaction.atomic
    def submit(cls, user, display_name, bio, id_front, id_back):
        """Create or resubmit an application; old documents are replaced and deleted."""
        profile, created = cls.objects.select_for_update().get_or_create(
            user=user, defaults={'display_name': display_name, 'bio': bio}
        )
        if not created:
            if not profile.can_resubmit:
                raise ValueError('Ce dossier ne peut pas être renvoyé maintenant.')
            profile.display_name, profile.bio = display_name, bio
            profile.status = cls.Status.PENDING
            profile.docs_expire_at = None
            profile.save()
            profile.delete_documents()
        SellerDocument.objects.create(profile=profile, kind=SellerDocument.Kind.ID_FRONT, file=id_front)
        SellerDocument.objects.create(profile=profile, kind=SellerDocument.Kind.ID_BACK, file=id_back)
        VerificationEvent.objects.create(
            profile=profile, kind=VerificationEvent.Kind.SUBMITTED, actor=user
        )
        return profile

    @transaction.atomic
    def decide(self, reviewer, kind, reason=''):
        """Record a review decision. Rejection and correction need a written reason."""
        K, S = VerificationEvent.Kind, self.Status
        mapping = {K.APPROVED: S.APPROVED, K.REJECTED: S.REJECTED, K.CORRECTION: S.CORRECTION}
        if kind not in mapping:
            raise ValueError('Décision inconnue.')
        # Lock the row: two moderators clicking at the same moment must not both decide.
        current = type(self).objects.select_for_update().get(pk=self.pk)
        self.status = current.status
        if self.status != S.PENDING:
            raise ValueError('Ce dossier n’est pas en attente.')
        if reviewer.pk == self.user_id:
            raise PermissionError('Vous ne pouvez pas examiner votre propre dossier.')
        if kind != K.APPROVED and not reason.strip():
            raise ValueError('Un motif est obligatoire.')
        self.status = mapping[kind]
        # Every decision starts the retention clock, including "corrections requested":
        # otherwise an abandoned file would keep someone's ID card forever.
        days = settings.ID_DOC_CORRECTION_DAYS if kind == K.CORRECTION else settings.ID_DOC_RETENTION_DAYS
        self.docs_expire_at = timezone.now() + timedelta(days=days)
        self.save(update_fields=['status', 'docs_expire_at', 'updated_at'])
        VerificationEvent.objects.create(profile=self, kind=kind, actor=reviewer, reason=reason.strip())

    def delete_documents(self):
        """Delete document rows now and their files once the transaction commits.

        Files are removed only after commit, so a failed resubmission never destroys
        the previous documents. Access logs survive: they keep a snapshot of the document.
        """
        storage_names = []
        for doc in self.documents.all():
            storage_names.append((doc.file.storage, doc.file.name))
            doc.delete()

        def _remove_files():
            for storage, name in storage_names:
                if name:
                    storage.delete(name)
        transaction.on_commit(_remove_files)


class SellerDocument(models.Model):
    class Kind(models.TextChoices):
        ID_FRONT = 'id_front', 'Pièce d’identité (recto)'
        ID_BACK = 'id_back', 'Pièce d’identité (verso)'

    profile = models.ForeignKey(SellerProfile, on_delete=models.CASCADE, related_name='documents')
    kind = models.CharField(max_length=10, choices=Kind.choices)
    file = models.FileField(upload_to=document_path, storage=private_storage)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    @property
    def extension(self):
        return os.path.splitext(self.file.name)[1].lower()

    @property
    def content_type(self):
        return {'.pdf': 'application/pdf', '.png': 'image/png'}.get(self.extension, 'image/jpeg')


class AppendOnly(models.Model):
    """Rows can be created but never edited."""

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise PermissionError('Historique en lecture seule.')
        super().save(*args, **kwargs)


class VerificationEvent(AppendOnly):
    """Append-only history: who did what to a seller file, when, and why."""

    class Kind(models.TextChoices):
        SUBMITTED = 'submitted', 'Dossier soumis'
        APPROVED = 'approved', 'Approuvé'
        REJECTED = 'rejected', 'Refusé'
        CORRECTION = 'correction', 'Corrections demandées'

    profile = models.ForeignKey(SellerProfile, on_delete=models.CASCADE, related_name='events')
    kind = models.CharField(max_length=12, choices=Kind.choices)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-id']


class DocumentAccessLog(AppendOnly):
    """Every time someone opens an ID document.

    Survives the document: when files are purged or replaced the link becomes empty,
    but the snapshot (whose file, which side, who looked, from where) stays.
    """

    document = models.ForeignKey(SellerDocument, on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name='access_logs')
    profile = models.ForeignKey(SellerProfile, on_delete=models.SET_NULL, null=True, blank=True,
                                related_name='access_logs')
    document_kind = models.CharField(max_length=10, blank=True)
    owner_username = models.CharField(max_length=150, blank=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    ip = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-id']

    @classmethod
    def record(cls, document, user, ip=None):
        return cls.objects.create(
            document=document, profile=document.profile, document_kind=document.kind,
            owner_username=document.profile.user.get_username(), user=user, ip=ip,
        )
