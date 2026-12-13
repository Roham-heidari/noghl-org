from django.urls import path
from . import views

app_name = 'management'

urlpatterns = [
    # Authentication
    path('login/', views.manager_login, name='login'),
    path('logout/', views.manager_logout, name='logout'),

    # Dashboard
    path('', views.dashboard, name='dashboard'),

    # Products
    path('products/', views.product_list, name='product_list'),
    path('products/add/', views.product_add, name='product_add'),
    path('products/<int:pk>/edit/', views.product_edit, name='product_edit'),
    path('products/<int:pk>/delete/', views.product_delete, name='product_delete'),
    path('products/<int:pk>/images/', views.product_images, name='product_images'),
    path('products/images/<int:image_id>/delete/', views.product_image_delete, name='product_image_delete'),

    # Product Reviews (Rating Management)
    path('products/reviews/', views.product_review_list, name='product_review_list'),
    path('products/reviews/<int:pk>/update/', views.product_review_update, name='product_review_update'),
    path('products/reviews/<int:pk>/delete/', views.product_review_delete, name='product_review_delete'),

    # Orders
    path('orders/', views.order_list, name='order_list'),
    path('orders/<int:pk>/', views.order_detail, name='order_detail'),
    path('orders/<int:pk>/status/', views.order_status_update, name='order_status_update'),

    # Customers
    path('customers/', views.customer_list, name='customer_list'),
    path('customers/<int:pk>/', views.customer_detail, name='customer_detail'),

    # Inventory
    path('inventory/', views.inventory_list, name='inventory_list'),
    path('inventory/<int:pk>/update/', views.inventory_update_stock, name='inventory_update_stock'),

    # Analytics
    path('analytics/', views.analytics, name='analytics'),

    # Notifications
    path('notifications/', views.notification_list, name='notification_list'),
    path('notifications/read-all/', views.notification_mark_read, name='notification_mark_read_all'),
    path('notifications/<int:pk>/read/', views.notification_mark_read, name='notification_mark_read'),

    # Contact messages
    path('contact-messages/', views.contact_message_list, name='contact_message_list'),
    path('contact-messages/<int:pk>/read/', views.contact_message_read, name='contact_message_read'),

    # Settings
    path('settings/', views.settings, name='settings'),

    # Audit logs
    path('audit-logs/', views.audit_logs, name='audit_logs'),

    # Wallet / Returns / Cancellations
    path('returns-cancellations/', views.return_cancellation_dashboard, name='return_cancellation_dashboard'),
    path('returns/<int:pk>/', views.return_request_detail, name='return_request_detail'),
    path('returns/<int:pk>/decision/', views.return_request_decision, name='return_request_decision'),
    path('returns/<int:pk>/status/', views.return_status_update, name='return_status_update'),
    path('returns/<int:pk>/pickup/', views.pickup_schedule, name='pickup_schedule'),
    path('pickup/<int:pk>/status/', views.pickup_status_update, name='pickup_status_update'),
    path('returns/<int:pk>/inspection/', views.return_inspection, name='return_inspection'),
    path('returned-products/', views.returned_products, name='returned_products'),
    path('returned-products/<int:pk>/restock/', views.return_product_restock, name='return_product_restock'),
    path('returned-products/<int:pk>/condition/', views.return_product_condition, name='return_product_condition'),
    path('refund-policy/', views.refund_policy, name='refund_policy'),
]
