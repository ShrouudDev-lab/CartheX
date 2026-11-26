from django.conf import settings
from django.contrib import admin
from django.templatetags.static import static
from django.urls import include, path
from django.views.generic import RedirectView

from accounts.views import home, security_txt

admin.site.site_header = 'CartheX — gestion'
admin.site.site_title = 'CartheX'

urlpatterns = [
    path('', home, name='home'),
    path('.well-known/security.txt', security_txt, name='security_txt'),
    path('favicon.ico', RedirectView.as_view(url=static('img/brand/favicon-64.png'), permanent=True)),
    path(settings.ADMIN_URL, admin.site.urls),
    path('comptes/', include('accounts.urls')),
    path('vendeurs/', include('sellers.urls')),
]
