from django.urls import path
from config.portal_pwa import portal_icon_view, portal_manifest_view, portal_sw_view
from . import views

app_name = "staff_portal"

urlpatterns = [
    # Private Picker PWA
    path("picker.webmanifest", portal_manifest_view, {"portal_key": "picker"}, name="pwa_manifest"),
    path("sw.js", portal_sw_view, {"portal_key": "picker"}, name="pwa_sw"),
    path("icons/icon-192.png", portal_icon_view, {"portal_key": "picker", "size": 192, "maskable": False}, name="pwa_icon_192"),
    path("icons/icon-512.png", portal_icon_view, {"portal_key": "picker", "size": 512, "maskable": False}, name="pwa_icon_512"),
    path("icons/icon-maskable-512.png", portal_icon_view, {"portal_key": "picker", "size": 512, "maskable": True}, name="pwa_icon_maskable_512"),
    path("icons/apple-touch-icon.png", portal_icon_view, {"portal_key": "picker", "size": 180, "maskable": False}, name="pwa_apple_icon"),

    path("login/", views.staff_login_view, name="login"),
    path("setup-password/<path:token>/", views.staff_setup_password_view, name="setup_password"),
    path("logout/", views.staff_logout_view, name="logout"),
    path("dashboard/", views.staff_dashboard_view, name="dashboard"),
    path("products/", views.staff_products_view, name="products"),
    path("products/add/", views.staff_product_add_view, name="product_add"),
    path("products/<int:product_id>/edit/", views.staff_product_edit_view, name="product_edit"),
    path("products/import-excel/", views.staff_product_import_excel_view, name="product_import_excel"),
    path("products/import-excel/confirm/", views.staff_product_import_excel_confirm_view, name="product_import_excel_confirm"),
    path("products/sample-excel/", views.staff_product_sample_excel_view, name="product_sample_excel"),
    path("products/import-errors/", views.staff_product_import_errors_view, name="product_import_errors"),
    path("products/import-zip/", views.staff_product_import_zip_view, name="product_import_zip"),
    path("catalog-search/", views.staff_catalog_search_page_view, name="catalog_search_page"),
    path("catalog/<int:product_id>/", views.staff_catalog_detail_view, name="catalog_detail"),
    path("api/catalog-search/", views.staff_catalog_search_api, name="catalog_search_api"),
    path("categories/add/", views.staff_category_add_view, name="category_add"),
    path("subcategories/add/", views.staff_subcategory_add_view, name="subcategory_add"),
    path("api/categories/create/", views.staff_category_create_api, name="category_create_api"),
    path("api/subcategories/create/", views.staff_subcategory_create_api, name="subcategory_create_api"),
    path("orders/", views.staff_orders_view, name="orders"),
    path("orders/<int:order_id>/status/", views.staff_order_status_view, name="order_status"),
    path("packing/", views.staff_packing_queue_view, name="packing_queue"),
    path("packing/availability/", views.staff_packing_availability_view, name="packing_availability"),
    path("packing/auto-assign/", views.staff_packing_auto_assign_view, name="packing_auto_assign"),
    path("packing/<int:order_id>/claim/", views.staff_packing_claim_view, name="packing_claim"),
    path("packing/<int:order_id>/release/", views.staff_packing_release_view, name="packing_release"),
    path("packing/<int:order_id>/status/", views.staff_packing_status_view, name="packing_status"),
    path("packing/<int:order_id>/issue/", views.staff_packing_issue_view, name="packing_issue"),
    path("support/", views.staff_support_view, name="support"),
]
