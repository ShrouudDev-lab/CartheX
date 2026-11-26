from django.contrib import admin
from django.urls import include, path

from accounts.views import home

urlpatterns = [
    path('', home, name='home'),
    path('admin/', admin.site.urls),
    path('comptes/', include('accounts.urls')),
    path('vendeurs/', include('sellers.urls')),
]
