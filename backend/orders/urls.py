
from django.urls import path
from . import razorpay_views, views

app_name = "orders"

urlpatterns = [
    # Public product listing
    path(
        "products/",
        views.products_json,
        name="products_json",
    ),
    path(
        "api/products/",
        views.products_json,
        name="api_products_json",
    ),
    path(
        "api/products/<int:pk>/similar/",
        views.similar_products_json,
        name="product_similar_api",
    ),

    # Public dynamic category listing API
    path(
        "api/categories/",
        views.categories_json,
        name="categories_json",
    ),

    # Real-time search autocomplete API
    path(
        "api/search/",
        views.search_autocomplete,
        name="search_autocomplete",
    ),

    # Existing logged-in cart
    path("cart/", views.cart_json, name="cart_json"),
    path("cart/add/", views.add_to_cart, name="add_to_cart"),
    path("cart/remove/", views.remove_from_cart, name="remove_from_cart"),
    path("cart/clear/", views.clear_cart, name="clear_cart"),

    # Existing website logged-in checkout
    path(
        "checkout/place-order/",
        views.place_order,
        name="place_order",
    ),

    # Coupon validation API
    path(
        "api/apply-coupon/",
        views.apply_coupon,
        name="apply_coupon",
    ),

    # New token-authenticated mobile checkout
    path(
        "checkout/mobile-order/",
        views.mobile_place_order,
        name="mobile_place_order",
    ),

    # Existing guest checkout
    path(
        "checkout/guest-order/",
        views.guest_place_order,
        name="guest_place_order",
    ),

    # Existing order cancellation
    path(
        "cancel/<int:order_id>/",
        views.cancel_order,
        name="cancel_order",
    ),
    path(
        "api/cancel/<int:order_id>/",
        views.cancel_order_api,
        name="cancel_order_api",
    ),

    # Building / door reference photo staging, authorized preview, and order photo delivery
    path(
        "api/building-photo/stage/",
        views.stage_building_photo_api,
        name="stage_building_photo_api",
    ),
    path(
        "api/building-photo/stage/<str:token>/preview/",
        views.staged_building_photo_preview,
        name="staged_building_photo_preview",
    ),
    path(
        "api/building-photo/stage/<str:token>/delete/",
        views.delete_staged_building_photo_api,
        name="delete_staged_building_photo_api",
    ),
    path(
        "api/building-photo/<int:order_id>/",
        views.order_building_photo_view,
        name="order_building_photo",
    ),

    # Razorpay UPI / Online Payment Checkout & Verification
    path(
        "api/payments/razorpay/create-order/",
        razorpay_views.create_razorpay_order_api,
        name="razorpay_create_order_api",
    ),
    path(
        "api/payments/razorpay/verify/",
        razorpay_views.verify_razorpay_payment_api,
        name="razorpay_verify_api",
    ),
    path(
        "payments/razorpay/checkout/",
        razorpay_views.razorpay_checkout_page,
        name="razorpay_checkout_page",
    ),
]
