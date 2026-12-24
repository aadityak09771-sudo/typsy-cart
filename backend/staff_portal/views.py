from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.core.paginator import Paginator
from django.db.models import Q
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
from orders.models import Order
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
    clear_staff_login_failures,
    get_active_staff_profile,
    is_staff_login_locked,
    record_staff_login_failure,
    staff_required,
)
from .services import (
    ALLOWED_STAFF_ORDER_STATUSES,
    StaffServiceError,
    auto_assign_free_picker,
    claim_order_for_picker,
    create_staff_category,
    create_staff_product,
    create_staff_subcategory,
    get_online_pickers_summary,
    get_order_claims_map,
    get_picker_shift_status,
    release_order_picker_claim,
    set_picker_shift_status,
    update_staff_order_status,
    update_staff_packing_status,
    report_staff_packing_issue,
    has_unresolved_packing_issue,
    PACKING_QUEUE_STATUSES,
    PACKING_TRANSITIONS,
    update_staff_product,
)


def staff_login_view(request):
    if request.user.is_authenticated:
        profile = get_active_staff_profile(request.user)
        if profile is not None:
            return redirect("staff_portal:dashboard")

    redirect_to = request.POST.get("next") or request.GET.get("next") or ""
    submitted_user = str(request.POST.get("username") or "").strip()
    sec = check_login_security_state("staff", request, submitted_user)
    captcha_challenge = issue_login_captcha("staff", request) if sec["requires_captcha"] else None

    if request.method == "POST":
        if sec["locked"]:
            messages.error(request, "Too many failed login attempts. Please wait 15 minutes before trying again.")
            return render(
                request,
                "staff_portal/login.html",
                {"next": redirect_to, "captcha_challenge": issue_login_captcha("staff", request)},
                status=429,
            )

        if sec["requires_captcha"]:
            ok_cap, cap_err = verify_login_captcha(
                "staff",
                request,
                request.POST.get("captcha_token", ""),
                request.POST.get("captcha_answer", ""),
            )
            if not ok_cap:
                fails = record_staff_login_failure(request, submitted_user)
                messages.error(request, cap_err)
                return render(
                    request,
                    "staff_portal/login.html",
                    {"next": redirect_to, "captcha_challenge": issue_login_captcha("staff", request)},
                    status=429 if fails >= 5 else 400,
                )

        username = submitted_user
        password = request.POST.get("password") or ""
        user = authenticate(request=request, username=username, password=password)

        if user is None:
            fails = record_staff_login_failure(request, username)
            if fails >= 3:
                captcha_challenge = issue_login_captcha("staff", request)
            messages.error(request, "Invalid staff credentials.")
            return render(
                request,
                "staff_portal/login.html",
                {"next": redirect_to, "captcha_challenge": captcha_challenge},
                status=429 if fails >= 5 else 401,
            )

        profile = get_active_staff_profile(user)
        if profile is None:
            fails = record_staff_login_failure(request, username)
            if fails >= 3:
                captcha_challenge = issue_login_captcha("staff", request)
            messages.error(request, "This account does not have active Staff Portal access.")
            return render(
                request,
                "staff_portal/login.html",
                {"next": redirect_to, "captcha_challenge": captcha_challenge},
                status=403,
            )

        clear_staff_login_failures(request, username)
        login(request, user, backend="accounts.backends.AutoAdminBackend")

        if redirect_to and redirect_to.startswith("/staff/") and url_has_allowed_host_and_scheme(
            url=redirect_to,
            allowed_hosts={request.get_host()},
            require_https=request.is_secure(),
        ):
            return redirect(redirect_to)

        return redirect("staff_portal:dashboard")

    return render(
        request,
        "staff_portal/login.html",
        {"next": redirect_to, "captcha_challenge": captcha_challenge},
    )


@require_POST
def staff_logout_view(request):
    logout(request)
    messages.info(request, "You have signed out of the Staff Portal.")
    return redirect("staff_portal:login")


def staff_setup_password_view(request, token):
    profile, token_error = verify_portal_invitation_token("staff", token)
    if request.method == "POST":
        if token_error:
            messages.error(request, token_error)
            return render(request, "staff_portal/setup_password.html", {"token_error": token_error}, status=400)
        done_profile, err = complete_portal_password_setup(
            "staff",
            token,
            request.POST.get("password", ""),
            request.POST.get("confirm_password", ""),
        )
        if err or done_profile is None:
            messages.error(request, err or "Could not set password.")
            return render(request, "staff_portal/setup_password.html", {"profile": profile}, status=400)
        messages.success(request, "Your Staff Portal password is set. You can now sign in.")
        return redirect("staff_portal:login")

    return render(
        request,
        "staff_portal/setup_password.html",
        {"profile": profile, "token_error": token_error},
        status=400 if token_error else 200,
    )


@staff_required()
def staff_dashboard_view(request):
    profile = request.staff_profile
    metrics = {}

    if profile.has_any_perm("can_view_products", "can_manage_inventory"):
        metrics["total_products"] = Product.objects.count()
        metrics["low_stock_products"] = Product.objects.filter(stock__lte=10).count()

    if profile.has_any_perm("can_view_orders", "can_process_orders", "can_view_customer_support"):
        metrics["pending_orders"] = Order.objects.filter(status__in=["Pending", "Confirmed", "Processing"]).count()
        metrics["total_orders"] = Order.objects.count()

    if profile.has_perm_flag("can_pack_orders"):
        metrics["packing_pending"] = Order.objects.filter(status__in=["Pending", "Confirmed", "Processing"]).count()

    return render(request, "staff_portal/dashboard.html", {
        "staff_profile": profile,
        "metrics": metrics,
    })


@staff_required("can_view_products", "can_manage_inventory")
def staff_products_view(request):
    from products.services.admin_search import normalize_admin_search_query, search_products_queryset

    profile = request.staff_profile
    q = normalize_admin_search_query(request.GET.get("q", ""))
    qs = Product.objects.select_related("category_ref", "subcategory_ref", "vendor__shop").order_by("-created_at")
    if q:
        qs = search_products_queryset(qs, q)
    paginator = Paginator(qs, 20)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(request, "staff_portal/products.html", {
        "staff_profile": profile,
        "page_obj": page_obj,
        "query": q,
    })


@staff_required("can_add_products")
def staff_product_add_view(request):
    profile = request.staff_profile
    tax_ctx = get_portal_taxonomy_context(user=profile.user)

    if request.method == "POST":
        try:
            gallery = request.FILES.getlist("bulk_gallery_images") + request.FILES.getlist("gallery_images")
            product = create_staff_product(
                profile,
                request.POST,
                uploaded_image=request.FILES.get("image"),
                gallery_files=gallery,
                files=request.FILES,
            )
            messages.success(request, f"Product '{product.name}' submitted for Admin approval.")
            if request.POST.get("_continue") and (profile.can_edit_products or profile.can_manage_inventory):
                return redirect("staff_portal:product_edit", product_id=product.id)
            return redirect("staff_portal:products")
        except StaffServiceError as exc:
            messages.error(request, exc.message)
        except Exception:
            messages.error(request, "Could not save product. Please check the fields and try again.")

    return render(request, "staff_portal/product_form.html", {
        "staff_profile": profile,
        **tax_ctx,
        **get_product_editor_json_payload(None),
        "dietary_choices": Product.DIETARY_CHOICES,
        "unit_type_choices": Product.UNIT_TYPE_CHOICES,
        "product_type_choices": Product.PRODUCT_TYPE_CHOICES,
        "variant_display_choices": Product.VARIANT_DISPLAY_CHOICES,
        "mode": "add",
    })


@staff_required("can_edit_products", "can_manage_inventory")
def staff_product_edit_view(request, product_id):
    profile = request.staff_profile
    product = get_object_or_404(Product, pk=product_id)
    if product.vendor_id is not None:
        return render(
            request,
            "staff_portal/forbidden.html",
            {"message": "Vendor-owned products are view-only in Staff Portal and cannot be modified by Staff."},
            status=403,
        )
    tax_ctx = get_portal_taxonomy_context(user=profile.user)

    if request.method == "POST":
        try:
            gallery = request.FILES.getlist("bulk_gallery_images") + request.FILES.getlist("gallery_images")
            updated = update_staff_product(
                profile,
                product,
                request.POST,
                uploaded_image=request.FILES.get("image"),
                gallery_files=gallery,
                files=request.FILES,
            )
            messages.success(request, f"Updated '{updated.name}' successfully.")
            if request.POST.get("_continue"):
                return redirect("staff_portal:product_edit", product_id=updated.id)
            return redirect("staff_portal:products")
        except StaffServiceError as exc:
            messages.error(request, exc.message)
        except Exception:
            messages.error(request, "Could not update product.")

    return render(request, "staff_portal/product_form.html", {
        "staff_profile": profile,
        "product": product,
        **tax_ctx,
        **get_product_editor_json_payload(product),
        "dietary_choices": Product.DIETARY_CHOICES,
        "unit_type_choices": Product.UNIT_TYPE_CHOICES,
        "product_type_choices": Product.PRODUCT_TYPE_CHOICES,
        "variant_display_choices": Product.VARIANT_DISPLAY_CHOICES,
        "mode": "edit",
        "inventory_only": not profile.has_perm_flag("can_edit_products"),
    })


@staff_required("can_view_products", "can_add_products", "can_manage_inventory")
def staff_catalog_search_api(request):
    q = request.GET.get("q", "").strip()
    return JsonResponse({"products": portal_catalog_search(q, limit=10)})


@staff_required("can_view_products", "can_add_products", "can_manage_inventory")
def staff_catalog_search_page_view(request):
    q = request.GET.get("q", "").strip()
    results = portal_catalog_search(q, limit=30) if q else []
    return render(request, "staff_portal/catalog_search.html", {
        "staff_profile": request.staff_profile,
        "query": q,
        "results": results,
    })


@staff_required("can_view_products", "can_add_products", "can_manage_inventory")
def staff_catalog_detail_view(request, product_id):
    product = get_object_or_404(
        Product.objects.select_related("category_ref", "subcategory_ref", "vendor__shop")
        .prefetch_related("gallery_images", "colours__images", "sizes", "variants__images", "variants__colour", "variants__size"),
        pk=product_id,
    )
    return render(request, "staff_portal/catalog_detail.html", {
        "staff_profile": request.staff_profile,
        "product": product,
        "all_images": product.get_all_images(),
        "variants": list(product.variants.all()),
    })


@staff_required("can_create_categories")
def staff_category_add_view(request):
    profile = request.staff_profile
    if request.method == "POST":
        try:
            cat = create_staff_category(profile, request.POST, uploaded_image=request.FILES.get("image"))
            messages.success(request, f"Category '{cat.name}' submitted for Admin approval.")
            return redirect("staff_portal:category_add")
        except StaffServiceError as exc:
            messages.error(request, exc.message)
    return render(request, "staff_portal/taxonomy_form.html", {
        "staff_profile": profile,
        "mode": "category",
        **get_submitted_taxonomy_history(user=profile.user),
    })


@staff_required("can_create_categories")
def staff_subcategory_add_view(request):
    profile = request.staff_profile
    tax_ctx = get_portal_taxonomy_context(user=profile.user)
    if request.method == "POST":
        try:
            sub = create_staff_subcategory(profile, request.POST, uploaded_image=request.FILES.get("image"))
            messages.success(request, f"Subcategory '{sub.name}' under '{sub.category.name}' submitted for Admin approval.")
            return redirect("staff_portal:subcategory_add")
        except StaffServiceError as exc:
            messages.error(request, exc.message)
    return render(request, "staff_portal/taxonomy_form.html", {
        "staff_profile": profile,
        "categories": tax_ctx["categories"],
        "mode": "subcategory",
        **get_submitted_taxonomy_history(user=profile.user),
    })


@require_POST
@staff_required("can_create_categories")
def staff_category_create_api(request):
    try:
        cat = create_staff_category(request.staff_profile, request.POST, uploaded_image=request.FILES.get("image"))
        return JsonResponse({
            "category": {
                "id": cat.id,
                "name": cat.name,
                "approval_status": cat.approval_status,
                "is_food_category": cat.is_food_category,
            }
        }, status=201)
    except StaffServiceError as exc:
        return JsonResponse({"error": exc.message}, status=exc.status)


@require_POST
@staff_required("can_create_categories")
def staff_subcategory_create_api(request):
    try:
        sub = create_staff_subcategory(request.staff_profile, request.POST, uploaded_image=request.FILES.get("image"))
        return JsonResponse({
            "subcategory": {
                "id": sub.id,
                "name": sub.name,
                "category_id": sub.category_id,
                "approval_status": sub.approval_status,
            }
        }, status=201)
    except StaffServiceError as exc:
        return JsonResponse({"error": exc.message}, status=exc.status)


@staff_required("can_view_orders", "can_process_orders")
def staff_orders_view(request):
    profile = request.staff_profile
    status_filter = request.GET.get("status", "").strip()
    qs = Order.objects.prefetch_related("items").order_by("-created_at")
    if status_filter:
        qs = qs.filter(status=status_filter)
    paginator = Paginator(qs, 20)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(request, "staff_portal/orders.html", {
        "staff_profile": profile,
        "page_obj": page_obj,
        "status_filter": status_filter,
        "allowed_statuses": ALLOWED_STAFF_ORDER_STATUSES,
    })


@require_POST
@staff_required("can_process_orders")
def staff_order_status_view(request, order_id):
    profile = request.staff_profile
    order = get_object_or_404(Order, pk=order_id)
    new_status = request.POST.get("status", "")
    try:
        update_staff_order_status(profile, order, new_status)
        messages.success(request, f"Order #{order.id} updated to {new_status}.")
    except StaffServiceError as exc:
        messages.error(request, exc.message)
    return redirect("staff_portal:orders")


@staff_required("can_pack_orders")
def staff_packing_queue_view(request):
    profile = request.staff_profile
    status_filter = request.GET.get("status", "").strip()
    qs = (
        Order.objects.filter(status__in=PACKING_QUEUE_STATUSES)
        .prefetch_related("items", "items__product", "items__variant")
        .order_by("created_at")
    )
    if status_filter in PACKING_QUEUE_STATUSES:
        qs = qs.filter(status=status_filter)

    paginator = Paginator(qs, 20)
    page_obj = paginator.get_page(request.GET.get("page"))

    from delivery.dispatch_service import get_order_handover_pin

    order_ids = [o.id for o in page_obj]
    claims_map = get_order_claims_map(order_ids)
    only_mine = request.GET.get("mine") == "1"

    packing_orders = []
    for order in page_obj:
        claim = claims_map.get(order.id)
        claimed_by_me = bool(claim and claim.get("staff_id") == profile.pk)
        if only_mine and not claimed_by_me:
            continue

        next_status = PACKING_TRANSITIONS.get(order.status)
        next_label = ""
        if next_status == "Processing":
            next_label = "Start Processing"
        elif next_status == "Packed":
            next_label = "Mark as Packed"

        items = []
        for it in order.items.all():
            items.append({
                "product_name": it.product_name,
                "variant_name": it.variant_name,
                "variant_sku": it.variant_sku,
                "quantity": it.quantity,
            })

        has_issue = has_unresolved_packing_issue(order)
        issue_note = ""
        if has_issue:
            from delivery.models import OrderStatusHistory
            latest_issue = (
                OrderStatusHistory.objects.filter(order=order, remarks__startswith="[PACKING_ISSUE]")
                .order_by("-id")
                .first()
            )
            if latest_issue:
                issue_note = latest_issue.remarks.replace("[PACKING_ISSUE]", "").strip()

        packing_orders.append({
            "id": order.id,
            "status": order.status,
            "next_status": None if (has_issue and next_status == "Packed") else next_status,
            "next_label": next_label,
            "has_issue": has_issue,
            "issue_note": issue_note,
            "can_report_issue": order.status in ("Pending", "Confirmed", "Processing"),
            "created_at": order.created_at,
            "items": items,
            "packing_instructions": "Verify product names, variants/SKUs, and quantities before sealing.",
            "claim": claim,
            "claimed_by_me": claimed_by_me,
            "claimed_by_other": bool(claim and not claimed_by_me),
            "pickup_pin": get_order_handover_pin(order) if order.status == "Packed" else "",
        })

    return render(request, "staff_portal/packing.html", {
        "staff_profile": profile,
        "page_obj": page_obj,
        "packing_orders": packing_orders,
        "status_filter": status_filter,
        "only_mine": only_mine,
        "picker_shift": get_picker_shift_status(profile),
        "online_pickers": get_online_pickers_summary(),
        "allowed_statuses": PACKING_QUEUE_STATUSES,
    })


@require_POST
@staff_required("can_pack_orders")
def staff_packing_availability_view(request):
    profile = request.staff_profile
    next_shift = request.POST.get("shift_status", "")
    try:
        saved = set_picker_shift_status(profile, next_shift)
        messages.success(request, f"Picker shift status updated to {saved.title()}.")
    except StaffServiceError as exc:
        messages.error(request, exc.message)
    return redirect("staff_portal:packing_queue")


@require_POST
@staff_required("can_pack_orders")
def staff_packing_claim_view(request, order_id):
    profile = request.staff_profile
    order = get_object_or_404(Order, pk=order_id)
    try:
        claim_order_for_picker(profile, order, start_processing=True)
        messages.success(request, f"Order #{order.id} claimed and moved to Processing.")
    except StaffServiceError as exc:
        messages.error(request, exc.message)
    return redirect("staff_portal:packing_queue")


@require_POST
@staff_required("can_pack_orders")
def staff_packing_release_view(request, order_id):
    profile = request.staff_profile
    order = get_object_or_404(Order, pk=order_id)
    try:
        release_order_picker_claim(profile, order)
        messages.info(request, f"Released claim on Order #{order.id}.")
    except StaffServiceError as exc:
        messages.error(request, exc.message)
    return redirect("staff_portal:packing_queue")


@require_POST
@staff_required("can_pack_orders")
def staff_packing_auto_assign_view(request):
    unclaimed = Order.objects.filter(status__in=("Pending", "Confirmed")).order_by("created_at")
    assigned_count = 0
    for order in unclaimed:
        if auto_assign_free_picker(order) is not None:
            assigned_count += 1
    if assigned_count:
        messages.success(request, f"Auto-assigned {assigned_count} pending order(s) to available pickers.")
    else:
        messages.info(request, "No unclaimed orders or available online pickers right now.")
    return redirect("staff_portal:packing_queue")


@require_POST
@staff_required("can_pack_orders")
def staff_packing_status_view(request, order_id):
    profile = request.staff_profile
    order = get_object_or_404(Order, pk=order_id)
    new_status = request.POST.get("status", "")
    try:
        update_staff_packing_status(profile, order, new_status)
        messages.success(request, f"Order #{order.id} updated to {new_status}.")
    except StaffServiceError as exc:
        messages.error(request, exc.message)
    return redirect("staff_portal:packing_queue")


@require_POST
@staff_required("can_pack_orders")
def staff_packing_issue_view(request, order_id):
    profile = request.staff_profile
    order = get_object_or_404(Order, pk=order_id)
    product_name = request.POST.get("product_name", "").strip()
    note = request.POST.get("note", "").strip()
    try:
        ordered_qty = int(request.POST.get("ordered_quantity", 0))
        available_qty = int(request.POST.get("available_quantity", 0))
    except (TypeError, ValueError):
        messages.error(request, "Ordered and available quantities must be valid integers.")
        return redirect("staff_portal:packing_queue")

    try:
        report_staff_packing_issue(
            profile,
            order,
            product_name=product_name,
            ordered_qty=ordered_qty,
            available_qty=available_qty,
            note=note,
        )
        messages.warning(request, f"Packing issue reported for Order #{order.id}. Admin notified.")
    except StaffServiceError as exc:
        messages.error(request, exc.message)
    return redirect("staff_portal:packing_queue")


@staff_required("can_view_customer_support")
def staff_support_view(request):
    profile = request.staff_profile
    q = request.GET.get("q", "").strip()
    qs = Order.objects.prefetch_related("items").order_by("-created_at")
    if q:
        clean_id = q.lstrip("#").strip()
        if clean_id.isdigit():
            qs = qs.filter(pk=int(clean_id))
        else:
            qs = qs.filter(Q(full_name__icontains=q) | Q(city__icontains=q) | Q(pincode__icontains=q))
    paginator = Paginator(qs, 20)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(request, "staff_portal/support.html", {
        "staff_profile": profile,
        "page_obj": page_obj,
        "query": q,
    })


@staff_required("can_add_products")
def staff_product_import_excel_view(request):
    profile = request.staff_profile
    return handle_portal_excel_import(
        request,
        template_name="staff_portal/excel_import.html",
        base_context={"staff_profile": profile},
        import_url_name="staff_portal:product_import_excel",
        confirm_url_name="staff_portal:product_import_excel_confirm",
        sample_url_name="staff_portal:product_sample_excel",
        error_url_name="staff_portal:product_import_errors",
        allow_category_creation=profile.can_create_categories,
    )


@staff_required("can_add_products")
def staff_product_import_excel_confirm_view(request):
    profile = request.staff_profile
    return handle_portal_excel_confirm(
        request,
        import_url_name="staff_portal:product_import_excel",
        redirect_url_name="staff_portal:products" if (profile.can_view_products or profile.can_manage_inventory) else "staff_portal:dashboard",
        submitted_by_user=profile.user,
        vendor=None,
        allow_category_creation=profile.can_create_categories,
        force_pending=True,
    )


@staff_required("can_add_products")
def staff_product_sample_excel_view(request):
    return handle_portal_sample_excel(request)


@staff_required("can_add_products")
def staff_product_import_errors_view(request):
    return handle_portal_import_errors(request, import_url_name="staff_portal:product_import_excel")


@staff_required("can_add_products")
def staff_product_import_zip_view(request):
    profile = request.staff_profile
    return handle_portal_zip_import(
        request,
        template_name="staff_portal/zip_import.html",
        base_context={"staff_profile": profile},
        zip_url_name="staff_portal:product_import_zip",
        redirect_url_name="staff_portal:products" if (profile.can_view_products or profile.can_manage_inventory) else "staff_portal:dashboard",
        submitted_by_user=profile.user,
        vendor=None,
        allow_category_creation=profile.can_create_categories,
        force_pending=True,
    )
