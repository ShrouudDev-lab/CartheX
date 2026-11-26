from django.conf import settings
from django.db import models


class ModerationAction(models.Model):
    """Append-only journal of every staff action taken from the dashboard."""

    class Kind(models.TextChoices):
        ROLE = 'role', 'Rôle modifié'
        DEACTIVATE = 'deactivate', 'Compte suspendu'
        REACTIVATE = 'reactivate', 'Compte réactivé'
        HIDE_LISTING = 'hide_listing', 'Annonce retirée'
        RESTORE_LISTING = 'restore_listing', 'Annonce rétablie'
        HIDE_COMMENT = 'hide_comment', 'Commentaire masqué'
        RESTORE_COMMENT = 'restore_comment', 'Commentaire rétabli'
        HIDE_REVIEW = 'hide_review', 'Avis masqué'

    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    kind = models.CharField(max_length=20, choices=Kind.choices)
    target = models.CharField(max_length=200)  # snapshot label: survives deletion of the target
    target_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-id']

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise PermissionError('Journal en lecture seule.')
        super().save(*args, **kwargs)

    @classmethod
    def log(cls, actor, kind, target, target_user=None, reason=''):
        return cls.objects.create(actor=actor, kind=kind, target=str(target)[:200], target_user=target_user, reason=reason)
