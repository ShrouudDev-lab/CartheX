from django.urls import path

from . import views

app_name = 'orders'

urlpatterns = [
    path('', views.my_orders, name='mine'),
    path('ventes/', views.my_sales, name='sales'),
    path('reserver/<int:listing_pk>/', views.reserve, name='reserve'),
    path('<int:pk>/', views.detail, name='detail'),
    path('<int:pk>/action/', views.action, name='action'),
    path('<int:pk>/avis/', views.review, name='review'),
]
