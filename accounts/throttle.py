"""Small cache-based throttling helpers (no extra dependency)."""
import logging

from django.core.cache import cache

log = logging.getLogger('carthex.security')


def client_ip(request):
    # REMOTE_ADDR only. Behind a reverse proxy, configure the proxy/WSGI server to set it correctly;
    # never trust X-Forwarded-For blindly.
    return request.META.get('REMOTE_ADDR', 'unknown')


def is_blocked(key, limit):
    return cache.get(key, 0) >= limit


def hit(key, window):
    """Count one event; the window starts at the first event."""
    if cache.add(key, 1, window):
        return 1
    try:
        return cache.incr(key)
    except ValueError:  # expired between add and incr
        cache.set(key, 1, window)
        return 1


def reset(key):
    cache.delete(key)
