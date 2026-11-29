from django.urls import path

from listings import api

urlpatterns = [
    path('health/', api.health),
    path('categories/', api.categories),
    path('me/', api.me),
    path('listings/', api.collection),
    path('listings/<int:pk>/', api.item),
]
