from django.urls import path
from . import wishlist_views

app_name = "customer_wishlist_api"

urlpatterns = [
    path("", wishlist_views.WishlistListAPIView.as_view(), name="list"),
    path("toggle/", wishlist_views.WishlistToggleAPIView.as_view(), name="toggle"),
    path("<int:item_id>/", wishlist_views.WishlistDetailAPIView.as_view(), name="detail"),
]
