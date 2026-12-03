from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.core.paginator import Paginator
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

from .permissions import (
    clear_vendor_login_failures,
    get_active_vendor_profile,
    is_vendor_login_locked,
    record_vendor_login_failure,
    vendor_required,
)
from .services import (
    VendorServiceError,
    create_vendor_product,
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


@vendor_required
def vendor_products_view(request):
    vendor = request.vendor_profile
    status_filter = request.GET.get("approval_status", "").strip()
    qs = Product.objects.filter(vendor=vendor).select_related("category_ref").order_by("-created_at")
    if status_filter in ("approved", "pending", "rejected"):
        qs = qs.filter(approval_status=status_filter)

    paginator = Paginator(qs, 20)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(request, "vendors/products.html", {
        "vendor": vendor,
        "page_obj": page_obj,
        "status_filter": status_filter,
    })


@vendor_required
def vendor_product_add_view(request):
    vendor = request.vendor_profile
    categories = Category.objects.filter(is_active=True).order_by("display_order", "name")
    subcategories = Subcategory.objects.filter(is_active=True).select_related("category").order_by("name")

    if request.method == "POST":
        try:
            product = create_vendor_product(
                vendor,
                request.POST.dict(),
                uploaded_image=request.FILES.get("image"),
                gallery_files=request.FILES.getlist("gallery_images"),
            )
            if product.approval_status == "pending":
                messages.success(request, f"Product '{product.name}' submitted and is now Pending Approval.")
            else:
                messages.success(request, f"Product '{product.name}' published directly to your shop.")
            return redirect("vendors:products")
        except VendorServiceError as exc:
            messages.error(request, exc.message)
        except Exception:
            messages.error(request, "Could not save product. Please verify fields and try again.")

    return render(request, "vendors/product_form.html", {
        "vendor": vendor,
        "categories": categories,
        "subcategories": subcategories,
        "dietary_choices": Product.DIETARY_CHOICES,
        "unit_type_choices": Product.UNIT_TYPE_CHOICES,
        "mode": "add",
    })


@vendor_required
def vendor_product_edit_view(request, product_id):
    vendor = request.vendor_profile
    # Object-level ownership enforcement (returns 404 for another vendor's or Admin product)
    product = get_object_or_404(Product, pk=product_id, vendor=vendor)
    categories = Category.objects.filter(is_active=True).order_by("display_order", "name")
    subcategories = Subcategory.objects.filter(is_active=True).select_related("category").order_by("name")

    if request.method == "POST":
        try:
            updated = update_vendor_product(
                vendor,
                product,
                request.POST.dict(),
                uploaded_image=request.FILES.get("image"),
                gallery_files=request.FILES.getlist("gallery_images"),
            )
            messages.success(request, f"Product '{updated.name}' updated ({updated.get_approval_status_display()}).")
            return redirect("vendors:products")
        except VendorServiceError as exc:
            messages.error(request, exc.message)
        except Exception:
            messages.error(request, "Could not update product.")

    return render(request, "vendors/product_form.html", {
        "vendor": vendor,
        "product": product,
        "categories": categories,
        "subcategories": subcategories,
        "dietary_choices": Product.DIETARY_CHOICES,
        "unit_type_choices": Product.UNIT_TYPE_CHOICES,
        "mode": "edit",
    })


@vendor_required
def vendor_orders_view(request):
    vendor = request.vendor_profile
    vendor_orders = get_vendor_orders_summary(vendor, limit=50)
    return render(request, "vendors/orders.html", {
        "vendor": vendor,
        "vendor_orders": vendor_orders,
    })
