from django.urls import path
from config.portal_pwa import portal_icon_view, portal_manifest_view, portal_sw_view
from . import views

app_name = "vendors"

urlpatterns = [
    # Private Vendor PWA
    path("manifest.webmanifest", portal_manifest_view, {"portal_key": "vendor"}, name="pwa_manifest"),
    path("sw.js", portal_sw_view, {"portal_key": "vendor"}, name="pwa_sw"),
    path("icons/icon-192.png", portal_icon_view, {"portal_key": "vendor", "size": 192, "maskable": False}, name="pwa_icon_192"),
    path("icons/icon-512.png", portal_icon_view, {"portal_key": "vendor", "size": 512, "maskable": False}, name="pwa_icon_512"),
    path("icons/icon-maskable-512.png", portal_icon_view, {"portal_key": "vendor", "size": 512, "maskable": True}, name="pwa_icon_maskable_512"),
    path("icons/apple-touch-icon.png", portal_icon_view, {"portal_key": "vendor", "size": 180, "maskable": False}, name="pwa_apple_icon"),

    path("login/", views.vendor_login_view, name="login"),
    path("setup-password/<path:token>/", views.vendor_setup_password_view, name="setup_password"),
    path("logout/", views.vendor_logout_view, name="logout"),
    path("dashboard/", views.vendor_dashboard_view, name="dashboard"),
    path("products/", views.vendor_products_view, name="products"),
    path("products/add/", views.vendor_product_add_view, name="product_add"),
    path("products/<int:product_id>/edit/", views.vendor_product_edit_view, name="product_edit"),
    path("products/import-excel/", views.vendor_product_import_excel_view, name="product_import_excel"),
    path("products/import-excel/confirm/", views.vendor_product_import_excel_confirm_view, name="product_import_excel_confirm"),
    path("products/sample-excel/", views.vendor_product_sample_excel_view, name="product_sample_excel"),
    path("products/import-errors/", views.vendor_product_import_errors_view, name="product_import_errors"),
    path("products/import-zip/", views.vendor_product_import_zip_view, name="product_import_zip"),
    path("catalog-search/", views.vendor_catalog_search_page_view, name="catalog_search_page"),
    path("catalog/<int:product_id>/", views.vendor_catalog_detail_view, name="catalog_detail"),
    path("api/catalog-search/", views.vendor_catalog_search_api, name="catalog_search_api"),
    path("categories/add/", views.vendor_category_add_view, name="category_add"),
    path("subcategories/add/", views.vendor_subcategory_add_view, name="subcategory_add"),
    path("api/categories/create/", views.vendor_category_create_api, name="category_create_api"),
    path("api/subcategories/create/", views.vendor_subcategory_create_api, name="subcategory_create_api"),
    path("orders/", views.vendor_orders_view, name="orders"),
]
