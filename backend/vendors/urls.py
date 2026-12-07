from django.urls import path
from . import views

app_name = "vendors"

urlpatterns = [
    path("login/", views.vendor_login_view, name="login"),
    path("setup-password/<path:token>/", views.vendor_setup_password_view, name="setup_password"),
    path("logout/", views.vendor_logout_view, name="logout"),
    path("dashboard/", views.vendor_dashboard_view, name="dashboard"),
    path("products/", views.vendor_products_view, name="products"),
    path("products/add/", views.vendor_product_add_view, name="product_add"),
    path("products/<int:product_id>/edit/", views.vendor_product_edit_view, name="product_edit"),
    path("catalog-search/", views.vendor_catalog_search_page_view, name="catalog_search_page"),
    path("catalog/<int:product_id>/", views.vendor_catalog_detail_view, name="catalog_detail"),
    path("api/catalog-search/", views.vendor_catalog_search_api, name="catalog_search_api"),
    path("categories/add/", views.vendor_category_add_view, name="category_add"),
    path("subcategories/add/", views.vendor_subcategory_add_view, name="subcategory_add"),
    path("api/categories/create/", views.vendor_category_create_api, name="category_create_api"),
    path("api/subcategories/create/", views.vendor_subcategory_create_api, name="subcategory_create_api"),
    path("orders/", views.vendor_orders_view, name="orders"),
]
