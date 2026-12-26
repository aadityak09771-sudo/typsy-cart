
from django.urls import path
from . import mobile_api_views, views

urlpatterns = [
    path("", views.home, name="home"),
    path("categories/", views.categories, name="categories"),
    path("shop/", views.shop, name="shop"),
    path("search/", views.search_view, name="search"),
    path("about/", views.about, name="about"),
    path("contact/", views.contact, name="contact"),
    path("contact-us/", views.contact, name="contact_us"),

    # Checkout, Cart and Wishlist
    path("checkout/", views.checkout, name="checkout"),
    path("cart/", views.cart_view, name="cart"),
    path("wishlist/", views.wishlist_view, name="wishlist"),

    # Product Details & Live Stock
    path("product/<int:pk>/", views.product_detail, name="product_detail"),
    path("products/<int:pk>/", views.product_detail, name="product_detail_plural"),
    path("api/product/<int:pk>/stock/", views.product_stock_api, name="product_stock_api"),

    # Google Branding & PWA Manifest
    path("favicon.ico", views.favicon_ico, name="favicon_ico"),
    path("site.webmanifest", views.site_webmanifest, name="site_webmanifest"),

    # Customer Support & Legal Pages
    path("help-center/", views.help_center, name="help_center"),
    path("track-order/", views.track_order, name="track_order"),
    path("returns-refunds/", views.returns_refunds, name="returns_refunds"),
    path("return-refund-policy/", views.returns_refunds, name="return_refund_policy"),
    path("faqs/", views.faqs, name="faqs"),
    path("privacy-policy/", views.privacy_policy, name="privacy_policy"),
    path("terms-conditions/", views.terms_conditions, name="terms_conditions"),
    path("terms-and-conditions/", views.terms_conditions, name="terms_and_conditions"),
    path("shipping-delivery/", views.shipping_delivery, name="shipping_delivery"),
    path("shipping-delivery-policy/", views.shipping_delivery, name="shipping_delivery_policy"),
    path("delete-account/", views.delete_account_page, name="delete_account"),
    path("delete-account/request-otp/", views.delete_account_request_otp, name="delete_account_request_otp"),
    path("delete-account/verify/", views.delete_account_verify, name="delete_account_verify"),

    # Newsletter Subscription Endpoint
    path("newsletter/subscribe/", views.subscribe_newsletter, name="newsletter_subscribe"),

    # Live Search Autocomplete Suggestions API
    path("api/search/suggestions/", views.search_suggestions_api, name="search_suggestions_api"),
    # Public Read-Only Storefront Homepage JSON API
    path("api/homepage/", views.homepage_api, name="homepage_api"),

    # Public Mobile FAQs & Contact Support APIs
    path("api/faqs/", mobile_api_views.faqs_api, name="faqs_api"),
    path("api/contact/", mobile_api_views.contact_api, name="contact_api"),
    path("api/track-order/", mobile_api_views.track_order_api, name="track_order_api"),
    path(
        "api/newsletter/subscribe/",
        mobile_api_views.newsletter_subscribe_api,
        name="newsletter_subscribe_api",
    ),
]
