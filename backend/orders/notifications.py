import logging
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import IntegrityError
from django.db.models import Q
from django.utils import timezone

from orders.models import Order, PortalNotification

logger = logging.getLogger(__name__)
User = get_user_model()


def _active_admin_users():
    return User.objects.filter(is_active=True).filter(Q(is_superuser=True) | Q(is_staff=True))


def _active_order_staff_users():
    from staff_portal.models import StaffProfile

    return (
        StaffProfile.objects.select_related("user")
        .filter(is_active=True, user__is_active=True)
        .filter(Q(can_view_orders=True) | Q(can_process_orders=True))
    )


def _active_packing_staff_users():
    from staff_portal.models import StaffProfile

    return (
        StaffProfile.objects.select_related("user")
        .filter(is_active=True, user__is_active=True, can_pack_orders=True)
    )


def resolve_portal_role(user, requested_role: str = "") -> str | None:
    """
    Validate and return the authorized notification role for `user`.
    Prevents horizontal/vertical role spoofing across portals.
    """
    if not user or not getattr(user, "is_authenticated", False) or not getattr(user, "is_active", False):
        return None

    req = (requested_role or "").strip().lower()

    is_admin = bool(getattr(user, "is_superuser", False) or getattr(user, "is_staff", False))
    partner = getattr(user, "delivery_profile", None)
    is_driver = bool(partner and getattr(partner, "is_active", False))

    from staff_portal.permissions import get_active_staff_profile

    staff_profile = get_active_staff_profile(user)
    is_staff_portal = staff_profile is not None

    if req == "admin":
        return "admin" if is_admin else None
    if req == "driver":
        return "driver" if is_driver else None
    if req == "staff":
        return "staff" if is_staff_portal else None
    if req == "customer":
        return "customer"

    if is_admin:
        return "admin"
    if is_driver:
        return "driver"
    if is_staff_portal:
        return "staff"
    return "customer"


def serialize_notification(notification: PortalNotification) -> dict:
    local_dt = timezone.localtime(notification.created_at)
    return {
        "id": notification.id,
        "role": notification.role,
        "event_type": notification.event_type,
        "order_id": notification.order_id,
        "title": notification.title,
        "message": notification.message,
        "action_url": notification.action_url,
        "metadata": notification.metadata or {},
        "is_read": notification.is_read,
        "created_at": notification.created_at.isoformat(),
        "created_at_display": local_dt.strftime("%d %b, %I:%M %p"),
    }


def create_notification(
    *,
    recipient,
    role: str,
    event_type: str,
    event_key: str,
    title: str,
    message: str,
    order: Order | None = None,
    action_url: str = "",
    metadata: dict | None = None,
) -> PortalNotification | None:
    """Idempotently create a PortalNotification using `event_key`."""
    if not recipient or not getattr(recipient, "pk", None):
        return None
    try:
        notif, _created = PortalNotification.objects.get_or_create(
            event_key=event_key[:140],
            defaults={
                "recipient": recipient,
                "role": role,
                "event_type": event_type,
                "order": order,
                "title": title[:140],
                "message": message,
                "action_url": action_url[:255],
                "metadata": metadata or {},
            },
        )
        return notif
    except IntegrityError:
        return PortalNotification.objects.filter(event_key=event_key[:140]).first()
    except Exception:
        logger.exception("Failed creating notification event_key=%s", event_key)
        return None


def _order_item_count(order: Order) -> int:
    return sum(item.quantity for item in order.items.all())


def notify_order_placed(order: Order) -> None:
    """Notify Admin Panel and authorized order-processing Staff when a new order is placed."""
    try:
        item_count = _order_item_count(order)
        local_time = timezone.localtime(order.created_at).strftime("%d %b, %I:%M %p")
        total_str = f"{Decimal(order.total_amount):.2f}"

        for admin_user in _active_admin_users():
            create_notification(
                recipient=admin_user,
                role="admin",
                event_type="new_order",
                event_key=f"admin:u{admin_user.pk}:order:{order.pk}:new",
                order=order,
                title="New Order Received!",
                message=(
                    f"Order #{order.pk} by {order.full_name} • "
                    f"{item_count} item(s) • ₹{total_str} • {local_time}"
                ),
                action_url=f"/admin/orders/order/{order.pk}/change/",
                metadata={
                    "order_id": order.pk,
                    "customer_name": order.full_name,
                    "item_count": item_count,
                    "total_amount": total_str,
                    "order_time": local_time,
                },
            )

        if order.user_id:
            create_notification(
                recipient=order.user,
                role="customer",
                event_type="order_placed",
                event_key=f"customer:u{order.user_id}:order:{order.pk}:placed",
                order=order,
                title="Order Placed Successfully!",
                message=f"Order #{order.pk} placed successfully! Total: ₹{total_str} ({order.payment_method}).",
                action_url=f"/track-order/?order_id={order.pk}",
                metadata={"order_id": order.pk, "total_amount": total_str, "status": order.status},
            )

        for staff_profile in _active_order_staff_users():
            create_notification(
                recipient=staff_profile.user,
                role="staff",
                event_type="staff_new_order",
                event_key=f"staff:u{staff_profile.user_id}:order:{order.pk}:new",
                order=order,
                title="New Order to Process",
                message=f"Order #{order.pk} • {item_count} item(s) ready for processing/packing.",
                action_url="/staff/orders/",
                metadata={
                    "order_id": order.pk,
                    "item_count": item_count,
                    "status": order.status,
                },
            )

        order_items = list(order.items.all())
        items_preview = ", ".join(f"{it.product_name} x {it.quantity}" for it in order_items[:3])
        if len(order_items) > 3:
            items_preview += f" (+{len(order_items) - 3} more)"

        assigned_picker = None
        try:
            from staff_portal.services import auto_assign_free_picker
            assigned_picker = auto_assign_free_picker(order, notify=False)
        except Exception:
            logger.exception("Auto-picker assignment failed cleanly for order #%s", order.pk)

        for staff_profile in _active_packing_staff_users():
            create_notification(
                recipient=staff_profile.user,
                role="staff",
                event_type="staff_packing_new_order",
                event_key=f"staff:u{staff_profile.user_id}:order:{order.pk}:pack_new",
                order=order,
                title="New Order – Items Ready for Packing",
                message=f"Order #{order.pk} • {item_count} item(s): {items_preview}",
                action_url="/staff/packing/",
                metadata={
                    "order_id": order.pk,
                    "item_count": item_count,
                    "status": order.status,
                    "assigned_to_you": bool(assigned_picker and assigned_picker.pk == staff_profile.pk),
                },
            )
    except Exception:
        logger.exception("Failed dispatching notify_order_placed for order #%s", order.pk)


CUSTOMER_STATUS_MESSAGES = {
    "Confirmed": ("Order Confirmed", "Your order has been confirmed."),
    "Processing": ("Order Being Packed", "Your order is being packed."),
    "Packed": ("Order Ready for Pickup", "Your order is ready for pickup."),
    "Assigned": ("Delivery Partner Assigned", "Delivery partner assigned."),
    "Out for Delivery": ("Out for Delivery", "Your order is out for delivery."),
    "Delivered": ("Order Delivered", "Your order has been delivered."),
    "Cancelled": ("Order Cancelled", "Your order was cancelled."),
}


def notify_order_status_change(
    order: Order,
    new_status: str,
    *,
    actor_name: str = "",
    note: str = "",
    event_seq: str = "",
) -> None:
    """Notify Customer (own orders only) and Admin for key order lifecycle events."""
    try:
        suffix = f":{event_seq}" if event_seq else ""
        if order.user_id and new_status in CUSTOMER_STATUS_MESSAGES:
            title, base_msg = CUSTOMER_STATUS_MESSAGES[new_status]
            create_notification(
                recipient=order.user,
                role="customer",
                event_type=f"order_{new_status.lower().replace(' ', '_')}",
                event_key=f"customer:u{order.user_id}:order:{order.pk}:{new_status}{suffix}",
                order=order,
                title=title,
                message=f"Order #{order.pk}: {base_msg}",
                action_url=f"/track-order/?order_id={order.pk}",
                metadata={"order_id": order.pk, "status": new_status},
            )

        admin_payload = None
        if new_status == "Cancelled":
            admin_payload = (
                "order_cancelled",
                "Order Cancelled",
                f"Order #{order.pk} was cancelled by {actor_name or order.full_name}.",
            )
        elif new_status == "Packed":
            admin_payload = (
                "order_packed",
                "Order Packed & Ready",
                f"Order #{order.pk} has been packed{f' by {actor_name}' if actor_name else ''} and is ready for pickup.",
            )
        elif new_status == "Picked Up":
            admin_payload = (
                "order_picked_up",
                "Order Picked Up",
                f"Order #{order.pk} was picked up{f' by {actor_name}' if actor_name else ''}.",
            )
        elif new_status == "Out for Delivery":
            admin_payload = (
                "order_out_for_delivery",
                "Order Out for Delivery",
                f"Order #{order.pk} is out for delivery{f' with {actor_name}' if actor_name else ''}.",
            )
        elif new_status == "Delivered":
            admin_payload = (
                "order_delivered",
                "Order Delivered",
                f"Order #{order.pk} was successfully delivered{f' by {actor_name}' if actor_name else ''}.",
            )
        elif new_status == "Delivery Failed":
            reason_text = f" Reason: {note}" if note else ""
            admin_payload = (
                "delivery_failed",
                "Delivery Issue Reported",
                f"Order #{order.pk} delivery failed{f' ({actor_name})' if actor_name else ''}.{reason_text}",
            )

        if admin_payload:
            ev_type, title, msg = admin_payload
            for admin_user in _active_admin_users():
                create_notification(
                    recipient=admin_user,
                    role="admin",
                    event_type=ev_type,
                    event_key=f"admin:u{admin_user.pk}:order:{order.pk}:{ev_type}{suffix}",
                    order=order,
                    title=title,
                    message=msg,
                    action_url=f"/admin/orders/order/{order.pk}/change/",
                    metadata={"order_id": order.pk, "status": new_status},
                )
    except Exception:
        logger.exception("Failed dispatching notify_order_status_change for order #%s", order.pk)


def notify_driver_assigned(assignment, *, updated: bool = False) -> None:
    """Notify the specific assigned DeliveryPartner (and customer) on assignment."""
    try:
        order = assignment.order
        partner = assignment.partner
        if not partner or not partner.user_id:
            return

        item_count = _order_item_count(order)
        area = f"{order.city} ({order.pincode})".strip()
        dist_part = (
            f" • ~{assignment.estimated_distance_km} km"
            if assignment.estimated_distance_km is not None
            else ""
        )
        title = "Delivery Assignment Updated" if updated else "New Delivery Assigned!"
        ev_type = "assignment_updated" if updated else "assignment_new"
        ts_ver = int((assignment.updated_at or timezone.now()).timestamp())

        create_notification(
            recipient=partner.user,
            role="driver",
            event_type=ev_type,
            event_key=f"driver:u{partner.user_id}:assign:{assignment.pk}:{ev_type}:{ts_ver}",
            order=order,
            title=title,
            message=f"Order #{order.pk} • {area}{dist_part} • {item_count} item(s)",
            action_url=f"/delivery/orders/{order.pk}/",
            metadata={
                "order_id": order.pk,
                "assignment_id": assignment.pk,
                "area": area,
                "distance_km": str(assignment.estimated_distance_km) if assignment.estimated_distance_km is not None else None,
                "item_count": item_count,
                "can_accept_reject": assignment.status == "Assigned",
            },
        )

        notify_order_status_change(order, "Assigned", event_seq=str(ts_ver))
    except Exception:
        logger.exception("Failed dispatching notify_driver_assigned for assignment #%s", assignment.pk)


def notify_driver_decision(assignment, *, accepted: bool, reason: str = "") -> None:
    """Notify Admin when a driver accepts or rejects an assignment."""
    try:
        order = assignment.order
        partner_name = assignment.partner.get_display_name()
        ev_type = "assignment_accepted" if accepted else "assignment_rejected"
        title = "Driver Accepted Assignment" if accepted else "Driver Rejected Assignment"
        msg = (
            f"Order #{order.pk} accepted by {partner_name}."
            if accepted
            else f"Order #{order.pk} rejected by {partner_name}. Reason: {reason}"
        )
        ts_ver = int((assignment.updated_at or timezone.now()).timestamp())

        for admin_user in _active_admin_users():
            create_notification(
                recipient=admin_user,
                role="admin",
                event_type=ev_type,
                event_key=f"admin:u{admin_user.pk}:assign:{assignment.pk}:{ev_type}:{ts_ver}",
                order=order,
                title=title,
                message=msg,
                action_url=f"/admin/orders/order/{order.pk}/change/",
                metadata={"order_id": order.pk, "assignment_id": assignment.pk, "partner": partner_name},
            )
    except Exception:
        logger.exception("Failed dispatching notify_driver_decision for assignment #%s", assignment.pk)


def notify_driver_assignment_cancelled(assignment, *, reason: str = "") -> None:
    """Notify the assigned driver when Admin cancels their assignment."""
    try:
        partner = assignment.partner
        if not partner or not partner.user_id:
            return
        ts_ver = int((assignment.updated_at or timezone.now()).timestamp())
        create_notification(
            recipient=partner.user,
            role="driver",
            event_type="assignment_cancelled",
            event_key=f"driver:u{partner.user_id}:assign:{assignment.pk}:cancelled:{ts_ver}",
            order=assignment.order,
            title="Assignment Cancelled",
            message=reason or f"Assignment for Order #{assignment.order_id} was cancelled by Admin.",
            action_url="/delivery/dashboard/",
            metadata={"order_id": assignment.order_id, "assignment_id": assignment.pk},
        )
    except Exception:
        logger.exception("Failed dispatching notify_driver_assignment_cancelled for assignment #%s", assignment.pk)


def notify_driver_nearby(order: Order, distance_km: Decimal | float) -> None:
    """Notify Customer once when reliable GPS distance shows driver <= 0.5 km away."""
    try:
        if not order.user_id:
            return
        dist = Decimal(str(distance_km))
        if dist > Decimal("0.50"):
            return
        create_notification(
            recipient=order.user,
            role="customer",
            event_type="driver_nearby",
            event_key=f"customer:u{order.user_id}:order:{order.pk}:nearby",
            order=order,
            title="Delivery Partner Nearby",
            message=f"Order #{order.pk}: Your delivery partner is nearby (~{dist:.2f} km away).",
            action_url=f"/track-order/?order_id={order.pk}",
            metadata={"order_id": order.pk, "distance_km": str(dist)},
        )
    except Exception:
        logger.exception("Failed dispatching notify_driver_nearby for order #%s", order.pk)


LOW_STOCK_THRESHOLD = 10


def notify_low_stock_for_order(order: Order) -> None:
    """
    Notify Admin when checkout reduces available product/variant stock to <= 10.
    Avoids duplicate alerts while an unread low-stock alert already exists for the item.
    """
    try:
        for item in order.items.select_related("product", "variant").all():
            if item.variant_id and item.variant:
                remaining = int(item.variant.stock)
                target_key = f"v{item.variant_id}"
                label = f"{item.product_name} ({item.variant_name})" if item.variant_name else item.product_name
            elif item.product_id and item.product:
                remaining = int(item.product.stock)
                target_key = f"p{item.product_id}"
                label = item.product_name
            else:
                continue

            if remaining > LOW_STOCK_THRESHOLD:
                continue

            title = "Low Stock Alert" if remaining > 0 else "Out of Stock Alert"
            msg = f"{label} has only {remaining} unit(s) left after Order #{order.pk}."
            for admin_user in _active_admin_users():
                already_unread = PortalNotification.objects.filter(
                    recipient=admin_user,
                    role="admin",
                    event_type="low_stock",
                    is_read=False,
                    metadata__target_key=target_key,
                ).exists()
                if already_unread:
                    continue
                create_notification(
                    recipient=admin_user,
                    role="admin",
                    event_type="low_stock",
                    event_key=f"admin:u{admin_user.pk}:low_stock:{target_key}:o{order.pk}",
                    order=order,
                    title=title,
                    message=msg,
                    action_url="/admin/inventory/",
                    metadata={
                        "order_id": order.pk,
                        "target_key": target_key,
                        "remaining_stock": remaining,
                    },
                )
    except Exception:
        logger.exception("Failed dispatching notify_low_stock_for_order for order #%s", order.pk)


def notify_packing_issue(
    order: Order,
    *,
    product_name: str,
    ordered_qty: int,
    available_qty: int,
    note: str = "",
    actor_name: str = "",
) -> None:
    """Notify Admin when Inventory Manager reports a short-quantity or packing issue."""
    try:
        ts_seq = int(timezone.now().timestamp() * 1000)
        note_part = f" Note: {note}" if note else ""
        actor_part = f" (Reported by {actor_name})" if actor_name else ""
        msg = (
            f"Order #{order.pk} — {product_name}: ordered {ordered_qty}, "
            f"available {available_qty}.{note_part}{actor_part}"
        )
        for admin_user in _active_admin_users():
            create_notification(
                recipient=admin_user,
                role="admin",
                event_type="packing_issue",
                event_key=f"admin:u{admin_user.pk}:order:{order.pk}:packing_issue:{ts_seq}",
                order=order,
                title="Packing Issue / Short Quantity",
                message=msg,
                action_url=f"/admin/orders/order/{order.pk}/change/",
                metadata={
                    "order_id": order.pk,
                    "product_name": product_name,
                    "ordered_qty": ordered_qty,
                    "available_qty": available_qty,
                },
            )
    except Exception:
        logger.exception("Failed dispatching notify_packing_issue for order #%s", order.pk)


def notify_product_approval_requested(product, submitted_by_user=None) -> None:
    """Notify Admin when staff or vendor submits a product requiring approval."""
    try:
        submitter = (
            getattr(submitted_by_user, "username", "")
            or getattr(getattr(product, "submitted_by", None), "username", "")
            or "Portal User"
        )
        for admin_user in _active_admin_users():
            create_notification(
                recipient=admin_user,
                role="admin",
                event_type="product_approval_request",
                event_key=f"admin:u{admin_user.pk}:product:{product.pk}:approval_req",
                title="New Product Approval Request",
                message=f"Product '{product.name}' submitted by {submitter} is awaiting Admin approval.",
                action_url="/admin/approvals/",
                metadata={"product_id": product.pk, "product_name": product.name, "submitter": submitter},
            )
    except Exception:
        logger.exception("Failed dispatching notify_product_approval_requested for product #%s", product.pk)


def notify_product_approval_decision(product, *, approved: bool, reason: str = "") -> None:
    """Notify the submitting Staff member when Admin approves or rejects their product."""
    try:
        submitter = getattr(product, "submitted_by", None)
        if not submitter:
            return
        from staff_portal.permissions import get_active_staff_profile

        staff_profile = get_active_staff_profile(submitter)
        if staff_profile is None:
            return

        ev_type = "product_approved" if approved else "product_rejected"
        title = "Product Approved" if approved else "Product Rejected"
        msg = (
            f"Your submitted product '{product.name}' was approved and published live."
            if approved
            else f"Your submitted product '{product.name}' was rejected. Reason: {reason}"
        )
        ts_ver = int(timezone.now().timestamp() * 1000)
        create_notification(
            recipient=submitter,
            role="staff",
            event_type=ev_type,
            event_key=f"staff:u{submitter.pk}:product:{product.pk}:{ev_type}:{ts_ver}",
            title=title,
            message=msg,
            action_url="/staff/products/",
            metadata={"product_id": product.pk, "approved": approved},
        )
    except Exception:
        logger.exception("Failed dispatching notify_product_approval_decision for product #%s", product.pk)
