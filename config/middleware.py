"""Security middleware: strict headers on every response and a hard cap on request size."""
from django.conf import settings
from django.http import HttpResponse


def _csp(admin: bool) -> str:
    style = "'self' 'unsafe-inline'" if admin else "'self'"  # Django admin uses a few inline styles
    parts = [
        "default-src 'self'",
        "script-src 'self'",
        f"style-src {style}",
        "img-src 'self' data:",
        "font-src 'self'",
        "connect-src 'self'",
        "media-src 'none'",
        "object-src 'none'",
        "frame-src 'none'",
        "worker-src 'none'",
        "manifest-src 'self'",
        "base-uri 'none'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ]
    if not settings.DEBUG:
        parts.append('upgrade-insecure-requests')
    return '; '.join(parts)


PERMISSIONS_POLICY = ', '.join(f'{f}=()' for f in (
    'accelerometer', 'autoplay', 'camera', 'display-capture', 'encrypted-media', 'fullscreen',
    'geolocation', 'gyroscope', 'hid', 'magnetometer', 'microphone', 'midi', 'payment',
    'picture-in-picture', 'publickey-credentials-get', 'screen-wake-lock', 'serial', 'usb',
    'xr-spatial-tracking', 'browsing-topics',
))


class RequestSizeLimitMiddleware:
    """Refuse oversized bodies before Django spools them to disk.

    Two 5 MB ID files plus form fields fit easily; a 5 GB upload does not.
    Put the same limit in the web server (nginx: client_max_body_size 12m).
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        try:
            length = int(request.META.get('CONTENT_LENGTH') or 0)
        except ValueError:
            return HttpResponse('Requête invalide.', status=400)
        if length > settings.MAX_REQUEST_BYTES:
            return HttpResponse('Fichier trop lourd.', status=413)
        return self.get_response(request)


class SecurityHeadersMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
        self.admin_prefix = '/' + settings.ADMIN_URL

    def __call__(self, request):
        response = self.get_response(request)
        admin = request.path.startswith(self.admin_prefix)
        if response.get('Content-Type', '').startswith('text/html'):
            response.headers.setdefault('Content-Security-Policy', _csp(admin))
            response.headers.setdefault('Cross-Origin-Embedder-Policy', 'require-corp')
        response.headers.setdefault('Permissions-Policy', PERMISSIONS_POLICY)
        response.headers.setdefault('Cross-Origin-Resource-Policy', 'same-origin')
        response.headers.setdefault('X-Permitted-Cross-Domain-Policies', 'none')
        # Pages for a signed-in person must not stay in a shared computer's cache
        # (cybercafé, family PC): the back button would show their data to the next user.
        user = getattr(request, 'user', None)
        if user is not None and user.is_authenticated and 'Cache-Control' not in response.headers:
            response.headers['Cache-Control'] = 'private, no-store'
        return response
