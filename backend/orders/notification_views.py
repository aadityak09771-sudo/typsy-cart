import json

from django.core.cache import cache
from django.db import transaction
from django.http import JsonResponse
from django.utils import timezone
from rest_framework.authentication import SessionAuthentication, TokenAuthentication
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny

from delivery.models import DeliveryAssignment, OrderStatusHistory
from delivery.tracking_service import stop_location_sharing_if_idle
from orders.models import PortalNotification
from orders.notifications import (
    notify_driver_decision,
    resolve_portal_role,
    serialize_notification,
)


def _require_authenticated_json(request):
    if not request.user.is_authenticated or not request.user.is_active:
        return JsonResponse({"error": "Authentication required."}, status=401)
    return None


@api_view(["GET"])
@authentication_classes([TokenAuthentication, SessionAuthentication])
@permission_classes([AllowAny])
def notifications_feed_api(request):
    auth_err = _require_authenticated_json(request)
    if auth_err:
        return auth_err

    requested_role = request.GET.get("role", "").strip().lower()
    role = resolve_portal_role(request.user, requested_role)
    if not role:
        return JsonResponse({"error": "Forbidden for this notification role."}, status=403)

    if role in ("admin", "driver") and cache.add("tc:dispatch_expiry_throttle", 1, timeout=5):
        from delivery.dispatch_service import check_and_handle_expired_offers

        check_and_handle_expired_offers()

    base_qs = PortalNotification.objects.filter(recipient=request.user, role=role)
    unread_count = base_qs.filter(is_read=False).count()
    latest_id = base_qs.order_by("-id").values_list("id", flat=True).first() or 0

    qs = base_qs
    if request.GET.get("filter", "").strip().lower() == "unread":
        qs = qs.filter(is_read=False)

    raw_since = request.GET.get("since_id", "").strip()
    if raw_since:
        try:
            since_id = int(raw_since)
            if since_id > 0:
                qs = qs.filter(id__gt=since_id)
        except ValueError:
            return JsonResponse({"error": "Invalid since_id."}, status=400)

    try:
        limit = min(max(int(request.GET.get("limit", 25)), 1), 50)
    except ValueError:
        limit = 25

    items = [serialize_notification(n) for n in qs.order_by("-id")[:limit]]
    return JsonResponse(
        {
            "ok": True,
            "role": role,
            "unread_count": unread_count,
            "latest_id": latest_id,
            "notifications": items,
        }
    )


@api_view(["POST"])
@authentication_classes([TokenAuthentication, SessionAuthentication])
@permission_classes([AllowAny])
def notification_mark_read_api(request, notif_id):
    auth_err = _require_authenticated_json(request)
    if auth_err:
        return auth_err

    notif = PortalNotification.objects.filter(pk=notif_id, recipient=request.user).first()
    if not notif:
        return JsonResponse({"error": "Notification not found."}, status=404)

    if not notif.is_read:
        notif.is_read = True
        notif.read_at = timezone.now()
        notif.save(update_fields=["is_read", "read_at"])

    unread_count = PortalNotification.objects.filter(
        recipient=request.user, role=notif.role, is_read=False
    ).count()
    return JsonResponse({"ok": True, "id": notif.id, "unread_count": unread_count})


@api_view(["POST"])
@authentication_classes([TokenAuthentication, SessionAuthentication])
@permission_classes([AllowAny])
def notification_mark_all_read_api(request):
    auth_err = _require_authenticated_json(request)
    if auth_err:
        return auth_err

    payload = request.data if isinstance(request.data, dict) else {}
    requested_role = str(payload.get("role") or request.POST.get("role") or "").strip().lower()

    role = resolve_portal_role(request.user, requested_role)
    if not role:
        return JsonResponse({"error": "Forbidden for this notification role."}, status=403)

    now = timezone.now()
    updated = PortalNotification.objects.filter(
        recipient=request.user, role=role, is_read=False
    ).update(is_read=True, read_at=now)
    return JsonResponse({"ok": True, "role": role, "marked_count": updated, "unread_count": 0})


@api_view(["POST"])
@authentication_classes([TokenAuthentication, SessionAuthentication])
@permission_classes([AllowAny])
def notification_driver_action_api(request, assignment_id):
    auth_err = _require_authenticated_json(request)
    if auth_err:
        return auth_err

    partner = getattr(request.user, "delivery_profile", None)
    if not partner or not partner.is_active:
        return JsonResponse({"error": "Active delivery partner account required."}, status=403)

    payload = request.data if isinstance(request.data, dict) else {}

    action = str(request.POST.get("action") or payload.get("action") or "").strip().lower()
    reason = str(request.POST.get("rejection_reason") or payload.get("rejection_reason") or "").strip()

    if action not in ("accept", "reject"):
        return JsonResponse({"error": "Action must be 'accept' or 'reject'."}, status=400)
    if action == "reject" and not reason:
        return JsonResponse({"error": "Please provide a reason for rejecting this assignment."}, status=400)

    with transaction.atomic():
        assignment = (
            DeliveryAssignment.objects.select_for_update()
            .select_related("order", "partner")
            .filter(pk=assignment_id, partner=partner)
            .first()
        )
        if not assignment:
            return JsonResponse({"error": "Delivery assignment not found."}, status=404)

        if assignment.status != "Assigned":
            return JsonResponse(
                {"error": f"Cannot {action} order in '{assignment.status}' state."},
                status=409,
            )

        old_status = assignment.order.status
        if action == "accept":
            assignment.status = "Accepted"
            assignment.accepted_at = timezone.now()
            assignment.save(update_fields=["status", "accepted_at", "updated_at"])
            assignment.order.status = "Accepted"
            assignment.order.save(update_fields=["status"])
            OrderStatusHistory.objects.create(
                order=assignment.order,
                previous_status=old_status,
                new_status="Accepted",
                changed_by=request.user,
                remarks=f"Order accepted by delivery partner {partner.get_display_name()}",
            )
            msg = f"Order #{assignment.order_id} accepted. Opening order details..."
            redirect_url = f"/delivery/orders/{assignment.order_id}/"
        else:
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
            msg = f"Order #{assignment.order_id} rejected and returned to Admin."
            redirect_url = "/delivery/dashboard/"

        PortalNotification.objects.filter(
            recipient=request.user,
            role="driver",
            order_id=assignment.order_id,
            is_read=False,
        ).update(is_read=True, read_at=timezone.now())

    if action == "accept":
        notify_driver_decision(assignment, accepted=True)
    else:
        stop_location_sharing_if_idle(partner, clear_terminal_assignment=assignment)
        notify_driver_decision(assignment, accepted=False, reason=reason)

    return JsonResponse({"ok": True, "action": action, "message": msg, "redirect_url": redirect_url})
