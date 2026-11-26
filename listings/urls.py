from django.urls import path

from . import views

app_name = 'listings'

urlpatterns = [
    path('', views.catalogue, name='catalogue'),
    path('publier/', views.create, name='create'),
    path('mes-annonces/', views.mine, name='mine'),
    path('favoris/', views.favorites, name='favorites'),
    path('<int:pk>/', views.detail, name='detail'),
    path('<int:pk>/modifier/', views.edit, name='edit'),
    path('<int:pk>/retirer/', views.archive, name='archive'),
    path('<int:pk>/remettre-en-vente/', views.republish, name='republish'),
    path('<int:pk>/aimer/', views.like, name='like'),
    path('<int:pk>/commenter/', views.comment, name='comment'),
    path('commentaire/<int:pk>/supprimer/', views.comment_delete, name='comment_delete'),
]
