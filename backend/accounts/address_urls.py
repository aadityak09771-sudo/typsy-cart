from django.urls import path
from . import address_views

app_name = "customer_addresses_api"

urlpatterns = [
    path("", address_views.CustomerAddressListCreateAPIView.as_view(), name="list_create"),
    path("<int:address_id>/", address_views.CustomerAddressDetailAPIView.as_view(), name="detail"),
    path("<int:address_id>/set-default/", address_views.CustomerAddressSetDefaultAPIView.as_view(), name="set_default"),
]
