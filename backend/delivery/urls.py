from django.urls import path
from config.portal_pwa import portal_icon_view, portal_manifest_view, portal_sw_view
from . import views

app_name = "delivery"

urlpatterns = [
    # Private Driver PWA
    path("manifest.webmanifest", portal_manifest_view, {"portal_key": "driver"}, name="pwa_manifest"),
    path("sw.js", portal_sw_view, {"portal_key": "driver"}, name="pwa_sw"),
    path("icons/icon-192.png", portal_icon_view, {"portal_key": "driver", "size": 192, "maskable": False}, name="pwa_icon_192"),
    path("icons/icon-512.png", portal_icon_view, {"portal_key": "driver", "size": 512, "maskable": False}, name="pwa_icon_512"),
    path("icons/icon-maskable-512.png", portal_icon_view, {"portal_key": "driver", "size": 512, "maskable": True}, name="pwa_icon_maskable_512"),
    path("icons/apple-touch-icon.png", portal_icon_view, {"portal_key": "driver", "size": 180, "maskable": False}, name="pwa_apple_icon"),

    # Authentication
    path("login/", views.partner_login, name="login"),
    path("register/", views.partner_register, name="register"),
    path("logout/", views.partner_logout, name="logout"),

    # Partner Dashboard & Profile
    path("dashboard/", views.partner_dashboard, name="dashboard"),
    path("profile/", views.partner_profile, name="profile"),

    # Order details
    path("orders/<int:order_id>/", views.partner_order_detail, name="order_detail"),
    path("offers/<int:order_id>/respond/", views.respond_offer_view, name="respond_offer"),

    # Status workflow actions
    path("assignment/<int:assignment_id>/accept/", views.accept_assignment, name="accept_order"),
    path("assignment/<int:assignment_id>/reject/", views.reject_assignment, name="reject_order"),
    path("assignment/<int:assignment_id>/pickup/", views.pickup_assignment, name="pickup_order"),
    path("assignment/<int:assignment_id>/out-for-delivery/", views.out_for_delivery_assignment, name="out_for_delivery"),
    path("assignment/<int:assignment_id>/deliver/", views.deliver_assignment, name="deliver_order"),
    path("assignment/<int:assignment_id>/fail/", views.fail_assignment, name="fail_delivery"),

    # Live GPS Location, Availability & Order Tracking APIs
    path("api/availability/", views.update_partner_availability_api, name="api_availability_update"),
    path("api/standby-location/", views.update_partner_standby_location_api, name="api_standby_location_update"),
    path("api/location/update/", views.update_partner_location_api, name="api_location_update"),
    path("api/location/stop/", views.stop_partner_location_api, name="api_location_stop"),
    path("api/track/<int:order_id>/", views.order_tracking_api, name="api_order_track"),
]
