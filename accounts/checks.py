"""Deployment checks: `python manage.py check --deploy` fails loudly on unsafe production settings."""
from django.conf import settings
from django.core.checks import Error, Tags, Warning, register


@register(Tags.security, deploy=True)
def carthex_deploy_checks(app_configs, **kwargs):
    issues = []
    backend = settings.CACHES['default']['BACKEND']
    if backend.endswith('LocMemCache'):
        issues.append(Warning(
            'Rate limits use a per-process memory cache.',
            hint='Set REDIS_URL so all workers share login / SMS counters.', id='carthex.W001'))
    if settings.SMS_BACKEND.endswith('ConsoleSMSBackend'):
        issues.append(Error(
            'SMS codes are printed to the console, not sent.',
            hint='Set SMS_BACKEND to a real provider before going live.', id='carthex.E001'))
    if settings.EMAIL_BACKEND.endswith('console.EmailBackend'):
        issues.append(Warning(
            'Password-reset e-mails are printed to the console.',
            hint='Set EMAIL_BACKEND (and SMTP settings).', id='carthex.W002'))
    if settings.ADMIN_URL == 'admin/':
        issues.append(Warning(
            'The admin lives at the default /admin/ path that every bot scans.',
            hint='Set DJANGO_ADMIN_URL to a private path, e.g. "gestion-7f3k/".', id='carthex.W003'))
    return issues
