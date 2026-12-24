import json
import logging

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from rest_framework.authentication import SessionAuthentication, TokenAuthentication
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny

from accounts.services.email_service import send_contact_support_email
from Homepage.context_processors import get_canonical_base_url
from Homepage.models import FAQItem, NewsletterSubscriber, StoreSetting
from Homepage.seo_utils import BRAND_NAME, BRAND_OVERVIEW_TEXT, PRIMARY_CITY, PRIMARY_STATE, SUPPORT_EMAIL
from orders.models import Order

logger = logging.getLogger(__name__)

ALLOWED_CONTACT_TOPICS = {
    "product": "Product enquiry",
    "order": "Order enquiry",
    "delivery": "Delivery enquiry",
    "other": "Other",
}


def _client_ip(request) -> str:
    xff = str(request.META.get("HTTP_X_FORWARDED_FOR") or "").strip()
    if xff:
        return xff.split(",")[0].strip() or "unknown"
    return str(request.META.get("REMOTE_ADDR") or "unknown")


def _fallback_faqs(base_url: str):
    return [
        {
            "question": f"What is {BRAND_NAME}?",
            "answer": BRAND_OVERVIEW_TEXT,
        },
        {
            "question": f"Where does {BRAND_NAME} operate?",
            "answer": f"{BRAND_NAME} currently serves customers in {PRIMARY_CITY}, {PRIMARY_STATE}, India.",
        },
        {
            "question": f"How do I browse and order products on {BRAND_NAME}?",
            "answer": (
                f"You can browse active product categories on {base_url}/categories/ or {base_url}/shop/, "
                "or directly inside the TipsyCart Android app, add items to your cart, pin your Kanpur delivery address, and place your order."
            ),
        },
        {
            "question": "How do I track my TipsyCart order?",
            "answer": "You can track your order in real time from My Orders or via the Track Order screen using your numeric Order ID.",
        },
        {
            "question": "What payment methods are accepted on TipsyCart?",
            "answer": "TipsyCart supports Cash on Delivery (COD) and secure online UPI / Razorpay payments at checkout.",
        },
        {
            "question": "How do I contact TipsyCart support for returns or issues?",
            "answer": f"Email {SUPPORT_EMAIL} with your Order ID or submit a message through our Contact Support screen.",
        },
    ]


@api_view(["GET"])
@permission_classes([AllowAny])
def faqs_api(request):
    """
    Public FAQ and support metadata API for the mobile app.
    Uses active FAQItem entries from the database with verified fallback FAQs when none are active.
    """
    base_url = get_canonical_base_url()
    try:
        rows = list(FAQItem.objects.filter(is_active=True).order_by("display_order", "id"))
    except Exception as exc:
        logger.exception("Error fetching FAQs for mobile API: %s", exc)
        rows = []

    if rows:
        faqs = [
            {
                "id": row.id,
                "question": row.question,
                "answer": row.answer,
            }
            for row in rows
        ]
    else:
        faqs = [
            {"id": idx + 1, **item}
            for idx, item in enumerate(_fallback_faqs(base_url))
        ]

    setting = StoreSetting.objects.first()
    support_email = (
        (setting.contact_email if setting and setting.contact_email else "")
        or getattr(settings, "SUPPORT_EMAIL", SUPPORT_EMAIL)
        or SUPPORT_EMAIL
    )

    return JsonResponse(
        {
            "success": True,
            "faqs": faqs,
            "support": {
                "email": support_email,
                "phone": setting.contact_phone if setting else "",
                "address": setting.store_address if setting else f"{PRIMARY_CITY}, {PRIMARY_STATE}, India",
                "operating_hours": setting.operating_hours if setting else "",
            },
        }
    )


@csrf_exempt
@api_view(["POST"])
@authentication_classes([TokenAuthentication, SessionAuthentication])
@permission_classes([AllowAny])
def contact_api(request):
    """
    Mobile Contact Support submission endpoint sharing validation, rate limits,
    and email delivery with the website contact form.
    """
    try:
        if isinstance(request.data, dict):
            data = request.data
        else:
            data = json.loads(request.body.decode("utf-8") or "{}")
    except Exception:
        return JsonResponse({"success": False, "error": "Invalid JSON body."}, status=400)

    if str(data.get("website") or "").strip():
        return JsonResponse({"success": False, "error": "Spam check failed."}, status=400)

    name = str(data.get("name") or "").strip()
    email = str(data.get("email") or "").strip()
    topic = str(data.get("subject") or data.get("topic") or "").strip().lower()
    message_text = str(data.get("message") or "").strip()

    if len(name) < 2 or len(name) > 100:
        return JsonResponse(
            {"success": False, "error": "Please enter your name (2-100 characters)."},
            status=400,
        )

    try:
        validate_email(email)
    except ValidationError:
        return JsonResponse(
            {"success": False, "error": "Please enter a valid email address."},
            status=400,
        )

    if topic not in ALLOWED_CONTACT_TOPICS:
        return JsonResponse(
            {
                "success": False,
                "error": "Please select a valid topic (product, order, delivery, other).",
            },
            status=400,
        )

    if len(message_text) < 10 or len(message_text) > 2000:
        return JsonResponse(
            {"success": False, "error": "Please enter a message between 10 and 2000 characters."},
            status=400,
        )

    ip = _client_ip(request)
    rate_key = f"contact_rate:{ip}"
    attempts = int(cache.get(rate_key) or 0)
    if attempts >= 5:
        return JsonResponse(
            {
                "success": False,
                "error": "Too many support requests submitted recently. Please try again in 15 minutes.",
            },
            status=429,
        )
    cache.set(rate_key, attempts + 1, 900)

    sent, info = send_contact_support_email(
        name=name,
        customer_email=email,
        topic=topic,
        topic_label=ALLOWED_CONTACT_TOPICS[topic],
        message=message_text,
    )
    if not sent:
        return JsonResponse(
            {
                "success": False,
                "error": info or "Unable to send your message right now. Please email us directly.",
            },
            status=503,
        )

    return JsonResponse(
        {
            "success": True,
            "message": info or "Thank you for reaching out. Our support team will reply soon.",
        },
        status=200,
    )


@api_view(["GET"])
@authentication_classes([TokenAuthentication, SessionAuthentication])
@permission_classes([AllowAny])
def track_order_api(request):
    """
    Authenticated, owner-aware Track Order API.
    Strictly restricted to the order owner, assigned delivery partner, or authorized staff/admin.
    Returns uniform 404 for nonexistent or unauthorized order IDs to prevent enumeration.
    """
    from delivery.tracking_service import (
        build_order_tracking_payload,
        is_user_authorized_for_order_tracking,
    )

    if not request.user.is_authenticated:
        return JsonResponse(
            {"success": False, "error": "Please sign in to track your order."},
            status=401,
        )

    raw_id = str(request.GET.get("order_id") or "").strip().lstrip("#").strip()
    if not raw_id:
        return JsonResponse(
            {"success": False, "error": "Please enter your Order ID to track."},
            status=400,
        )
    if not raw_id.isdigit():
        return JsonResponse(
            {"success": False, "error": "Please enter a valid numeric Order ID (e.g. 1042)."},
            status=400,
        )

    order = (
        Order.objects.select_related(
            "user",
            "delivery_assignment",
            "delivery_assignment__partner",
            "delivery_assignment__partner__user",
        )
        .filter(id=int(raw_id))
        .first()
    )
    assignment = getattr(order, "delivery_assignment", None) if order else None
    authorized, _ = (
        is_user_authorized_for_order_tracking(request.user, order, assignment)
        if order
        else (False, "")
    )
    if not order or not authorized:
        return JsonResponse(
            {"success": False, "error": f"No order found matching Order ID #{raw_id}."},
            status=404,
        )

    live_tracking, _ = build_order_tracking_payload(order, viewer_user=request.user)

    raw_pincode = str(order.pincode or "").strip()
    city_label = order.city or PRIMARY_CITY

    from orders.photo_service import get_order_building_photo_url

    has_photo = bool(order.building_photo and not order.building_photo_deleted_at)
    photo_url = get_order_building_photo_url(order, request=request) if has_photo else ""
    item_total = (
        order.item_total
        if order.item_total is not None
        else max(order.total_amount + order.discount_amount - order.rider_tip, 0)
    )

    payload = {
        "success": True,
        "order_id": order.id,
        "status": order.status,
        "created_at": order.created_at.isoformat(),
        "item_total": str(item_total),
        "tax_amount": str(order.tax_amount),
        "delivery_fee": str(order.delivery_fee),
        "rider_tip": str(order.rider_tip),
        "tip_released": order.tip_released,
        "discount_amount": str(order.discount_amount),
        "coupon_code": order.coupon.code if order.coupon else "",
        "total_amount": str(order.total_amount),
        "payment_method": order.payment_method,
        "payment_status": order.payment_status,
        "address_label": order.address_label,
        "delivery_instructions": order.delivery_instructions,
        "has_building_photo": has_photo,
        "building_photo_url": photo_url,
        "step_info": order.step_info,
        "eta_display": order.eta_display,
        "can_view_live_tracking": True,
        "privacy_protected": False,
        "customer_label": (
            order.full_name or (order.user.username if order.user else "Customer")
        ),
        "delivery_area": (
            f"{order.address}, {city_label} (PIN: {raw_pincode or '208001'})"
        ),
        "live_tracking": live_tracking,
    }
    return JsonResponse(payload, status=200)


@csrf_exempt
@api_view(["POST"])
@authentication_classes([TokenAuthentication, SessionAuthentication])
@permission_classes([AllowAny])
def newsletter_subscribe_api(request):
    """
    Mobile & API newsletter subscription endpoint backed by NewsletterSubscriber in DB.
    """
    try:
        if isinstance(request.data, dict):
            data = request.data
        else:
            data = json.loads(request.body.decode("utf-8") or "{}")
    except Exception:
        return JsonResponse({"success": False, "error": "Invalid JSON format."}, status=400)

    email = str(data.get("email") or "").strip().lower()
    if not email:
        return JsonResponse({"success": False, "error": "Please enter your email address."}, status=400)

    try:
        validate_email(email)
    except ValidationError:
        return JsonResponse(
            {"success": False, "error": "Please enter a valid email address (e.g. name@example.com)."},
            status=400,
        )

    subscriber, created = NewsletterSubscriber.objects.get_or_create(
        email=email,
        defaults={"is_active": True},
    )
    if not created and not subscriber.is_active:
        subscriber.is_active = True
        subscriber.save(update_fields=["is_active"])
        created = True

    logger.info("Mobile newsletter subscriber recorded: %s (created=%s)", email, created)
    message = (
        "Thank you for subscribing! Check your inbox soon for TipsyCart exclusive updates."
        if created
        else "You are already subscribed to TipsyCart updates!"
    )
    return JsonResponse(
        {
            "success": True,
            "already_subscribed": not created,
            "email": subscriber.email,
            "message": message,
        },
        status=200,
    )
