from django.urls import path
from . import api_views

app_name = "vendor_api"

urlpatterns = [
    path("login/", api_views.VendorLoginAPIView.as_view(), name="login"),
    path("logout/", api_views.VendorLogoutAPIView.as_view(), name="logout"),
    path("me/", api_views.VendorMeAPIView.as_view(), name="me"),
    path("dashboard/", api_views.VendorDashboardAPIView.as_view(), name="dashboard"),
    path("products/", api_views.VendorProductsAPIView.as_view(), name="products"),
    path("products/<int:product_id>/", api_views.VendorProductDetailAPIView.as_view(), name="product_detail"),
    path("orders/", api_views.VendorOrdersAPIView.as_view(), name="orders"),
]
