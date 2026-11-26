from django.urls import path

from . import views

app_name = 'sellers'

urlpatterns = [
    path('devenir-vendeur/', views.apply, name='apply'),
    path('statut/', views.status, name='status'),
    path('revue/', views.review_list, name='review_list'),
    path('revue/<int:pk>/', views.review_detail, name='review_detail'),
    path('document/<int:pk>/', views.document_download, name='document'),
    path('profil/<str:username>/', views.public_profile, name='profile'),
]
