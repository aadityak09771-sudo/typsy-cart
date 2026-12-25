import json
from functools import wraps
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.forms import AuthenticationForm
from django.core.cache import cache
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from rest_framework.authentication import SessionAuthentication, TokenAuthentication
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny

from .models import DeliveryPartner, DeliveryAssignment, OrderStatusHistory
from .forms import DeliveryPartnerRegistrationForm
from .tracking_service import (
    ACTIVE_DELIVERY_STATUSES,
    TERMINAL_DELIVERY_STATUSES,
    build_order_tracking_payload,
    clear_partner_standby_location,
    get_partner_standby_location,
    partner_has_active_delivery,
    set_partner_standby_location,
    stop_location_sharing_if_idle,
    stop_partner_location_sharing,
    update_partner_location,
)
from accounts.services.auth_security import (
    check_login_security_state,
    clear_login_security_state,
    issue_login_captcha,
    record_login_failure,
    verify_login_captcha,
)
from orders.models import Order
from orders.services import sync_coupon_redemption_for_order_status


def _get_client_ip(request):
    """Extract client IP address safely for rate limiting."""
    x_forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if x_forwarded:
        return x_forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR") or "127.0.0.1"


def delivery_partner_required(view_func):
    """
    Decorator to ensure the authenticated user is an active DeliveryPartner.
    Redirects unauthenticated users or customers attempting access.
    """
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not request.user.is_authenticated:
            messages.info(request, "Please log in to your Delivery Partner account.")
            return redirect(f"/delivery/login/?next={request.path}")

        try:
            partner = request.user.delivery_profile
            if not partner.is_active:
                logout(request)
                request.session.flush()
                messages.error(request, "Your delivery partner account has been deactivated. Please contact the administrator.")
                return redirect("delivery:login")
        except DeliveryPartner.DoesNotExist:
            messages.error(request, "Access denied. Your account is not authorized as a delivery partner.")
            return redirect("delivery:login")

        if hasattr(request, "session"):
            request.session["tc_active_portal"] = "driver"
        request.delivery_partner = partner
        return view_func(request, *args, **kwargs)

    return _wrapped_view


def partner_login(request):
    redirect_to = request.POST.get("next") or request.GET.get("next") or "/delivery/dashboard/"

    if request.user.is_authenticated:
        if hasattr(request.user, "delivery_profile") and request.user.delivery_profile.is_active:
            if request.session.get("tc_active_portal") != "customer":
                return redirect("delivery:dashboard")
            if request.GET.get("switch") == "driver":
                request.session["tc_active_portal"] = "driver"
                return redirect("delivery:dashboard")

    ip = _get_client_ip(request)
    ip_cache_key = f"driver_login_failures_{ip}"
    ip_lockout_key = f"driver_login_lockout_{ip}"
    submitted_identifier = str(request.POST.get("username") or "").strip()
    sec = check_login_security_state("driver", request, submitted_identifier)
    captcha_challenge = issue_login_captcha("driver", request) if sec["requires_captcha"] else None

    if request.method == "POST":
        # Check IP & account+IP temporary cooldown (5 failures -> 15m escalating cooldown)
        if cache.get(ip_lockout_key) or sec["locked"]:
            messages.error(request, "Too many failed login attempts from your network. Please wait 15 minutes before trying again.")
            form = AuthenticationForm(request)
            return render(
                request,
                "delivery/login.html",
                {
                    "form": form,
                    "next": redirect_to if redirect_to != "/delivery/dashboard/" else "",
                    "captcha_challenge": issue_login_captcha("driver", request),
                },
                status=429,
            )

        if sec["requires_captcha"]:
            ok_cap, cap_err = verify_login_captcha(
                "driver",
                request,
                request.POST.get("captcha_token", ""),
                request.POST.get("captcha_answer", ""),
            )
            if not ok_cap:
                current_fails = cache.get(ip_cache_key, 0) + 1
                cache.set(ip_cache_key, current_fails, 900)
                fail_state = record_login_failure("driver", request, submitted_identifier)
                if current_fails >= 5 or fail_state["locked"]:
                    cache.set(ip_lockout_key, True, 900)
                messages.error(request, cap_err)
                return render(
                    request,
                    "delivery/login.html",
                    {
                        "form": AuthenticationForm(request, data=request.POST),
                        "next": redirect_to if redirect_to != "/delivery/dashboard/" else "",
                        "captcha_challenge": issue_login_captcha("driver", request),
                    },
                    status=429 if fail_state["locked"] else 400,
                )

        form = AuthenticationForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            try:
                partner = user.delivery_profile
                if not partner.is_active:
                    messages.error(request, "This delivery partner account is deactivated. Contact store admin.")
                    return render(request, "delivery/login.html", {"form": form})

                # Check if password setup has been completed
                if not user.has_usable_password():
                    messages.info(request, "Your account requires initial password setup. Please verify your email below.")
                    return redirect("/driver/login/")

                # Clear rate limit failure counters on successful authentication
                cache.delete(ip_cache_key)
                cache.delete(ip_lockout_key)
                clear_login_security_state("driver", request, submitted_identifier)

                login(request, user, backend="accounts.backends.AutoAdminBackend")
                request.session["tc_active_portal"] = "driver"
                messages.success(request, f"Welcome back, {partner.get_display_name()}! 🛵")

                if redirect_to and url_has_allowed_host_and_scheme(
                    url=redirect_to,
                    allowed_hosts={request.get_host()},
                    require_https=request.is_secure(),
                ):
                    return redirect(redirect_to)

                return redirect("delivery:dashboard")

            except DeliveryPartner.DoesNotExist:
                messages.error(request, "This account is not registered as a Delivery Partner. Please use your driver credentials.")
        else:
            # Increment failure counters (compatible IP key + escalating auth_security)
            current_fails = cache.get(ip_cache_key, 0) + 1
            cache.set(ip_cache_key, current_fails, 900)  # 15 minutes window
            fail_state = record_login_failure("driver", request, submitted_identifier)
            if current_fails >= 5 or fail_state["locked"]:
                cache.set(ip_lockout_key, True, 900)
                messages.error(request, "Too many failed login attempts. Please wait 15 minutes before trying again.")
            else:
                messages.error(request, "Invalid username or password. Please try again.")
            if fail_state["requires_captcha"]:
                captcha_challenge = issue_login_captcha("driver", request)
    else:
        form = AuthenticationForm(request)

    return render(
        request,
        "delivery/login.html",
        {
            "form": form,
            "next": redirect_to if redirect_to != "/delivery/dashboard/" else "",
            "captcha_challenge": captcha_challenge,
            "customer_session_notice": (
                request.user.is_authenticated
                and request.session.get("tc_active_portal") == "customer"
            ),
            "can_switch_to_driver": (
                request.user.is_authenticated
                and hasattr(request.user, "delivery_profile")
                and request.user.delivery_profile.is_active
            ),
        },
    )


def partner_register(request):
    if request.user.is_authenticated:
        if hasattr(request.user, "delivery_profile") and request.user.delivery_profile.is_active:
            if request.session.get("tc_active_portal") != "customer":
                return redirect("delivery:dashboard")
            if request.GET.get("switch") == "driver":
                request.session["tc_active_portal"] = "driver"
                return redirect("delivery:dashboard")

    if request.method == "POST":
        form = DeliveryPartnerRegistrationForm(request.POST)
        if form.is_valid():
            partner = form.save()
            # Log the new partner in automatically
            login(request, partner.user, backend="accounts.backends.AutoAdminBackend")
            request.session["tc_active_portal"] = "driver"
            messages.success(
                request,
                f"🎉 Welcome aboard, {partner.get_display_name()}! Your driver account ({partner.partner_id}) has been created successfully."
            )
            return redirect("delivery:dashboard")
        else:
            messages.error(request, "Please check the form and correct the highlighted fields.")
    else:
        form = DeliveryPartnerRegistrationForm()

    return render(request, "delivery/register.html", {"form": form})


def partner_logout(request):
    if request.user.is_authenticated and hasattr(request.user, "delivery_profile"):
        stop_partner_location_sharing(request.user.delivery_profile, clear_coords=True)
        clear_partner_standby_location(request.user.delivery_profile)
    logout(request)
    request.session.flush()
    messages.success(request, "You have been logged out of the Delivery Partner portal.")
    return redirect("delivery:login")


@delivery_partner_required
def partner_dashboard(request):
    partner = request.user.delivery_profile
    tab = request.GET.get("tab", "all").strip().lower()
    has_active_deliveries = partner_has_active_delivery(partner)
    if partner.is_sharing_location and (partner.availability_status == "offline" or not has_active_deliveries):
        stop_partner_location_sharing(partner, clear_coords=True)

    from delivery.dispatch_service import get_active_offers_for_partner, get_store_pickup_context

    nearby_offers = get_active_offers_for_partner(partner)
    store_pickup = get_store_pickup_context()

    all_assignments = (
        DeliveryAssignment.objects.filter(partner=partner)
        .select_related("order", "order__delivery_address_ref")
        .prefetch_related("order__items")
        .order_by("-assigned_at")
    )

    # Calculate real statistics
    today_date = timezone.localdate()
    counts = {
        "total": all_assignments.count(),
        "today": all_assignments.filter(assigned_at__date=today_date).count(),
        "new_requests": all_assignments.filter(status="Assigned").count(),
        "accepted": all_assignments.filter(status="Accepted").count(),
        "picked_up": all_assignments.filter(status="Picked Up").count(),
        "out_for_delivery": all_assignments.filter(status="Out for Delivery").count(),
        "completed": all_assignments.filter(status="Delivered").count(),
        "failed": all_assignments.filter(status__in=["Delivery Failed", "Rejected"]).count(),
    }

    # Filter assignments by selected tab
    if tab == "new":
        assignments = all_assignments.filter(status="Assigned")
    elif tab == "accepted":
        assignments = all_assignments.filter(status="Accepted")
    elif tab == "picked_up":
        assignments = all_assignments.filter(status="Picked Up")
    elif tab == "out_for_delivery":
        assignments = all_assignments.filter(status="Out for Delivery")
    elif tab == "completed":
        assignments = all_assignments.filter(status="Delivered")
    elif tab == "failed":
        assignments = all_assignments.filter(status__in=["Delivery Failed", "Rejected"])
    else:
        tab = "all"
        assignments = all_assignments

    context = {
        "partner": partner,
        "counts": counts,
        "assignments": assignments,
        "active_tab": tab,
        "has_active_deliveries": has_active_deliveries,
        "nearby_offers": nearby_offers,
        "store_pickup": store_pickup,
        "standby_location": get_partner_standby_location(partner),
        "availability_choices": DeliveryPartner.AVAILABILITY_CHOICES,
    }
    return render(request, "delivery/dashboard.html", context)


@require_POST
@delivery_partner_required
def respond_offer_view(request, order_id):
    partner = request.user.delivery_profile
    action = request.POST.get("action", "").strip().lower()
    reason = request.POST.get("rejection_reason", "").strip()

    from delivery.dispatch_service import respond_to_delivery_offer

    ok, data, _status = respond_to_delivery_offer(partner, order_id, action, reason)
    if ok:
        messages.success(request, data.get("message", "Offer updated."))
        if data.get("redirect_url"):
            return redirect(data["redirect_url"])
    else:
        messages.error(request, data.get("error", "Could not process offer."))
    return redirect("delivery:dashboard")


@delivery_partner_required
def partner_order_detail(request, order_id):
    partner = request.user.delivery_profile
    assignment = get_object_or_404(
        DeliveryAssignment.objects.select_related("order", "order__delivery_address_ref").prefetch_related("order__items"),
        order_id=order_id,
        partner=partner,
    )
    order = assignment.order
    history = order.status_history.all()
    from delivery.dispatch_service import get_order_handover_pin, get_store_pickup_context

    can_view_customer_details = assignment.status in (
        "Picked Up",
        "Out for Delivery",
        "Delivered",
        "Delivery Failed",
    )

    from orders.photo_service import get_order_building_photo_url, is_user_authorized_for_building_photo

    has_building_photo = bool(
        can_view_customer_details
        and order.building_photo
        and not order.building_photo_deleted_at
        and is_user_authorized_for_building_photo(request.user, order)
    )
    building_photo_url = get_order_building_photo_url(order, request=request) if has_building_photo else ""

    context = {
        "partner": partner,
        "assignment": assignment,
        "order": order,
        "history": history,
        "store_pickup": get_store_pickup_context(),
        "can_view_customer_details": can_view_customer_details,
        "has_building_photo": has_building_photo,
        "building_photo_url": building_photo_url,
        "pickup_pin": get_order_handover_pin(order) if assignment.status in ("Assigned", "Accepted", "Picked Up") else "",
        "require_delivery_otp": bool(getattr(settings, "REQUIRE_DELIVERY_OTP", False)),
    }
    return render(request, "delivery/order_detail.html", context)


@require_POST
@delivery_partner_required
def accept_assignment(request, assignment_id):
    partner = request.user.delivery_profile
    assignment = get_object_or_404(DeliveryAssignment, pk=assignment_id, partner=partner)

    if assignment.status != "Assigned":
        messages.error(request, f"Cannot accept order in '{assignment.status}' state.")
        return redirect("delivery:dashboard")

    with transaction.atomic():
        old_status = assignment.order.status
        assignment.status = "Accepted"
        assignment.accepted_at = timezone.now()
        assignment.save(update_fields=["status", "accepted_at", "updated_at"])

        assignment.order.status = "Accepted"
        assignment.order.save(update_fields=["status"])
        from orders.services import attribute_order_tip_to_partner

        attribute_order_tip_to_partner(assignment.order, partner)

        OrderStatusHistory.objects.create(
            order=assignment.order,
            previous_status=old_status,
            new_status="Accepted",
            changed_by=request.user,
            remarks=f"Order accepted by delivery partner {partner.get_display_name()}",
        )

        from orders.notifications import notify_driver_decision

        transaction.on_commit(
            lambda a_id=assignment.pk: notify_driver_decision(
                DeliveryAssignment.objects.select_related("order", "partner").get(pk=a_id),
                accepted=True,
            )
        )

    messages.success(request, f"Order #{assignment.order_id} accepted successfully. Proceed to pickup.")
    return redirect("delivery:dashboard")


@require_POST
@delivery_partner_required
def reject_assignment(request, assignment_id):
    partner = request.user.delivery_profile
    assignment = get_object_or_404(DeliveryAssignment, pk=assignment_id, partner=partner)

    if assignment.status != "Assigned":
        messages.error(request, f"Cannot reject order in '{assignment.status}' state.")
        return redirect("delivery:dashboard")

    reason = request.POST.get("rejection_reason", "").strip()
    if not reason:
        messages.error(request, "Please provide a reason for rejecting this assignment.")
        return redirect("delivery:dashboard")

    with transaction.atomic():
        old_status = assignment.order.status
        assignment.status = "Rejected"
        assignment.rejection_reason = reason
        assignment.save(update_fields=["status", "rejection_reason", "updated_at"])

        assignment.order.status = "Confirmed"
        assignment.order.save(update_fields=["status"])

        OrderStatusHistory.objects.create(
            order=assignment.order,
            previous_status=old_status,
            new_status="Confirmed",
            changed_by=request.user,
            remarks=f"Rejected by partner {partner.get_display_name()}. Reason: {reason}",
        )

        from orders.notifications import notify_driver_decision

        transaction.on_commit(
            lambda a_id=assignment.pk, r=reason: notify_driver_decision(
                DeliveryAssignment.objects.select_related("order", "partner").get(pk=a_id),
                accepted=False,
                reason=r,
            )
        )

    stop_location_sharing_if_idle(partner, clear_terminal_assignment=assignment)
    messages.warning(request, f"Order #{assignment.order_id} was rejected and returned to Admin queue.")
    return redirect("delivery:dashboard")


@require_POST
@delivery_partner_required
def pickup_assignment(request, assignment_id):
    partner = request.user.delivery_profile

    with transaction.atomic():
        assignment = get_object_or_404(
            DeliveryAssignment.objects.select_for_update().select_related("order"),
            pk=assignment_id,
            partner=partner,
        )
        if assignment.status != "Accepted":
            messages.error(request, "Order must be accepted before it can be picked up.")
            return redirect("delivery:dashboard")

        submitted_pin = (request.POST.get("pickup_pin") or "").strip()
        if submitted_pin:
            from delivery.dispatch_service import get_order_handover_pin
            if submitted_pin != get_order_handover_pin(assignment.order):
                messages.error(request, "Incorrect Store Pickup PIN. Please verify the 4-digit code with the store picker.")
                return redirect("delivery:order_detail", order_id=assignment.order_id)

        old_status = assignment.order.status
        assignment.status = "Picked Up"
        assignment.picked_up_at = timezone.now()
        assignment.save(update_fields=["status", "picked_up_at", "updated_at"])

        assignment.order.status = "Picked Up"
        assignment.order.save(update_fields=["status"])

        OrderStatusHistory.objects.create(
            order=assignment.order,
            previous_status=old_status,
            new_status="Picked Up",
            changed_by=request.user,
            remarks=f"Order picked up from store by {partner.get_display_name()}",
        )

        from orders.models import Order
        from orders.notifications import notify_order_status_change

        transaction.on_commit(
            lambda o_id=assignment.order_id, actor=partner.get_display_name(): notify_order_status_change(
                Order.objects.get(pk=o_id),
                "Picked Up",
                actor_name=actor,
            )
        )

    messages.success(request, f"Order #{assignment.order_id} marked as Picked Up. Customer delivery details unlocked.")
    return redirect("delivery:order_detail", order_id=assignment.order_id)


@require_POST
@delivery_partner_required
def out_for_delivery_assignment(request, assignment_id):
    partner = request.user.delivery_profile

    with transaction.atomic():
        assignment = get_object_or_404(
            DeliveryAssignment.objects.select_for_update().select_related("order"),
            pk=assignment_id,
            partner=partner,
        )
        if assignment.status != "Picked Up":
            messages.error(request, "Order must be Picked Up before starting delivery.")
            return redirect("delivery:dashboard")

        old_status = assignment.order.status
        assignment.status = "Out for Delivery"
        assignment.save(update_fields=["status", "updated_at"])

        assignment.order.status = "Out for Delivery"
        assignment.order.save(update_fields=["status"])

        OrderStatusHistory.objects.create(
            order=assignment.order,
            previous_status=old_status,
            new_status="Out for Delivery",
            changed_by=request.user,
            remarks=f"Partner {partner.get_display_name()} is out for delivery to customer",
        )

        from orders.models import Order
        from orders.notifications import notify_order_status_change

        transaction.on_commit(
            lambda o_id=assignment.order_id, actor=partner.get_display_name(): notify_order_status_change(
                Order.objects.get(pk=o_id),
                "Out for Delivery",
                actor_name=actor,
            )
        )

    from django.urls import reverse

    messages.success(request, f"Order #{assignment.order_id} is now Out for Delivery! Live GPS tracking activated.")
    return redirect(f"{reverse('delivery:dashboard')}?gps_autostart=1")


@require_POST
@delivery_partner_required
def deliver_assignment(request, assignment_id):
    partner = request.user.delivery_profile

    with transaction.atomic():
        assignment = get_object_or_404(
            DeliveryAssignment.objects.select_for_update().select_related("order"),
            pk=assignment_id,
            partner=partner,
        )
        if assignment.status != "Out for Delivery":
            messages.error(request, "Order must be Out for Delivery before marking as Delivered.")
            return redirect("delivery:dashboard")

        submitted_otp = (request.POST.get("delivery_otp") or "").strip()
        if submitted_otp or getattr(settings, "REQUIRE_DELIVERY_OTP", False):
            from delivery.dispatch_service import get_order_delivery_otp
            if submitted_otp != get_order_delivery_otp(assignment.order):
                messages.error(request, "Incorrect customer Delivery OTP. Please verify the 4-digit OTP on customer's order screen.")
                return redirect("delivery:order_detail", order_id=assignment.order_id)

        old_status = assignment.order.status
        now = timezone.now()
        assignment.status = "Delivered"
        assignment.delivered_at = now
        assignment.save(update_fields=["status", "delivered_at", "updated_at"])

        assignment.order.status = "Delivered"
        assignment.order.save(update_fields=["status"])
        sync_coupon_redemption_for_order_status(assignment.order, "Delivered", previous_status=old_status)
        from orders.photo_service import delete_order_building_photo
        from orders.services import release_order_tip_on_delivery

        release_order_tip_on_delivery(assignment.order, partner, actor_user=request.user)
        delete_order_building_photo(assignment.order, reason="delivered")

        OrderStatusHistory.objects.create(
            order=assignment.order,
            previous_status=old_status,
            new_status="Delivered",
            changed_by=request.user,
            remarks=f"Order delivered successfully by {partner.get_display_name()}",
        )

        from orders.models import Order
        from orders.notifications import notify_order_status_change

        transaction.on_commit(
            lambda o_id=assignment.order_id, actor=partner.get_display_name(): notify_order_status_change(
                Order.objects.get(pk=o_id),
                "Delivered",
                actor_name=actor,
            )
        )

    stop_location_sharing_if_idle(partner, clear_terminal_assignment=assignment)
    messages.success(request, f"🎉 Order #{assignment.order_id} was successfully delivered!")
    return redirect("delivery:dashboard")


@require_POST
@delivery_partner_required
def fail_assignment(request, assignment_id):
    partner = request.user.delivery_profile
    assignment = get_object_or_404(DeliveryAssignment, pk=assignment_id, partner=partner)

    if assignment.status not in ["Picked Up", "Out for Delivery"]:
        messages.error(request, "Cannot mark this order as failed at the current stage.")
        return redirect("delivery:dashboard")

    reason = request.POST.get("failure_reason", "").strip()
    if not reason:
        messages.error(request, "Please enter a specific reason why the delivery could not be completed.")
        return redirect("delivery:dashboard")

    with transaction.atomic():
        old_status = assignment.order.status
        assignment.status = "Delivery Failed"
        assignment.failure_reason = reason
        assignment.save(update_fields=["status", "failure_reason", "updated_at"])

        assignment.order.status = "Delivery Failed"
        assignment.order.save(update_fields=["status"])
        sync_coupon_redemption_for_order_status(assignment.order, "Delivery Failed", previous_status=old_status)

        OrderStatusHistory.objects.create(
            order=assignment.order,
            previous_status=old_status,
            new_status="Delivery Failed",
            changed_by=request.user,
            remarks=f"Delivery attempt failed. Reason: {reason}",
        )

        from orders.models import Order
        from orders.notifications import notify_order_status_change

        transaction.on_commit(
            lambda o_id=assignment.order_id, actor=partner.get_display_name(), r=reason: notify_order_status_change(
                Order.objects.get(pk=o_id),
                "Delivery Failed",
                actor_name=actor,
                note=r,
            )
        )

    stop_location_sharing_if_idle(partner, clear_terminal_assignment=assignment)
    messages.warning(request, f"Order #{assignment.order_id} marked as Delivery Failed.")
    return redirect("delivery:dashboard")


@delivery_partner_required
def partner_profile(request):
    partner = request.user.delivery_profile

    if request.method == "POST":
        phone = request.POST.get("phone", "").strip()
        address = request.POST.get("address", "").strip()
        vehicle_type = request.POST.get("vehicle_type", "").strip()
        vehicle_number = request.POST.get("vehicle_number", "").strip()
        availability_status = request.POST.get("availability_status", "").strip()

        if phone:
            partner.phone = phone
        partner.address = address
        if vehicle_type in dict(DeliveryPartner.VEHICLE_CHOICES):
            partner.vehicle_type = vehicle_type
        partner.vehicle_number = vehicle_number
        if availability_status in dict(DeliveryPartner.AVAILABILITY_CHOICES):
            partner.availability_status = availability_status

        partner.save()
        if partner.availability_status == "offline":
            stop_partner_location_sharing(partner, clear_coords=True)
            clear_partner_standby_location(partner)
        messages.success(request, "Profile updated successfully.")
        return redirect("delivery:profile")

    context = {
        "partner": partner,
        "vehicle_choices": DeliveryPartner.VEHICLE_CHOICES,
        "availability_choices": DeliveryPartner.AVAILABILITY_CHOICES,
    }
    return render(request, "delivery/profile.html", context)


@require_POST
def update_partner_location_api(request):
    """
    Periodic GPS location update endpoint for explicitly opted-in Delivery Partners
    while available/busy on an active assigned delivery.
    """
    if not request.user.is_authenticated:
        return JsonResponse({"success": False, "error": "Authentication required."}, status=401)
    try:
        partner = request.user.delivery_profile
    except DeliveryPartner.DoesNotExist:
        return JsonResponse({"success": False, "error": "Active Delivery Partner account required."}, status=403)

    if request.content_type and "application/json" in request.content_type.lower():
        try:
            data = json.loads((request.body or b"").decode("utf-8") or "{}")
        except Exception:
            return JsonResponse({"success": False, "error": "Invalid JSON payload."}, status=400)
    else:
        data = request.POST

    ok, payload, status_code = update_partner_location(
        partner=partner,
        raw_lat=data.get("latitude"),
        raw_lng=data.get("longitude"),
        raw_accuracy=data.get("accuracy"),
    )
    return JsonResponse(payload, status=status_code)


@require_POST
def stop_partner_location_api(request):
    """Immediately stop live GPS location sharing for the authenticated Delivery Partner."""
    if not request.user.is_authenticated:
        return JsonResponse({"success": False, "error": "Authentication required."}, status=401)
    try:
        partner = request.user.delivery_profile
    except DeliveryPartner.DoesNotExist:
        return JsonResponse({"success": False, "error": "Active Delivery Partner account required."}, status=403)

    stop_partner_location_sharing(partner, clear_coords=True)
    clear_partner_standby_location(partner)
    return JsonResponse({"success": True, "is_sharing_location": False})


@require_POST
def update_partner_availability_api(request):
    """
    1-click availability status toggle from the Delivery Partner Dashboard
    ('available', 'busy', 'offline'). Persists immediately in the database.
    """
    if not request.user.is_authenticated:
        return JsonResponse({"success": False, "error": "Authentication required."}, status=401)
    try:
        partner = request.user.delivery_profile
    except DeliveryPartner.DoesNotExist:
        return JsonResponse({"success": False, "error": "Active Delivery Partner account required."}, status=403)

    if not partner.is_active:
        return JsonResponse({"success": False, "error": "Your delivery partner account is inactive."}, status=403)

    if request.content_type and "application/json" in request.content_type.lower():
        try:
            data = json.loads((request.body or b"").decode("utf-8") or "{}")
        except Exception:
            return JsonResponse({"success": False, "error": "Invalid JSON payload."}, status=400)
    else:
        data = request.POST

    next_status = str(data.get("availability_status") or "").strip().lower()
    valid_choices = dict(DeliveryPartner.AVAILABILITY_CHOICES)
    if next_status not in valid_choices:
        return JsonResponse(
            {"success": False, "error": "Invalid status. Choose available, busy, or offline."},
            status=400,
        )

    partner.availability_status = next_status
    partner.save(update_fields=["availability_status", "updated_at"])

    if next_status == "offline":
        stop_partner_location_sharing(partner, clear_coords=True)
        clear_partner_standby_location(partner)

    return JsonResponse({
        "success": True,
        "availability_status": partner.availability_status,
        "status_label": partner.get_availability_status_display(),
        "is_sharing_location": partner.is_sharing_location,
        "message": f"Status switched to {partner.get_availability_status_display()}.",
    })


@require_POST
def update_partner_standby_location_api(request):
    """
    Allow online ('available'/'busy') drivers—even when idle—to share GPS check-in
    coordinates for nearby auto-dispatch without exposing customer tracking.
    """
    if not request.user.is_authenticated:
        return JsonResponse({"success": False, "error": "Authentication required."}, status=401)
    try:
        partner = request.user.delivery_profile
    except DeliveryPartner.DoesNotExist:
        return JsonResponse({"success": False, "error": "Active Delivery Partner account required."}, status=403)

    if request.content_type and "application/json" in request.content_type.lower():
        try:
            data = json.loads((request.body or b"").decode("utf-8") or "{}")
        except Exception:
            return JsonResponse({"success": False, "error": "Invalid JSON payload."}, status=400)
    else:
        data = request.POST

    ok, payload, status_code = set_partner_standby_location(
        partner=partner,
        raw_lat=data.get("latitude"),
        raw_lng=data.get("longitude"),
        raw_accuracy=data.get("accuracy"),
    )
    return JsonResponse(payload, status=status_code)


@api_view(["GET"])
@authentication_classes([TokenAuthentication, SessionAuthentication])
@permission_classes([AllowAny])
def order_tracking_api(request, order_id):
    """
    Read-only live delivery tracking JSON endpoint.
    Strictly restricted to the order owner, assigned delivery partner, or authorized admin.
    Supports both DRF TokenAuthentication and Django SessionAuthentication.
    """
    if not request.user.is_authenticated:
        return JsonResponse({"success": False, "error": "Please sign in to view live order tracking."}, status=401)

    order = (
        Order.objects.select_related(
            "delivery_assignment",
            "delivery_assignment__partner",
            "delivery_assignment__partner__user",
        )
        .filter(pk=order_id)
        .first()
    )
    if not order:
        return JsonResponse({"success": False, "error": "Order not found."}, status=404)

    payload, status_code = build_order_tracking_payload(order, request.user)
    if status_code == 403:
        # Return 404 instead of 403 so unauthorized callers cannot enumerate valid order IDs.
        return JsonResponse({"success": False, "error": "Order not found."}, status=404)
    return JsonResponse(payload, status=status_code)
