import json
import logging
from urllib.request import Request, urlopen

from django.contrib import admin, messages
from django.db import transaction
from django.db.models import F
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import path, reverse
from django.utils.html import format_html
from django.utils.safestring import mark_safe

from accounts.models import PushDevice
from delivery.models import DeliveryPartner, DeliveryAssignment, OrderStatusHistory
from products.models import Product, ProductVariant
from .models import Cart, CartItem, Order, OrderItem, Coupon, CouponRedemption
from .services import sync_coupon_redemption_for_order_status

logger = logging.getLogger(__name__)


def send_order_status_notification(user_id, order_id, new_status):
    """
    Send order status notification to all registered devices
    belonging to the logged-in customer.
    """
    try:
        push_tokens = list(
            PushDevice.objects.filter(user_id=user_id)
            .values_list("expo_push_token", flat=True)
        )

        if not push_tokens:
            return

        messages_list = []

        for push_token in push_tokens:
            messages_list.append({
                "to": push_token,
                "sound": "default",
                "title": "Tipsy Cart - Order Update",
                "body": f"Your order #{order_id} is now {new_status}.",
                "channelId": "default",
                "priority": "high",
                "data": {
                    "orderId": order_id,
                    "status": new_status,
                },
            })

        for start in range(0, len(messages_list), 100):
            batch = messages_list[start:start + 100]
            payload = json.dumps(batch).encode("utf-8")

            request = Request(
                "https://exp.host/--/api/v2/push/send",
                data=payload,
                headers={
                    "Accept": "application/json",
                    "Content-Type": "application/json",
                },
                method="POST",
            )

            with urlopen(request, timeout=15) as response:
                response.read()

    except Exception:
        logger.exception(
            "Failed to send order notification for order #%s",
            order_id,
        )


class CartItemInline(admin.TabularInline):
    model = CartItem
    extra = 0


@admin.register(Cart)
class CartAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "customer_display",
        "items_count",
        "cart_total_display",
        "created_at",
        "updated_at",
    )
    search_fields = (
        "user__username",
        "user__email",
        "user__first_name",
        "user__last_name",
    )
    inlines = [CartItemInline]
    list_per_page = 25

    @admin.display(description="Customer")
    def customer_display(self, obj):
        return obj.user.get_full_name() or obj.user.username

    @admin.display(description="Total Items")
    def items_count(self, obj):
        return sum(item.quantity for item in obj.items.all())

    @admin.display(description="Cart Total")
    def cart_total_display(self, obj):
        val = sum(item.subtotal for item in obj.items.all())
        return format_html("<strong>₹{}</strong>", val)


@admin.register(Coupon)
class CouponAdmin(admin.ModelAdmin):
    list_display = (
        "code",
        "discount_type",
        "discount_value_display",
        "min_order_amount",
        "max_discount_amount",
        "first_order_only",
        "per_user_limit",
        "exclude_discounted_items",
        "times_used",
        "usage_limit",
        "is_active",
        "start_date",
        "end_date",
        "created_at",
    )
    list_filter = (
        "discount_type",
        "is_active",
        "first_order_only",
        "exclude_discounted_items",
        "start_date",
        "end_date",
    )
    search_fields = ("code",)
    list_editable = ("is_active",)
    list_per_page = 25

    fieldsets = (
        ("Coupon Code", {"fields": ("code", "is_active")}),
        ("Discount Rules", {"fields": ("discount_type", "discount_value", "min_order_amount", "max_discount_amount")}),
        ("Eligibility & Stacking", {"fields": ("first_order_only", "per_user_limit", "exclude_discounted_items")}),
        ("Usage & Limits", {"fields": ("usage_limit", "times_used")}),
        ("Validity Period", {"fields": ("start_date", "end_date")}),
    )
    readonly_fields = ("times_used",)

    @admin.display(description="Discount")
    def discount_value_display(self, obj):
        if obj.discount_type == "percentage":
            return format_html('<span style="color: #b91c1c; font-weight: 700;">{}% OFF</span>', obj.discount_value)
        return format_html('<span style="color: #15803d; font-weight: 700;">₹{} OFF</span>', obj.discount_value)


@admin.register(CouponRedemption)
class CouponRedemptionAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "coupon",
        "user",
        "order",
        "status",
        "is_active",
        "discount_amount",
        "created_at",
    )
    list_filter = ("status", "is_active", "coupon")
    search_fields = ("coupon__code", "user__username", "user__email", "order__id")
    readonly_fields = (
        "coupon",
        "user",
        "order",
        "status",
        "is_active",
        "enforce_single_per_user",
        "discount_amount",
        "created_at",
        "updated_at",
    )
    list_per_page = 25

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(CartItem)
class CartItemAdmin(admin.ModelAdmin):
    list_display = ("id", "cart", "product", "quantity")
    search_fields = ("product__name", "cart__user__username")
    list_per_page = 25


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    fields = ("product_name", "variant_name", "variant_sku", "price", "quantity", "product")
    readonly_fields = ("product_name", "variant_name", "variant_sku", "price", "quantity", "product")

    def has_add_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class OrderStatusHistoryInline(admin.TabularInline):
    model = OrderStatusHistory
    extra = 0
    fields = ("previous_status", "new_status", "changed_by", "remarks", "created_at")
    readonly_fields = ("previous_status", "new_status", "changed_by", "remarks", "created_at")
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "customer_display",
        "phone",
        "city",
        "pincode",
        "total_amount",
        "payment_method",
        "order_status_badge",
        "delivery_partner_display",
        "created_at",
    )

    list_filter = (
        "status",
        "payment_method",
        "delivery_assignment__partner",
        "delivery_assignment__status",
        "created_at",
    )

    search_fields = (
        "id",
        "full_name",
        "phone",
        "address",
        "city",
        "state",
        "pincode",
        "user__username",
        "user__email",
        "delivery_assignment__partner__full_name",
        "delivery_assignment__partner__phone",
    )

    readonly_fields = (
        "user",
        "full_name",
        "phone",
        "address_label",
        "house_flat_number",
        "floor_number",
        "building_street",
        "area_locality",
        "address",
        "city",
        "state",
        "pincode",
        "delivery_instructions",
        "item_total",
        "tax_amount",
        "delivery_fee",
        "rider_tip",
        "tip_recipient",
        "tip_released",
        "tip_released_at",
        "total_amount",
        "payment_method",
        "created_at",
        "delivery_management_display",
    )

    inlines = [OrderItemInline, OrderStatusHistoryInline]
    ordering = ("-created_at",)
    list_per_page = 25
    date_hierarchy = "created_at"

    def get_urls(self):
        urls = super().get_urls()
        custom_urls = [
            path(
                "<int:order_id>/assign-delivery/",
                self.admin_site.admin_view(self.assign_delivery_view),
                name="orders_order_assign_delivery",
            ),
            path(
                "<int:order_id>/cancel-assignment/",
                self.admin_site.admin_view(self.cancel_assignment_view),
                name="orders_order_cancel_assignment",
            ),
        ]
        return custom_urls + urls

    def has_add_permission(self, request):
        return False

    @admin.display(description="Customer", ordering="full_name")
    def customer_display(self, obj):
        name = obj.full_name or (obj.user.username if obj.user else "Guest")
        return format_html("<strong>{}</strong>", name)

    @admin.display(description="Order Status", ordering="status")
    def order_status_badge(self, obj):
        colors = {
            "Pending": ("#fff3cd", "#856404"),
            "Confirmed": ("#d1ecf1", "#0c5460"),
            "Processing": ("#e2e3e5", "#383d41"),
            "Packed": ("#d4edda", "#155724"),
            "Assigned": ("#cce5ff", "#004085"),
            "Accepted": ("#d1e7dd", "#0f5132"),
            "Picked Up": ("#ffeeba", "#856404"),
            "Out for Delivery": ("#f8d7da", "#721c24"),
            "Delivered": ("#d4edda", "#155724"),
            "Delivery Failed": ("#f8d7da", "#842029"),
            "Cancelled": ("#e2e3e5", "#6c757d"),
        }
        bg, text = colors.get(obj.status, ("#eee", "#333"))
        return format_html(
            '<span style="background:{}; color:{}; padding:4px 9px; border-radius:12px; font-size:12px; font-weight:700;">{}</span>',
            bg, text, obj.status
        )

    @admin.display(description="Delivery Partner")
    def delivery_partner_display(self, obj):
        if hasattr(obj, "delivery_assignment") and obj.delivery_assignment:
            assignment = obj.delivery_assignment
            partner = assignment.partner
            reassign_url = reverse("admin:orders_order_assign_delivery", args=[obj.id])
            return format_html(
                "<strong>{}</strong><br><small>Status: <b>{}</b></small><br>"
                "<a href='{}' style='font-size:11px; color:#1a73e8; text-decoration:underline;'>🔄 Reassign</a>",
                partner.get_display_name(),
                assignment.status,
                reassign_url,
            )
        assign_url = reverse("admin:orders_order_assign_delivery", args=[obj.id])
        return format_html(
            '<a href="{}" class="button" style="padding:3px 9px; font-size:11px; background:#a52d55; color:#fff; border-radius:4px; text-decoration:none;">+ Assign Partner</a>',
            assign_url
        )

    @admin.display(description="Delivery Management")
    def delivery_management_display(self, obj):
        from django.utils.html import escape
        from delivery.dispatch_service import get_order_dispatch_summary

        assign_url = reverse("admin:orders_order_assign_delivery", args=[obj.id])
        cancel_url = reverse("admin:orders_order_cancel_assignment", args=[obj.id])
        dispatch_info = get_order_dispatch_summary(obj)

        offered_html = ""
        if dispatch_info["offered_drivers"]:
            items_li = ""
            for d in dispatch_info["offered_drivers"]:
                dist_text = f" (~{escape(d['distance_km'])} km)" if d.get("distance_km") else ""
                items_li += (
                    f"<li><strong>{escape(d['partner_name'])}</strong>"
                    f"{dist_text} — <span>{escape(d['status'])}</span></li>"
                )
            offered_html = (
                "<div style='margin:8px 0 10px;padding:8px 10px;background:#fff;border:1px solid #e2e8f0;border-radius:6px;'>"
                "<strong style='font-size:12px;'>Offered Nearby Drivers:</strong>"
                f"<ul style='margin:4px 0 0 18px;font-size:12px;'>{items_li}</ul>"
                "</div>"
            )

        dispatch_banner = (
            f"<p style='margin:0 0 8px;font-size:12.5px;'><strong>Dispatch Status:</strong> "
            f"{escape(dispatch_info['dispatch_status'])}</p>{offered_html}"
        )

        if hasattr(obj, "delivery_assignment") and obj.delivery_assignment:
            assign = obj.delivery_assignment
            p = assign.partner
            history_url = reverse("admin:delivery_deliverypartner_history", args=[p.id])
            html = f"""
            <div style="background:#f8f9fa; border:1px solid #dee2e6; border-radius:8px; padding:16px; max-width:650px;">
                {dispatch_banner}
                <h4 style="margin:0 0 10px 0; color:#333;">🚚 Assigned Partner: <strong>{escape(p.get_display_name())}</strong></h4>
                <p style="margin:4px 0;"><strong>Phone:</strong> {escape(p.phone)} &nbsp;|&nbsp; <strong>Vehicle:</strong> {escape(p.get_vehicle_type_display())} ({escape(p.vehicle_number or 'No plate')})</p>
                <p style="margin:4px 0;"><strong>Assignment Status:</strong> <span style="font-weight:bold; color:#004085;">{escape(assign.status)}</span></p>
                <p style="margin:4px 0;"><strong>Assigned At:</strong> {assign.assigned_at.strftime('%d %b %Y, %H:%M')}</p>
            """
            if assign.rejection_reason:
                html += f"<p style='color:#c5221f; margin:4px 0;'><strong>Rejection Reason:</strong> {escape(assign.rejection_reason)}</p>"
            if assign.failure_reason:
                html += f"<p style='color:#c5221f; margin:4px 0;'><strong>Failure Reason:</strong> {escape(assign.failure_reason)}</p>"

            html += f"""
                <div style="margin-top:14px; display:flex; gap:10px;">
                    <a href="{assign_url}" class="button" style="background:#1a73e8; color:white; padding:6px 14px; border-radius:4px; text-decoration:none;">🔄 Reassign to Another Partner</a>
                    <a href="{cancel_url}" class="button" style="background:#dc3545; color:white; padding:6px 14px; border-radius:4px; text-decoration:none;" onclick="return confirm('Cancel this delivery assignment?');">❌ Cancel Assignment</a>
                    <a href="{history_url}" class="button" style="background:#6c757d; color:white; padding:6px 14px; border-radius:4px; text-decoration:none;">Partner History</a>
                </div>
            </div>
            """
            return mark_safe(html)

        return mark_safe(
            f'<div style="padding:10px 0;">'
            f'{dispatch_banner}'
            '<p style="color:#666; margin:0 0 10px 0;">No delivery partner is currently assigned to this order.</p>'
            f'<a href="{assign_url}" class="button" style="background:#a52d55; color:white; font-size:13px; font-weight:bold; padding:8px 18px; border-radius:6px; text-decoration:none;">'
            '🚚 ASSIGN DELIVERY PARTNER'
            '</a>'
            '</div>'
        )

    def assign_delivery_view(self, request, order_id):
        order = get_object_or_404(Order, pk=order_id)
        if order.status != "Packed":
            messages.error(
                request,
                f"Order #{order.id} cannot be assigned in '{order.status}' status. Order must be 'Packed' first.",
            )
            return redirect("admin:orders_order_change", order.id)

        partners = DeliveryPartner.objects.filter(is_active=True).select_related("user")

        partner_list = []
        for p in partners:
            serves_pin = p.serves_pincode(order.pincode)
            partner_list.append({
                "partner": p,
                "serves_pin": serves_pin,
                "active_count": p.active_assignments_count(),
                "completed_count": p.completed_assignments_count(),
            })

        # Sort: first partners who serve the PIN code, then by active workload
        partner_list.sort(key=lambda item: (not item["serves_pin"], item["active_count"]))

        current_assignment = getattr(order, "delivery_assignment", None)

        if request.method == "POST":
            partner_id = request.POST.get("partner_id")
            notes = request.POST.get("notes", "").strip()

            if not partner_id:
                messages.error(request, "Please select a delivery partner.")
                return redirect("admin:orders_order_assign_delivery", order_id=order.id)

            selected_partner = get_object_or_404(DeliveryPartner, pk=partner_id, is_active=True)

            with transaction.atomic():
                old_status = order.status
                assignment, created = DeliveryAssignment.objects.get_or_create(
                    order=order,
                    defaults={
                        "partner": selected_partner,
                        "status": "Assigned",
                        "assigned_by": request.user,
                        "notes": notes,
                    }
                )

                if not created:
                    assignment.partner = selected_partner
                    assignment.status = "Assigned"
                    assignment.rejection_reason = ""
                    assignment.failure_reason = ""
                    assignment.assigned_by = request.user
                    assignment.notes = notes
                    assignment.save()

                # Update order status to Assigned and bind active tip recipient
                order.status = "Assigned"
                order.save(update_fields=["status"])
                from orders.services import attribute_order_tip_to_partner

                attribute_order_tip_to_partner(order, selected_partner)

                # Log status history
                OrderStatusHistory.objects.create(
                    order=order,
                    previous_status=old_status,
                    new_status="Assigned",
                    changed_by=request.user,
                    remarks=f"Assigned to {selected_partner.get_display_name()} ({selected_partner.phone}). {notes}".strip(),
                )

                from orders.notifications import notify_driver_assigned

                transaction.on_commit(
                    lambda a_id=assignment.pk, upd=(not created): notify_driver_assigned(
                        DeliveryAssignment.objects.select_related("order", "partner").prefetch_related("order__items").get(pk=a_id),
                        updated=upd,
                    )
                )

            messages.success(
                request,
                f"Order #{order.id} was successfully assigned to delivery partner {selected_partner.get_display_name()}."
            )
            return redirect("admin:orders_order_change", order.id)

        context = {
            **self.admin_site.each_context(request),
            "title": f"Assign Delivery Partner - Order #{order.id}",
            "order": order,
            "partner_list": partner_list,
            "current_assignment": current_assignment,
        }
        return render(request, "admin/orders/order/assign_delivery.html", context)

    def cancel_assignment_view(self, request, order_id):
        order = get_object_or_404(Order, pk=order_id)
        if hasattr(order, "delivery_assignment") and order.delivery_assignment:
            with transaction.atomic():
                assignment = order.delivery_assignment
                old_status = order.status
                assignment.status = "Cancelled"
                assignment.save(update_fields=["status", "updated_at"])

                order.status = "Confirmed"
                order.save(update_fields=["status"])

                OrderStatusHistory.objects.create(
                    order=order,
                    previous_status=old_status,
                    new_status="Confirmed",
                    changed_by=request.user,
                    remarks=f"Assignment to {assignment.partner.get_display_name()} was cancelled by admin.",
                )

                from orders.notifications import notify_driver_assignment_cancelled

                transaction.on_commit(
                    lambda a_id=assignment.pk: notify_driver_assignment_cancelled(
                        DeliveryAssignment.objects.select_related("order", "partner").get(pk=a_id)
                    )
                )

            messages.success(request, f"Delivery assignment for Order #{order.id} was cancelled. Order is now unassigned.")
        else:
            messages.warning(request, f"Order #{order.id} has no active assignment to cancel.")

        return redirect("admin:orders_order_change", order.id)

    def save_model(self, request, obj, form, change):
        old_status = None
        with transaction.atomic():
            if change and obj.pk:
                old_status = (
                    Order.objects.select_for_update()
                    .filter(pk=obj.pk)
                    .values_list("status", flat=True)
                    .first()
                )

            super().save_model(request, obj, form, change)

            if old_status is not None and old_status != obj.status:
                sync_coupon_redemption_for_order_status(obj, obj.status, previous_status=old_status)
                if obj.status == "Delivered":
                    from orders.photo_service import delete_order_building_photo
                    from orders.services import release_order_tip_on_delivery

                    assigned_partner = getattr(getattr(obj, "delivery_assignment", None), "partner", None)
                    release_order_tip_on_delivery(obj, assigned_partner, actor_user=request.user)
                    delete_order_building_photo(obj, reason="delivered")

                if old_status != "Cancelled" and obj.status == "Cancelled":
                    for item in obj.items.all():
                        if item.variant_id:
                            ProductVariant.objects.filter(id=item.variant_id).update(
                                stock=F("stock") + item.quantity
                            )
                        else:
                            Product.objects.filter(id=item.product_id).update(
                                stock=F("stock") + item.quantity
                            )

                    assignment = (
                        DeliveryAssignment.objects.select_for_update()
                        .filter(order=obj)
                        .first()
                    )
                    if assignment and assignment.status not in ("Cancelled", "Delivered"):
                        assignment.status = "Cancelled"
                        assignment.save(update_fields=["status", "updated_at"])
                        from delivery.tracking_service import stop_location_sharing_if_idle

                        stop_location_sharing_if_idle(
                            assignment.partner, clear_terminal_assignment=assignment
                        )

                    OrderStatusHistory.objects.create(
                        order=obj,
                        previous_status=old_status,
                        new_status="Cancelled",
                        changed_by=request.user,
                        remarks="Order cancelled via Admin Panel. Stock restored.",
                    )
                    messages.info(request, f"Order #{obj.id} cancelled and stock restored.")
                else:
                    OrderStatusHistory.objects.create(
                        order=obj,
                        previous_status=old_status,
                        new_status=obj.status,
                        changed_by=request.user,
                        remarks="Status updated directly via Admin Panel",
                    )

        if old_status is not None and old_status != obj.status:
            if obj.user_id is not None:
                transaction.on_commit(
                    lambda user_id=obj.user_id,
                           order_id=obj.pk,
                           new_status=obj.status:
                        send_order_status_notification(
                            user_id,
                            order_id,
                            new_status,
                        )
                )

            from orders.notifications import notify_order_status_change

            transaction.on_commit(
                lambda order_id=obj.pk, new_status=obj.status: notify_order_status_change(
                    Order.objects.get(pk=order_id),
                    new_status,
                )
            )
