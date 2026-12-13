from django.urls import path, re_path
from . import favorites, views

app_name = 'shop'

urlpatterns = [
    path('products/', views.product_list, name='product_list'),
    path('favorites/', favorites.favorite_list, name='favorite_list'),
    path('favorites/<int:product_id>/', favorites.update_favorite, name='update_favorite'),
    path('search/', views.search, name='search'),
    path('search/suggest/', views.search_suggest, name='search_suggest'),
    path('category/<slug:slug>/', views.category_detail, name='category_detail'),
    re_path(r'^product/(?P<slug>[\w-]+)/$', views.product_detail, name='product_detail'),
    re_path(r'^product/(?P<slug>[\w-]+)/review/$', views.add_review, name='add_review'),
]
