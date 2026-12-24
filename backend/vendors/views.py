from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.core.paginator import Paginator
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from accounts.services.auth_security import (
    check_login_security_state,
    issue_login_captcha,
    verify_login_captcha,
)
from accounts.services.portal_auth import (
    complete_portal_password_setup,
    verify_portal_invitation_token,
)
from products.models import Category, Product, Subcategory
from products.services.portal_catalog_ui import (
    get_portal_taxonomy_context,
    get_product_editor_json_payload,
    get_submitted_taxonomy_history,
    portal_catalog_search,
)
from products.services.portal_import_ui import (
    handle_portal_excel_confirm,
    handle_portal_excel_import,
    handle_portal_import_errors,
    handle_portal_sample_excel,
    handle_portal_zip_import,
)

from .permissions import (
    clear_vendor_login_failures,
    get_active_vendor_profile,
    is_vendor_login_locked,
    record_vendor_login_failure,
    vendor_required,
)
from .services import (
    VendorServiceError,
    create_vendor_category,
    create_vendor_product,
    create_vendor_subcategory,
    get_vendor_orders_summary,
    update_vendor_product,
)


def vendor_login_view(request):
    if request.user.is_authenticated:
        vendor = get_active_vendor_profile(request.user)
        if vendor is not None:
            return redirect("vendors:dashboard")

    redirect_to = request.POST.get("next") or request.GET.get("next") or ""
    submitted_user = str(request.POST.get("username") or "").strip()
    sec = check_login_security_state("vendor", request, submitted_user)
    captcha_challenge = issue_login_captcha("vendor", request) if sec["requires_captcha"] else None

    if request.method == "POST":
        if sec["locked"]:
            messages.error(request, "Too many failed login attempts. Please wait 15 minutes before trying again.")
            return render(
                request,
                "vendors/login.html",
                {"next": redirect_to, "captcha_challenge": issue_login_captcha("vendor", request)},
                status=429,
            )

        if sec["requires_captcha"]:
            ok_cap, cap_err = verify_login_captcha(
                "vendor",
                request,
                request.POST.get("captcha_token", ""),
                request.POST.get("captcha_answer", ""),
            )
            if not ok_cap:
                fails = record_vendor_login_failure(request, submitted_user)
                messages.error(request, cap_err)
                return render(
                    request,
                    "vendors/login.html",
                    {"next": redirect_to, "captcha_challenge": issue_login_captcha("vendor", request)},
                    status=429 if fails >= 5 else 400,
                )

        username = submitted_user
        password = request.POST.get("password") or ""
        user = authenticate(request=request, username=username, password=password)

        if user is None:
            fails = record_vendor_login_failure(request, username)
            if fails >= 3:
                captcha_challenge = issue_login_captcha("vendor", request)
            messages.error(request, "Invalid vendor credentials.")
            return render(
                request,
                "vendors/login.html",
                {"next": redirect_to, "captcha_challenge": captcha_challenge},
                status=429 if fails >= 5 else 401,
            )

        vendor = get_active_vendor_profile(user)
        if vendor is None:
            fails = record_vendor_login_failure(request, username)
            if fails >= 3:
                captcha_challenge = issue_login_captcha("vendor", request)
            messages.error(request, "Active Vendor account is required. Contact Admin if suspended or deactivated.")
            return render(
                request,
                "vendors/login.html",
                {"next": redirect_to, "captcha_challenge": captcha_challenge},
                status=403,
            )

        clear_vendor_login_failures(request, username)
        login(request, user, backend="accounts.backends.AutoAdminBackend")

        if redirect_to and redirect_to.startswith("/vendor/") and url_has_allowed_host_and_scheme(
            url=redirect_to,
            allowed_hosts={request.get_host()},
            require_https=request.is_secure(),
        ):
            return redirect(redirect_to)

        return redirect("vendors:dashboard")

    return render(
        request,
        "vendors/login.html",
        {"next": redirect_to, "captcha_challenge": captcha_challenge},
    )


@require_POST
def vendor_logout_view(request):
    logout(request)
    messages.info(request, "You have signed out of the Vendor Portal.")
    return redirect("vendors:login")


def vendor_setup_password_view(request, token):
    vendor, token_error = verify_portal_invitation_token("vendor", token)
    if request.method == "POST":
        if token_error:
            messages.error(request, token_error)
            return render(request, "vendors/setup_password.html", {"token_error": token_error}, status=400)
        done_vendor, err = complete_portal_password_setup(
            "vendor",
            token,
            request.POST.get("password", ""),
            request.POST.get("confirm_password", ""),
        )
        if err or done_vendor is None:
            messages.error(request, err or "Could not set password.")
            return render(request, "vendors/setup_password.html", {"vendor": vendor}, status=400)
        messages.success(request, "Your Vendor Portal password is set. You can now sign in.")
        return redirect("vendors:login")

    return render(
        request,
        "vendors/setup_password.html",
        {"vendor": vendor, "token_error": token_error},
        status=400 if token_error else 200,
    )


@vendor_required
def vendor_dashboard_view(request):
    vendor = request.vendor_profile
    own_products = Product.objects.filter(vendor=vendor)
    counts = {
        "total": own_products.count(),
        "approved": own_products.filter(approval_status="approved").count(),
        "pending": own_products.filter(approval_status="pending").count(),
        "rejected": own_products.filter(approval_status="rejected").count(),
        "low_stock": own_products.filter(stock__lte=10).count(),
    }
    vendor_orders = get_vendor_orders_summary(vendor, limit=5)

    return render(request, "vendors/dashboard.html", {
        "vendor": vendor,
        "counts": counts,
        "recent_orders": vendor_orders,
    })


@vendor_required("can_view_products", "can_manage_inventory")
def vendor_products_view(request):
    from products.services.admin_search import normalize_admin_search_query, search_products_queryset

    vendor = request.vendor_profile
    status_filter = request.GET.get("approval_status", "").strip()
    q = normalize_admin_search_query(request.GET.get("q", ""))
    qs = Product.objects.filter(vendor=vendor).select_related("category_ref", "subcategory_ref").order_by("-created_at")
    if status_filter in ("approved", "pending", "rejected"):
        qs = qs.filter(approval_status=status_filter)
    if q:
        qs = search_products_queryset(qs, q)

    paginator = Paginator(qs, 20)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(request, "vendors/products.html", {
        "vendor": vendor,
        "page_obj": page_obj,
        "status_filter": status_filter,
        "query": q,
    })


@vendor_required("can_add_products")
def vendor_product_add_view(request):
    vendor = request.vendor_profile
    tax_ctx = get_portal_taxonomy_context(user=vendor.user, vendor=vendor)

    if request.method == "POST":
        try:
            gallery = request.FILES.getlist("bulk_gallery_images") + request.FILES.getlist("gallery_images")
            product = create_vendor_product(
                vendor,
                request.POST,
                uploaded_image=request.FILES.get("image"),
                gallery_files=gallery,
                files=request.FILES,
            )
            if product.approval_status == "pending":
                messages.success(request, f"Product '{product.name}' submitted and is now Pending Approval.")
            else:
                messages.success(request, f"Product '{product.name}' published directly to your shop.")
            if request.POST.get("_continue") and (vendor.can_edit_products or vendor.can_manage_inventory):
                return redirect("vendors:product_edit", product_id=product.id)
            return redirect("vendors:products")
        except VendorServiceError as exc:
            messages.error(request, exc.message)
        except Exception:
            messages.error(request, "Could not save product. Please verify fields and try again.")

    return render(request, "vendors/product_form.html", {
        "vendor": vendor,
        **tax_ctx,
        **get_product_editor_json_payload(None),
        "dietary_choices": Product.DIETARY_CHOICES,
        "unit_type_choices": Product.UNIT_TYPE_CHOICES,
        "product_type_choices": Product.PRODUCT_TYPE_CHOICES,
        "variant_display_choices": Product.VARIANT_DISPLAY_CHOICES,
        "mode": "add",
    })


@vendor_required("can_edit_products", "can_manage_inventory")
def vendor_product_edit_view(request, product_id):
    vendor = request.vendor_profile
    # Object-level ownership enforcement (returns 404 for another vendor's or Admin product)
    product = get_object_or_404(Product, pk=product_id, vendor=vendor)
    tax_ctx = get_portal_taxonomy_context(user=vendor.user, vendor=vendor)

    if request.method == "POST":
        try:
            gallery = request.FILES.getlist("bulk_gallery_images") + request.FILES.getlist("gallery_images")
            updated = update_vendor_product(
                vendor,
                product,
                request.POST,
                uploaded_image=request.FILES.get("image"),
                gallery_files=gallery,
                files=request.FILES,
            )
            messages.success(request, f"Product '{updated.name}' updated ({updated.get_approval_status_display()}).")
            if request.POST.get("_continue"):
                return redirect("vendors:product_edit", product_id=updated.id)
            return redirect("vendors:products")
        except VendorServiceError as exc:
            messages.error(request, exc.message)
        except Exception:
            messages.error(request, "Could not update product.")

    return render(request, "vendors/product_form.html", {
        "vendor": vendor,
        "product": product,
        **tax_ctx,
        **get_product_editor_json_payload(product),
        "dietary_choices": Product.DIETARY_CHOICES,
        "unit_type_choices": Product.UNIT_TYPE_CHOICES,
        "product_type_choices": Product.PRODUCT_TYPE_CHOICES,
        "variant_display_choices": Product.VARIANT_DISPLAY_CHOICES,
        "mode": "edit",
        "inventory_only": not vendor.has_perm_flag("can_edit_products"),
    })


@vendor_required("can_view_orders")
def vendor_orders_view(request):
    vendor = request.vendor_profile
    vendor_orders = get_vendor_orders_summary(vendor, limit=50)
    return render(request, "vendors/orders.html", {
        "vendor": vendor,
        "vendor_orders": vendor_orders,
    })


@vendor_required("can_view_products", "can_add_products", "can_manage_inventory")
def vendor_catalog_search_api(request):
    q = request.GET.get("q", "").strip()
    return JsonResponse({"products": portal_catalog_search(q, limit=10)})


@vendor_required("can_view_products", "can_add_products", "can_manage_inventory")
def vendor_catalog_search_page_view(request):
    q = request.GET.get("q", "").strip()
    results = portal_catalog_search(q, limit=30) if q else []
    return render(request, "vendors/catalog_search.html", {
        "vendor": request.vendor_profile,
        "query": q,
        "results": results,
    })


@vendor_required("can_view_products", "can_add_products", "can_manage_inventory")
def vendor_catalog_detail_view(request, product_id):
    product = get_object_or_404(
        Product.objects.select_related("category_ref", "subcategory_ref", "vendor__shop")
        .prefetch_related("gallery_images", "colours__images", "sizes", "variants__images", "variants__colour", "variants__size"),
        pk=product_id,
    )
    return render(request, "vendors/catalog_detail.html", {
        "vendor": request.vendor_profile,
        "product": product,
        "all_images": product.get_all_images(),
        "variants": list(product.variants.all()),
    })


@vendor_required("can_create_categories")
def vendor_category_add_view(request):
    vendor = request.vendor_profile
    if request.method == "POST":
        try:
            cat = create_vendor_category(vendor, request.POST, uploaded_image=request.FILES.get("image"))
            messages.success(request, f"Category '{cat.name}' submitted for Admin approval.")
            return redirect("vendors:category_add")
        except VendorServiceError as exc:
            messages.error(request, exc.message)
    return render(request, "vendors/taxonomy_form.html", {
        "vendor": vendor,
        "mode": "category",
        **get_submitted_taxonomy_history(user=vendor.user, vendor=vendor),
    })


@vendor_required("can_create_categories")
def vendor_subcategory_add_view(request):
    vendor = request.vendor_profile
    tax_ctx = get_portal_taxonomy_context(user=vendor.user, vendor=vendor)
    if request.method == "POST":
        try:
            sub = create_vendor_subcategory(vendor, request.POST, uploaded_image=request.FILES.get("image"))
            messages.success(request, f"Subcategory '{sub.name}' under '{sub.category.name}' submitted for Admin approval.")
            return redirect("vendors:subcategory_add")
        except VendorServiceError as exc:
            messages.error(request, exc.message)
    return render(request, "vendors/taxonomy_form.html", {
        "vendor": vendor,
        "categories": tax_ctx["categories"],
        "mode": "subcategory",
        **get_submitted_taxonomy_history(user=vendor.user, vendor=vendor),
    })


@require_POST
@vendor_required("can_create_categories")
def vendor_category_create_api(request):
    try:
        cat = create_vendor_category(request.vendor_profile, request.POST, uploaded_image=request.FILES.get("image"))
        return JsonResponse({
            "category": {
                "id": cat.id,
                "name": cat.name,
                "approval_status": cat.approval_status,
                "is_food_category": cat.is_food_category,
            }
        }, status=201)
    except VendorServiceError as exc:
        return JsonResponse({"error": exc.message}, status=exc.status)


@require_POST
@vendor_required("can_create_categories")
def vendor_subcategory_create_api(request):
    try:
        sub = create_vendor_subcategory(request.vendor_profile, request.POST, uploaded_image=request.FILES.get("image"))
        return JsonResponse({
            "subcategory": {
                "id": sub.id,
                "name": sub.name,
                "category_id": sub.category_id,
                "approval_status": sub.approval_status,
            }
        }, status=201)
    except VendorServiceError as exc:
        return JsonResponse({"error": exc.message}, status=exc.status)


@vendor_required("can_add_products")
def vendor_product_import_excel_view(request):
    vendor = request.vendor_profile
    return handle_portal_excel_import(
        request,
        template_name="vendors/excel_import.html",
        base_context={"vendor": vendor},
        import_url_name="vendors:product_import_excel",
        confirm_url_name="vendors:product_import_excel_confirm",
        sample_url_name="vendors:product_sample_excel",
        error_url_name="vendors:product_import_errors",
        allow_category_creation=vendor.can_create_categories,
    )


@vendor_required("can_add_products")
def vendor_product_import_excel_confirm_view(request):
    vendor = request.vendor_profile
    return handle_portal_excel_confirm(
        request,
        import_url_name="vendors:product_import_excel",
        redirect_url_name="vendors:products",
        submitted_by_user=vendor.user,
        vendor=vendor,
        allow_category_creation=vendor.can_create_categories,
        force_pending=not vendor.can_publish_directly,
    )


@vendor_required("can_add_products")
def vendor_product_sample_excel_view(request):
    return handle_portal_sample_excel(request)


@vendor_required("can_add_products")
def vendor_product_import_errors_view(request):
    return handle_portal_import_errors(request, import_url_name="vendors:product_import_excel")


@vendor_required("can_add_products")
def vendor_product_import_zip_view(request):
    vendor = request.vendor_profile
    return handle_portal_zip_import(
        request,
        template_name="vendors/zip_import.html",
        base_context={"vendor": vendor},
        zip_url_name="vendors:product_import_zip",
        redirect_url_name="vendors:products",
        submitted_by_user=vendor.user,
        vendor=vendor,
        allow_category_creation=vendor.can_create_categories,
        force_pending=not vendor.can_publish_directly,
    )
