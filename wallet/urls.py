from django.urls import path
from . import views

app_name = 'wallet'

urlpatterns = [
    # Customer: Wallet
    path('', views.wallet_detail, name='wallet_detail'),
    path('charge/', views.wallet_charge, name='wallet_charge'),

    # Customer: Order Cancellation
    path('orders/<int:order_id>/cancel/', views.order_cancel, name='order_cancel'),
    path('orders/<int:order_id>/pay/', views.wallet_payment, name='wallet_payment'),

    # Customer: Return Requests
    path('orders/<int:order_id>/return/', views.return_request_create, name='return_request_create'),
    path('returns/', views.return_tracking_list, name='return_tracking_list'),
    path('returns/<int:pk>/', views.return_tracking_detail, name='return_tracking_detail'),
]
