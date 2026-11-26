from django.urls import path

from . import views

app_name = 'dashboard'

urlpatterns = [
    path('', views.overview, name='overview'),
    path('vendeurs/', views.sellers, name='sellers'),
    path('utilisateurs/', views.users, name='users'),
    path('utilisateurs/<int:pk>/', views.user_detail, name='user'),
    path('utilisateurs/<int:pk>/role/', views.user_role, name='user_role'),
    path('utilisateurs/<int:pk>/activation/', views.user_active, name='user_active'),
    path('annonces/', views.listings, name='listings'),
    path('annonces/<int:pk>/moderer/', views.listing_moderate, name='listing_moderate'),
    path('commentaires/', views.comments, name='comments'),
    path('commentaires/<int:pk>/moderer/', views.comment_moderate, name='comment_moderate'),
    path('avis/<int:pk>/masquer/', views.review_hide, name='review_hide'),
    path('commandes/', views.orders, name='orders'),
    path('journal/', views.journal, name='journal'),
]
