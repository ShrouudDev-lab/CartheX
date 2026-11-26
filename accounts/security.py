"""Security helpers: client IP, cache-based rate limits, login throttling, text sanitising.

Rate limits use Django's cache. LocMemCache works for one process (development);
in production set REDIS_URL so every worker shares the same counters.
"""
import hashlib
import logging
import unicodedata

from django.conf import settings
from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.signals import user_logged_in, user_login_failed
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.dispatch import receiver

log = logging.getLogger('carthex.security')


# ---------------------------------------------------------------- client IP
def client_ip(request) -> str:
    """REMOTE_ADDR, or the right-most untrusted X-Forwarded-For hop behind N trusted proxies.

    Never trust X-Forwarded-For blindly: a client can send any value it likes.
    """
    if request is None:
        return 'unknown'
    hops = getattr(settings, 'TRUSTED_PROXY_COUNT', 0)
    if hops:
        chain = [p.strip() for p in request.META.get('HTTP_X_FORWARDED_FOR', '').split(',') if p.strip()]
        if len(chain) >= hops:
            return chain[-hops]
    return request.META.get('REMOTE_ADDR', 'unknown')


# ---------------------------------------------------------------- rate limits
def _key(scope: str, ident: str) -> str:
    digest = hashlib.sha256(f'{scope}:{ident}'.encode()).hexdigest()[:32]
    return f'rl:{scope}:{digest}'


def count(scope: str, ident: str) -> int:
    return cache.get(_key(scope, ident), 0)


def hit(scope: str, ident: str, window: int) -> int:
    """Add one event in a fixed window; return the new total."""
    key = _key(scope, ident)
    if cache.add(key, 1, timeout=window):
        return 1
    try:
        return cache.incr(key)
    except ValueError:  # expired between add() and incr()
        cache.add(key, 1, timeout=window)
        return 1


def reset(scope: str, ident: str) -> None:
    cache.delete(_key(scope, ident))


def limited(scope: str, ident: str, limit: int) -> bool:
    return count(scope, ident) >= limit


def consume(scope: str, ident: str, limit: int, window: int) -> bool:
    """True if the action is allowed (and counts it); False once the limit is reached."""
    if limited(scope, ident, limit):
        log.warning('rate limit %s reached for %s', scope, ident if scope.endswith('ip') else '<redacted>')
        return False
    hit(scope, ident, window)
    return True


# ---------------------------------------------------------------- login throttling
LOGIN_WINDOW = 15 * 60


def _login_idents(request, username):
    ip = client_ip(request)
    user = (username or '').strip().lower()
    return ip, user, f'{ip}|{user}'


def login_locked(request, username) -> bool:
    ip, user, pair = _login_idents(request, username)
    L = settings.LOGIN_LIMITS
    return (limited('login_pair', pair, L['per_ip_user'])
            or limited('login_ip', ip, L['per_ip'])
            or limited('login_user', user, L['per_user']))


class ThrottledModelBackend(ModelBackend):
    """ModelBackend that refuses to check passwords while an IP or account is locked.

    It sits in AUTHENTICATION_BACKENDS, so the admin login is protected too.
    """

    def authenticate(self, request, username=None, password=None, **kwargs):
        if username is None:
            username = kwargs.get(self.get_user_model_field())
        if login_locked(request, username):
            raise PermissionDenied  # stops the backend chain; Django reports a failed login
        return super().authenticate(request, username=username, password=password, **kwargs)

    @staticmethod
    def get_user_model_field():
        from django.contrib.auth import get_user_model
        return get_user_model().USERNAME_FIELD


@receiver(user_login_failed)
def _on_login_failed(sender, credentials, request=None, **kwargs):
    ip, user, pair = _login_idents(request, credentials.get('username'))
    hit('login_pair', pair, LOGIN_WINDOW)
    hit('login_ip', ip, LOGIN_WINDOW)
    hit('login_user', user, 60 * 60)
    log.warning('failed login from %s', ip)


@receiver(user_logged_in)
def _on_login(sender, request, user, **kwargs):
    ip, name, pair = _login_idents(request, user.get_username())
    reset('login_pair', pair)
    # Staff sessions are short: a stolen reviewer session can open ID documents.
    if getattr(user, 'is_reviewer', False) or user.is_staff:
        request.session.set_expiry(settings.STAFF_SESSION_SECONDS)


# ---------------------------------------------------------------- text sanitising
# Bidi overrides / isolates and zero-width characters let people disguise names
# ("‮nimda" displays as "admin"). They have no place in names or short bios.
_BIDI = {'‪', '‫', '‬', '‭', '‮', '⁦', '⁧', '⁨', '⁩',
         '​', '‌', '‍', '‎', '‏', '⁠', '﻿'}


def clean_text(value: str, *, multiline: bool = False) -> str:
    value = unicodedata.normalize('NFKC', value or '')
    out = []
    for ch in value:
        if ch in _BIDI:
            continue
        if multiline and ch in '\n\t':
            out.append(ch)
            continue
        if unicodedata.category(ch) in {'Cc', 'Cf', 'Co', 'Cs'}:
            continue
        out.append(ch)
    return ''.join(out).strip()


RESERVED_WORDS = ('carthex', 'admin', 'moderat', 'modérat', 'support', 'officiel', 'official', 'staff', 'root', 'système', 'system')


def looks_official(value: str) -> bool:
    folded = ''.join(c for c in unicodedata.normalize('NFKD', value.casefold()) if not unicodedata.combining(c))
    folded = ''.join(c for c in folded if c.isalnum())
    return any(w.replace('é', 'e') in folded for w in RESERVED_WORDS)
