import hashlib
import hmac
import logging
import os
import uuid
from datetime import timedelta
from decimal import Decimal
from urllib.parse import quote, urlencode

import requests
from django.conf import settings
from django.db import transaction
from django.http import HttpResponse, JsonResponse
from django.urls import reverse
from django.utils import timezone
from django.utils.html import escape
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET
from rest_framework.authentication import SessionAuthentication, TokenAuthentication
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny

from accounts.models import CustomerAddress
from delivery.models import OrderStatusHistory
from orders.models import Cart, CartItem, Order, OrderItem, RazorpayPaymentIntent
from orders.services import (
    CouponValidationError,
    record_coupon_abuse_attempt,
    record_coupon_redemption,
    validate_and_calculate_coupon,
)
from orders.views import (
    read_json_object,
    validate_delivery_details,
    validate_mobile_order_items,
)
from products.models import Product, ProductVariant

logger = logging.getLogger(__name__)

RAZORPAY_ORDERS_API_URL = "https://api.razorpay.com/v1/orders"


def _get_razorpay_credentials():
    key_id = (
        getattr(settings, "RAZORPAY_KEY_ID", "") or os.environ.get("RAZORPAY_KEY_ID", "") or ""
    ).strip()
    key_secret = (
        getattr(settings, "RAZORPAY_KEY_SECRET", "") or os.environ.get("RAZORPAY_KEY_SECRET", "") or ""
    ).strip()
    return key_id, key_secret


def _reject_if_play_reviewer(request):
    from accounts.services.otp_service import is_play_reviewer_user

    if request.user.is_authenticated and is_play_reviewer_user(request.user):
        return JsonResponse(
            {
                "success": False,
                "code": "review_account_payment_restricted",
                "error": (
                    "Online real-money payments are disabled for the review account. "
                    "Please use Cash on Delivery (COD)."
                ),
            },
            status=403,
        )
    return None


def _is_safe_callback_url(callback_url: str) -> bool:
    if not callback_url:
        return False
    lower = callback_url.lower()
    return (
        lower.startswith("tipsycartapp://")
        or lower.startswith("exp://")
        or lower.startswith("http://localhost")
        or lower.startswith("http://127.0.0.1")
        or lower.startswith("https://tipsycart.in")
        or lower.startswith("/")
    )


def _append_query(url: str, params: dict) -> str:
    sep = "&" if "?" in url else "?"
    return f"{url}{sep}{urlencode(params)}"


@csrf_exempt
@api_view(["POST"])
@authentication_classes([TokenAuthentication, SessionAuthentication])
@permission_classes([AllowAny])
def create_razorpay_order_api(request):
    """
    Create a verified Razorpay order on the backend for UPI / online checkout.
    Requires RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET on the server; returns HTTP 503 if unconfigured.
    """
    key_id, key_secret = _get_razorpay_credentials()
    reviewer_blocked = _reject_if_play_reviewer(request)
    if reviewer_blocked is not None:
        return reviewer_blocked

    if not key_id or not key_secret:
        return JsonResponse(
            {
                "success": False,
                "code": "razorpay_not_configured",
                "error": (
                    "Online UPI / Razorpay payments are not configured on the server yet. "
                    "Please use Cash on Delivery (COD)."
                ),
            },
            status=503,
        )

    data = read_json_object(request)
    if data is None:
        return JsonResponse({"success": False, "error": "Invalid JSON body."}, status=400)

    delivery, delivery_err = validate_delivery_details(data, require_coordinates=True)
    if delivery_err:
        return JsonResponse({"success": False, "error": delivery_err}, status=400)

    user = request.user if request.user.is_authenticated else None
    raw_items = data.get("items")
    clear_user_cart = False

    if (not raw_items or not isinstance(raw_items, list)) and user is not None:
        cart = Cart.objects.filter(user=user).first()
        if cart:
            cart_rows = list(CartItem.objects.filter(cart=cart).select_related("product", "variant"))
            if cart_rows:
                raw_items = [
                    {
                        "product_id": row.product_id,
                        "variant_id": row.variant_id,
                        "quantity": row.quantity,
                    }
                    for row in cart_rows
                ]
                clear_user_cart = True
    elif user is not None and bool(data.get("clear_cart", True)):
        clear_user_cart = True

    requested_items, items_err = validate_mobile_order_items(raw_items)
    if items_err:
        return JsonResponse({"success": False, "error": items_err}, status=400)

    raw_coupon_input = data.get("coupon_code") or data.get("coupon") or data.get("coupon_codes") or ""
    callback_url = str(data.get("callback_url") or "tipsycartapp://payment-result").strip()
    if not _is_safe_callback_url(callback_url):
        callback_url = "tipsycartapp://payment-result"

    try:
        product_ids = sorted({row["product_id"] for row in requested_items})
        variant_ids = sorted({row["variant_id"] for row in requested_items if row["variant_id"]})

        products = {
            p.id: p
            for p in Product.objects.filter(
                id__in=product_ids,
                is_active=True,
                is_available=True,
                approval_status="approved",
            )
        }
        variants = {
            v.id: v
            for v in ProductVariant.objects.filter(id__in=variant_ids)
        }

        if len(products) != len(product_ids):
            return JsonResponse(
                {
                    "success": False,
                    "error": "One or more products are unavailable. Refresh your cart and try again.",
                },
                status=400,
            )

        priced_items = []
        for item_req in requested_items:
            product = products[item_req["product_id"]]
            v_id = item_req["variant_id"]
            quantity = item_req["quantity"]

            variant = None
            if v_id:
                variant = variants.get(v_id)
                if variant is None or variant.product_id != product.id or not variant.is_active:
                    return JsonResponse(
                        {"success": False, "error": f"A selected variant for {product.name} is unavailable."},
                        status=400,
                    )
                avail_stock = variant.stock
                price = variant.price
            else:
                avail_stock = product.stock
                price = product.price

            if avail_stock < quantity:
                label = f"{product.name} ({variant.get_title()})" if variant else product.name
                return JsonResponse(
                    {"success": False, "error": f"Insufficient stock for {label}. Please update your cart."},
                    status=400,
                )
            priced_items.append((product, variant, price, quantity))

        pricing = validate_and_calculate_coupon(
            priced_items,
            raw_coupon_input,
            user=user,
            lock_for_update=False,
        )
        applied_coupon = pricing["coupon"]
        discount_amount = pricing["discount_amount"]
        final_total = pricing["final_total"]
        amount_paise = int((final_total * Decimal("100")).quantize(Decimal("1")))
        if amount_paise < 100:
            return JsonResponse(
                {"success": False, "error": "Minimum online payable amount is Rs 1.00."},
                status=400,
            )

        receipt = f"tc_{uuid.uuid4().hex[:14]}"
        rp_payload = {
            "amount": amount_paise,
            "currency": "INR",
            "receipt": receipt,
            "payment_capture": 1,
            "notes": {
                "customer_name": delivery["full_name"][:60],
                "phone": delivery["phone"][:20],
                "coupon_code": applied_coupon.code if applied_coupon else "",
            },
        }
        rp_response = requests.post(
            RAZORPAY_ORDERS_API_URL,
            auth=(key_id, key_secret),
            json=rp_payload,
            timeout=15,
        )
        if not rp_response.ok:
            logger.warning(
                "Razorpay order creation rejected status=%s body=%s",
                rp_response.status_code,
                rp_response.text[:300],
            )
            return JsonResponse(
                {
                    "success": False,
                    "error": "Could not initialize payment with Razorpay. Please try again.",
                },
                status=502,
            )

        rp_data = rp_response.json()
        rp_order_id = str(rp_data.get("id") or "").strip()
        if not rp_order_id:
            return JsonResponse(
                {"success": False, "error": "Invalid response returned by payment gateway."},
                status=502,
            )

        serialized_delivery = {
            **delivery,
            "delivery_latitude": str(delivery["delivery_latitude"]),
            "delivery_longitude": str(delivery["delivery_longitude"]),
            "delivery_address_ref_id": delivery["delivery_address_ref"].id if delivery.get("delivery_address_ref") else None,
        }
        serialized_delivery.pop("delivery_address_ref", None)

        RazorpayPaymentIntent.objects.create(
            user=user,
            razorpay_order_id=rp_order_id,
            amount_paise=amount_paise,
            currency="INR",
            subtotal=pricing["raw_subtotal"],
            discount_amount=discount_amount,
            coupon_code=applied_coupon.code if applied_coupon else "",
            delivery_payload=serialized_delivery,
            items_payload=requested_items,
            clear_user_cart=clear_user_cart,
            status="created",
            expires_at=timezone.now() + timedelta(minutes=30),
        )

        checkout_path = reverse("orders:razorpay_checkout_page")
        checkout_url = request.build_absolute_uri(
            f"{checkout_path}?order_id={quote(rp_order_id, safe='')}&callback={quote(callback_url, safe='')}"
        )

        return JsonResponse(
            {
                "success": True,
                "razorpay_order_id": rp_order_id,
                "key_id": key_id,
                "amount_paise": amount_paise,
                "amount_display": str(final_total),
                "subtotal": str(pricing["raw_subtotal"]),
                "discount_amount": str(discount_amount),
                "coupon_code": applied_coupon.code if applied_coupon else "",
                "currency": "INR",
                "checkout_url": checkout_url,
                "prefill": {
                    "name": delivery["full_name"],
                    "contact": delivery["phone"],
                    "email": user.email if user and getattr(user, "email", None) else "",
                },
            },
            status=201,
        )

    except CouponValidationError as ce:
        record_coupon_abuse_attempt(
            request,
            str(raw_coupon_input) if not isinstance(raw_coupon_input, (list, dict)) else "MULTI",
            ce.abuse_reason,
            user=user,
        )
        return JsonResponse({"success": False, "error": ce.message}, status=ce.status)
    except requests.RequestException:
        logger.exception("Network error contacting Razorpay Orders API.")
        return JsonResponse(
            {"success": False, "error": "Unable to reach Razorpay right now. Please try again."},
            status=502,
        )
    except Exception:
        logger.exception("Failed creating Razorpay payment intent.")
        return JsonResponse(
            {"success": False, "error": "Could not initiate online payment. Please try again."},
            status=500,
        )


@require_GET
def razorpay_checkout_page(request):
    """
    Hosted Razorpay Standard Checkout launcher page for Android Chrome Custom Tabs / WebBrowser.
    Supports UPI apps (GPay/PhonePe/Paytm/BHIM), UPI ID, Cards, Netbanking and redirects back via callback.
    """
    key_id, _ = _get_razorpay_credentials()
    rp_order_id = str(request.GET.get("order_id") or "").strip()
    callback_url = str(request.GET.get("callback") or "tipsycartapp://payment-result").strip()
    if not _is_safe_callback_url(callback_url):
        callback_url = "tipsycartapp://payment-result"

    if not key_id:
        return HttpResponse("Razorpay payment gateway is not configured.", status=503)

    intent = RazorpayPaymentIntent.objects.filter(razorpay_order_id=rp_order_id).first()
    if not intent or intent.status != "created":
        return HttpResponse("Invalid or expired payment session.", status=404)

    delivery = intent.delivery_payload or {}
    prefill_name = escape(str(delivery.get("full_name") or ""))
    prefill_contact = escape(str(delivery.get("phone") or ""))
    prefill_email = escape(str(intent.user.email if intent.user and intent.user.email else ""))
    safe_callback_json = callback_url.replace("\\", "\\\\").replace("'", "\\'")
    safe_order_id = escape(intent.razorpay_order_id)
    amount_inr = f"{Decimal(intent.amount_paise) / Decimal('100'):.2f}"

    html = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>TipsyCart Secure Payment</title>
  <style>
    body {{
      margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: #fdf2f8; color: #1e293b; min-height: 100vh;
      display: flex; align-items: center; justify-content: center; padding: 20px;
    }}
    .card {{
      background: #ffffff; border: 1px solid #f1dce6; border-radius: 18px;
      padding: 26px 22px; max-width: 400px; width: 100%; text-align: center;
      box-shadow: 0 12px 30px rgba(165, 22, 85, 0.12);
    }}
    h1 {{ margin: 0 0 8px; font-size: 20px; color: #9d174d; }}
    p {{ margin: 6px 0; font-size: 14px; color: #475569; }}
    .amt {{ font-size: 28px; font-weight: 800; color: #0f172a; margin: 14px 0; }}
    .btn {{
      display: inline-block; background: #a51655; color: #fff; border: none;
      border-radius: 12px; padding: 13px 22px; font-size: 15px; font-weight: 700;
      cursor: pointer; width: 100%; margin-top: 10px;
    }}
    .cancel-btn {{
      background: #f1f5f9; color: #334155; margin-top: 8px;
    }}
  </style>
</head>
<body>
  <div class="card">
    <h1>TipsyCart Checkout</h1>
    <p>Opening Razorpay Secure UPI &amp; Payment Gateway</p>
    <div class="amt">&#8377;{amount_inr}</div>
    <p id="status-note">Complete payment in the Razorpay popup below.</p>
    <button type="button" class="btn" id="pay-btn">Pay Now</button>
    <button type="button" class="btn cancel-btn" id="cancel-btn">Cancel &amp; Return to App</button>
  </div>
  <script src="https://checkout.razorpay.com/v1/checkout.js"></script>
  <script>
    (function () {{
      var callbackUrl = '{safe_callback_json}';
      function buildCallback(params) {{
        var sep = callbackUrl.indexOf('?') === -1 ? '?' : '&';
        var pairs = [];
        Object.keys(params).forEach(function (k) {{
          if (params[k] !== undefined && params[k] !== null) {{
            pairs.push(encodeURIComponent(k) + '=' + encodeURIComponent(String(params[k])));
          }}
        }});
        return callbackUrl + sep + pairs.join('&');
      }}

      function openCheckout() {{
        if (typeof Razorpay === 'undefined') {{
          document.getElementById('status-note').textContent = 'Could not load Razorpay script. Check your internet connection.';
          return;
        }}
        var options = {{
          key: '{escape(key_id)}',
          amount: {intent.amount_paise},
          currency: 'INR',
          name: 'TipsyCart',
          description: 'TipsyCart Order Payment',
          order_id: '{safe_order_id}',
          prefill: {{
            name: '{prefill_name}',
            contact: '{prefill_contact}',
            email: '{prefill_email}'
          }},
          theme: {{ color: '#a51655' }},
          handler: function (resp) {{
            window.location.href = buildCallback({{
              status: 'success',
              razorpay_payment_id: resp.razorpay_payment_id,
              razorpay_order_id: resp.razorpay_order_id,
              razorpay_signature: resp.razorpay_signature
            }});
          }},
          modal: {{
            ondismiss: function () {{
              window.location.href = buildCallback({{
                status: 'cancelled',
                razorpay_order_id: '{safe_order_id}'
              }});
            }}
          }}
        }};
        var rzp = new Razorpay(options);
        rzp.on('payment.failed', function (resp) {{
          var errMsg = (resp && resp.error && resp.error.description) ? resp.error.description : 'Payment failed.';
          window.location.href = buildCallback({{
            status: 'failed',
            razorpay_order_id: '{safe_order_id}',
            error: errMsg
          }});
        }});
        rzp.open();
      }}

      document.getElementById('pay-btn').addEventListener('click', openCheckout);
      document.getElementById('cancel-btn').addEventListener('click', function () {{
        window.location.href = buildCallback({{
          status: 'cancelled',
          razorpay_order_id: '{safe_order_id}'
        }});
      }});
      window.addEventListener('load', openCheckout);
    }})();
  </script>
</body>
</html>"""
    return HttpResponse(html)


@csrf_exempt
@api_view(["POST"])
@authentication_classes([TokenAuthentication, SessionAuthentication])
@permission_classes([AllowAny])
def verify_razorpay_payment_api(request):
    """
    Verify Razorpay HMAC-SHA256 signature and atomically finalize the paid Order.
    Never creates or confirms an Order without cryptographic signature verification.
    """
    key_id, key_secret = _get_razorpay_credentials()
    reviewer_blocked = _reject_if_play_reviewer(request)
    if reviewer_blocked is not None:
        return reviewer_blocked

    if not key_id or not key_secret:
        return JsonResponse(
            {
                "success": False,
                "code": "razorpay_not_configured",
                "error": "Online UPI / Razorpay gateway is not configured on the server.",
            },
            status=503,
        )

    data = read_json_object(request)
    if data is None:
        return JsonResponse({"success": False, "error": "Invalid JSON body."}, status=400)

    rp_order_id = str(data.get("razorpay_order_id") or "").strip()
    rp_payment_id = str(data.get("razorpay_payment_id") or "").strip()
    rp_signature = str(data.get("razorpay_signature") or "").strip()

    if not rp_order_id or not rp_payment_id or not rp_signature:
        return JsonResponse(
            {
                "success": False,
                "error": "razorpay_order_id, razorpay_payment_id, and razorpay_signature are required.",
            },
            status=400,
        )

    expected_signature = hmac.new(
        key_secret.encode("utf-8"),
        f"{rp_order_id}|{rp_payment_id}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()

    if not hmac.compare_digest(expected_signature, rp_signature):
        RazorpayPaymentIntent.objects.filter(razorpay_order_id=rp_order_id, status="created").update(
            status="failed",
            error_message="Invalid Razorpay payment signature.",
        )
        return JsonResponse(
            {"success": False, "error": "Payment signature verification failed."},
            status=400,
        )

    request_user = request.user if request.user.is_authenticated else None

    try:
        with transaction.atomic():
            intent = (
                RazorpayPaymentIntent.objects.select_for_update()
                .filter(razorpay_order_id=rp_order_id)
                .first()
            )
            if not intent:
                return JsonResponse({"success": False, "error": "Payment order not found."}, status=404)

            if intent.user_id is not None and (request_user is None or request_user.id != intent.user_id):
                return JsonResponse(
                    {"success": False, "error": "You are not authorized to verify this payment."},
                    status=403,
                )

            if intent.status == "paid" and intent.order_id:
                existing_order = Order.objects.select_related("coupon").get(pk=intent.order_id)
                return JsonResponse(
                    {
                        "success": True,
                        "message": "Your payment is already verified and order confirmed.",
                        "order_id": existing_order.id,
                        "subtotal": str(intent.subtotal),
                        "discount_amount": str(existing_order.discount_amount),
                        "coupon_code": existing_order.coupon.code if existing_order.coupon else "",
                        "total_amount": str(existing_order.total_amount),
                        "status": existing_order.status,
                        "payment_method": existing_order.payment_method,
                        "payment_status": existing_order.payment_status,
                        "razorpay_order_id": existing_order.razorpay_order_id,
                        "razorpay_payment_id": existing_order.razorpay_payment_id,
                    },
                    status=200,
                )

            requested_items = intent.items_payload or []
            if not requested_items:
                return JsonResponse({"success": False, "error": "Payment intent has no items."}, status=400)

            product_ids = sorted({row["product_id"] for row in requested_items})
            variant_ids = sorted({row["variant_id"] for row in requested_items if row.get("variant_id")})

            locked_products = {
                p.id: p
                for p in Product.objects.select_for_update()
                .filter(
                    id__in=product_ids,
                    is_active=True,
                    is_available=True,
                    approval_status="approved",
                )
                .order_by("id")
            }
            locked_variants = (
                {
                    v.id: v
                    for v in ProductVariant.objects.select_for_update()
                    .filter(id__in=variant_ids)
                    .order_by("id")
                }
                if variant_ids
                else {}
            )

            if len(locked_products) != len(product_ids):
                intent.status = "failed"
                intent.error_message = "One or more ordered products are no longer available."
                intent.save(update_fields=["status", "error_message", "updated_at"])
                return JsonResponse(
                    {
                        "success": False,
                        "error": (
                            "Payment verified, but an item is no longer available. "
                            "Contact support with your Razorpay Payment ID for refund."
                        ),
                        "razorpay_payment_id": rp_payment_id,
                    },
                    status=409,
                )

            checked_items = []
            priced_items = []
            for item_req in requested_items:
                product = locked_products[item_req["product_id"]]
                v_id = item_req.get("variant_id")
                quantity = int(item_req["quantity"])

                variant = None
                if v_id:
                    variant = locked_variants.get(v_id)
                    if variant is None or variant.product_id != product.id or not variant.is_active:
                        intent.status = "failed"
                        intent.error_message = f"Variant unavailable for {product.name}."
                        intent.save(update_fields=["status", "error_message", "updated_at"])
                        return JsonResponse(
                            {"success": False, "error": intent.error_message},
                            status=409,
                        )
                    avail_stock = variant.stock
                    price = variant.price
                else:
                    avail_stock = product.stock
                    price = product.price

                if avail_stock < quantity:
                    label = f"{product.name} ({variant.get_title()})" if variant else product.name
                    intent.status = "failed"
                    intent.error_message = f"Insufficient stock for {label}."
                    intent.save(update_fields=["status", "error_message", "updated_at"])
                    return JsonResponse(
                        {
                            "success": False,
                            "error": f"Insufficient stock for {label}.",
                            "razorpay_payment_id": rp_payment_id,
                        },
                        status=409,
                    )

                checked_items.append((product, variant, price, quantity))
                priced_items.append((product, variant, price, quantity))

            order_user = intent.user
            pricing = validate_and_calculate_coupon(
                priced_items,
                intent.coupon_code,
                user=order_user,
                lock_for_update=True,
            )
            applied_coupon = pricing["coupon"]
            discount_amount = pricing["discount_amount"]
            final_total = pricing["final_total"]
            recomputed_paise = int((final_total * Decimal("100")).quantize(Decimal("1")))
            if recomputed_paise != intent.amount_paise:
                intent.status = "failed"
                intent.error_message = "Order total changed before payment verification."
                intent.save(update_fields=["status", "error_message", "updated_at"])
                return JsonResponse(
                    {
                        "success": False,
                        "error": (
                            "Cart pricing or coupon eligibility changed before confirmation. "
                            "Contact support with your Razorpay Payment ID."
                        ),
                        "razorpay_payment_id": rp_payment_id,
                    },
                    status=409,
                )

            raw_delivery = intent.delivery_payload or {}
            address_ref = None
            address_ref_id = raw_delivery.get("delivery_address_ref_id")
            if address_ref_id and order_user:
                address_ref = CustomerAddress.objects.filter(id=address_ref_id, user=order_user).first()

            order = Order.objects.create(
                user=order_user,
                full_name=raw_delivery.get("full_name", ""),
                phone=raw_delivery.get("phone", ""),
                address=raw_delivery.get("address", ""),
                city=raw_delivery.get("city", ""),
                state=raw_delivery.get("state", ""),
                pincode=raw_delivery.get("pincode", ""),
                delivery_latitude=Decimal(str(raw_delivery["delivery_latitude"])),
                delivery_longitude=Decimal(str(raw_delivery["delivery_longitude"])),
                delivery_address_ref=address_ref,
                total_amount=final_total,
                discount_amount=discount_amount,
                coupon=applied_coupon,
                payment_method="UPI",
                payment_status="Paid",
                razorpay_order_id=rp_order_id,
                razorpay_payment_id=rp_payment_id,
                razorpay_signature=rp_signature,
                status="Pending",
            )

            if applied_coupon:
                record_coupon_redemption(order, applied_coupon, order_user, discount_amount)

            for product, variant, price, quantity in checked_items:
                OrderItem.objects.create(
                    order=order,
                    product=product,
                    variant=variant,
                    variant_name=variant.get_title() if variant else "",
                    variant_sku=variant.sku if variant else (product.product_number or ""),
                    product_name=product.name,
                    price=price,
                    quantity=quantity,
                )
                if variant:
                    variant.stock -= quantity
                    variant.save(update_fields=["stock"])
                else:
                    product.stock -= quantity
                    product.save(update_fields=["stock"])

            if intent.clear_user_cart and order_user is not None:
                CartItem.objects.filter(cart__user=order_user).delete()

            OrderStatusHistory.objects.create(
                order=order,
                previous_status="",
                new_status=order.status,
                changed_by=order_user,
                remarks=f"Online payment verified via Razorpay ({rp_payment_id}).",
            )

            intent.status = "paid"
            intent.razorpay_payment_id = rp_payment_id
            intent.order = order
            intent.save(update_fields=["status", "razorpay_payment_id", "order", "updated_at"])

            from orders.notifications import notify_low_stock_for_order, notify_order_placed

            transaction.on_commit(
                lambda o_id=order.pk: (
                    notify_order_placed(Order.objects.prefetch_related("items").get(pk=o_id)),
                    notify_low_stock_for_order(Order.objects.prefetch_related("items").get(pk=o_id)),
                )
            )

        return JsonResponse(
            {
                "success": True,
                "message": "Payment verified and order placed successfully.",
                "order_id": order.id,
                "subtotal": str(pricing["raw_subtotal"]),
                "discount_amount": str(order.discount_amount),
                "coupon_code": applied_coupon.code if applied_coupon else "",
                "total_amount": str(order.total_amount),
                "status": order.status,
                "payment_method": order.payment_method,
                "payment_status": order.payment_status,
                "razorpay_order_id": order.razorpay_order_id,
                "razorpay_payment_id": order.razorpay_payment_id,
            },
            status=201,
        )

    except CouponValidationError as ce:
        return JsonResponse({"success": False, "error": ce.message}, status=ce.status)
    except Exception:
        logger.exception("Razorpay payment verification failed.")
        return JsonResponse(
            {"success": False, "error": "Could not verify payment. Please contact support."},
            status=500,
        )
