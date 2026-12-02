from django.urls import path
from . import api_views

app_name = "staff_api"

urlpatterns = [
    path("login/", api_views.StaffLoginAPIView.as_view(), name="login"),
    path("logout/", api_views.StaffLogoutAPIView.as_view(), name="logout"),
    path("me/", api_views.StaffMeAPIView.as_view(), name="me"),
    path("dashboard/", api_views.StaffDashboardAPIView.as_view(), name="dashboard"),
    path("products/", api_views.StaffProductsAPIView.as_view(), name="products"),
    path("products/<int:product_id>/", api_views.StaffProductDetailAPIView.as_view(), name="product_detail"),
    path("orders/", api_views.StaffOrdersAPIView.as_view(), name="orders"),
    path("orders/<int:order_id>/", api_views.StaffOrderDetailAPIView.as_view(), name="order_detail"),
]
