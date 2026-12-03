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
    path("orders/", views.vendor_orders_view, name="orders"),
]
