from django.urls import path
from . import views

app_name = "staff_portal"

urlpatterns = [
    path("login/", views.staff_login_view, name="login"),
    path("setup-password/<path:token>/", views.staff_setup_password_view, name="setup_password"),
    path("logout/", views.staff_logout_view, name="logout"),
    path("dashboard/", views.staff_dashboard_view, name="dashboard"),
    path("products/", views.staff_products_view, name="products"),
    path("products/add/", views.staff_product_add_view, name="product_add"),
    path("products/<int:product_id>/edit/", views.staff_product_edit_view, name="product_edit"),
    path("orders/", views.staff_orders_view, name="orders"),
    path("orders/<int:order_id>/status/", views.staff_order_status_view, name="order_status"),
    path("support/", views.staff_support_view, name="support"),
]
