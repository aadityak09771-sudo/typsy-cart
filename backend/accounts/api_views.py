
from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from rest_framework import status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.authentication import SessionAuthentication, TokenAuthentication
from rest_framework.authtoken.models import Token

from orders.models import Order
from .models import PushDevice
from .services.auth_security import (
    check_login_security_state,
    clear_login_security_state,
    record_login_failure,
)
from .services.otp_service import (
    create_password_reset_token,
    normalize_email,
    request_otp,
    resolve_or_create_customer_from_otp,
    validate_customer_otp_username,
    verify_and_apply_password_reset,
    verify_otp_submission,
)

User = get_user_model()


class RegisterAPIView(APIView):
    authentication_classes = []
    permission_classes = []

    def post(self, request):
        username = str(request.data.get("username") or "").strip()
        email = str(request.data.get("email") or "").strip().lower()
        password = request.data.get("password") or ""

        if not username or not email or not password:
            return Response(
                {
                    "success": False,
                    "message": "Username, email and password are required."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            validate_password(password)
        except ValidationError as exc:
            return Response(
                {
                    "success": False,
                    "message": " ".join(exc.messages),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if User.objects.filter(username__iexact=username).exists():
            return Response(
                {"success": False, "message": "Username already exists."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if User.objects.filter(email__iexact=email).exists():
            return Response(
                {"success": False, "message": "Email already registered."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            user = User.objects.create_user(
                username=username,
                email=email,
                password=password,
            )

            token, _ = Token.objects.get_or_create(user=user)

            return Response(
                {
                    "success": True,
                    "message": "Account created successfully.",
                    "token": token.key,
                    "user": {
                        "id": user.id,
                        "username": user.username,
                        "email": user.email,
                    },
                },
                status=status.HTTP_201_CREATED,
            )

        except IntegrityError:
            return Response(
                {
                    "success": False,
                    "message": "Could not create account. Please try again."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )


class LoginAPIView(APIView):
    authentication_classes = []
    permission_classes = []

    def post(self, request):
        username = str(request.data.get("username") or "").strip()
        password = request.data.get("password") or ""

        if not username or not password:
            return Response(
                {
                    "success": False,
                    "message": "Username and password are required."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        sec = check_login_security_state("customer_api", request, username)
        if sec["locked"]:
            return Response(
                {
                    "success": False,
                    "message": "Too many failed login attempts. Please wait 15 minutes before trying again.",
                },
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        user = authenticate(
            request=request,
            username=username,
            password=password,
        )

        if user is None:
            record_login_failure("customer_api", request, username)
            return Response(
                {
                    "success": False,
                    "message": "Invalid username or password."
                },
                status=status.HTTP_401_UNAUTHORIZED,
            )

        clear_login_security_state("customer_api", request, username)

        token, _ = Token.objects.get_or_create(user=user)

        return Response(
            {
                "success": True,
                "message": "Login successful.",
                "token": token.key,
                "user": {
                    "id": user.id,
                    "username": user.username,
                    "email": user.email,
                },
            },
            status=status.HTTP_200_OK,
        )


class LogoutAPIView(APIView):
    authentication_classes = [TokenAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request):
        request.auth.delete()

        return Response(
            {
                "success": True,
                "message": "Logout successful."
            },
            status=status.HTTP_200_OK,
        )


class ProfileAPIView(APIView):
    authentication_classes = [TokenAuthentication, SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def _serialize_user(self, user):
        return {
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "first_name": user.first_name or "",
            "last_name": user.last_name or "",
            "date_joined": user.date_joined.isoformat() if user.date_joined else "",
        }

    def get(self, request):
        return Response(
            {
                "success": True,
                "user": self._serialize_user(request.user),
            },
            status=status.HTTP_200_OK,
        )

    def patch(self, request):
        user = request.user
        data = request.data if isinstance(request.data, dict) else {}

        first_name = (
            str(data.get("first_name")).strip()[:150]
            if "first_name" in data and data.get("first_name") is not None
            else user.first_name
        )
        last_name = (
            str(data.get("last_name")).strip()[:150]
            if "last_name" in data and data.get("last_name") is not None
            else user.last_name
        )

        new_username = user.username
        if "username" in data and data.get("username") is not None:
            candidate = str(data.get("username")).strip()
            if not candidate or len(candidate) > 150:
                return Response(
                    {"success": False, "error": "Username must be between 1 and 150 characters."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if User.objects.filter(username__iexact=candidate).exclude(pk=user.pk).exists():
                return Response(
                    {"success": False, "error": "Username already exists."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            new_username = candidate

        user.first_name = first_name
        user.last_name = last_name
        user.username = new_username
        user.save(update_fields=["first_name", "last_name", "username"])

        return Response(
            {
                "success": True,
                "message": "Profile updated successfully.",
                "user": self._serialize_user(user),
            },
            status=status.HTTP_200_OK,
        )


class MyOrdersAPIView(APIView):
    authentication_classes = [TokenAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        orders = (
            Order.objects
            .filter(user=request.user)
            .select_related("coupon", "delivery_assignment")
            .prefetch_related("items")
            .order_by("-created_at")
        )

        order_data = []

        for order in orders:
            items_data = []

            for item in order.items.all():
                items_data.append({
                    "product_name": item.product_name,
                    "variant_name": item.variant_name,
                    "price": str(item.price),
                    "quantity": item.quantity,
                    "subtotal": str(item.price * item.quantity),
                })

            assignment = getattr(order, "delivery_assignment", None)
            can_cancel = bool(
                order.status in ("Pending", "Confirmed")
                and (not assignment or assignment.status not in ("Out for Delivery", "Delivered"))
            )
            from orders.photo_service import get_order_building_photo_url

            has_photo = bool(order.building_photo and not order.building_photo_deleted_at)
            photo_url = get_order_building_photo_url(order, request=request) if has_photo else ""
            item_total = (
                order.item_total
                if order.item_total is not None
                else max(order.total_amount + order.discount_amount - order.rider_tip, 0)
            )
            partner = getattr(assignment, "partner", None) if assignment else None
            is_terminal = order.status in ("Delivered", "Cancelled", "Delivery Failed", "Failed")

            order_data.append({
                "id": order.id,
                "item_total": str(item_total),
                "tax_amount": str(order.tax_amount),
                "delivery_fee": str(order.delivery_fee),
                "rider_tip": str(order.rider_tip),
                "tip_released": order.tip_released,
                "total_amount": str(order.total_amount),
                "discount_amount": str(order.discount_amount),
                "coupon_code": order.coupon.code if order.coupon else "",
                "status": order.status,
                "payment_method": order.payment_method,
                "payment_status": order.payment_status,
                "razorpay_payment_id": order.razorpay_payment_id,
                "created_at": order.created_at.isoformat(),
                "full_name": order.full_name,
                "phone": order.phone,
                "address_label": order.address_label,
                "house_flat_number": order.house_flat_number,
                "floor_number": order.floor_number,
                "building_street": order.building_street,
                "area_locality": order.area_locality,
                "delivery_instructions": order.delivery_instructions,
                "has_building_photo": has_photo,
                "building_photo_url": photo_url,
                "address": order.address,
                "city": order.city,
                "state": order.state,
                "pincode": order.pincode,
                "can_cancel": can_cancel,
                "step_info": order.step_info,
                "eta_display": order.eta_display,
                "driver": (
                    {
                        "name": partner.get_display_name(),
                        "phone": partner.phone or "",
                        "vehicle_type": partner.get_vehicle_type_display(),
                        "vehicle_number": partner.vehicle_number or "",
                    }
                    if partner and not is_terminal
                    else None
                ),
                "items": items_data,
            })

        return Response(
            {
                "success": True,
                "total_orders": len(order_data),
                "orders": order_data,
            },
            status=status.HTTP_200_OK,
        )


class PushDeviceAPIView(APIView):
    authentication_classes = [TokenAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request):
        expo_push_token = str(
            request.data.get("expo_push_token") or ""
        ).strip()

        platform = str(
            request.data.get("platform") or ""
        ).strip().lower()

        if not expo_push_token:
            return Response(
                {
                    "success": False,
                    "message": "Expo push token is required."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if len(expo_push_token) > 255:
            return Response(
                {
                    "success": False,
                    "message": "Invalid Expo push token."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if platform not in ("android", "ios"):
            return Response(
                {
                    "success": False,
                    "message": "Platform must be android or ios."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            device, created = PushDevice.objects.update_or_create(
                expo_push_token=expo_push_token,
                defaults={
                    "user": request.user,
                    "platform": platform,
                },
            )

            return Response(
                {
                    "success": True,
                    "message": "Push device registered successfully.",
                    "created": created,
                },
                status=status.HTTP_200_OK,
            )

        except IntegrityError:
            return Response(
                {
                    "success": False,
                    "message": "Could not register this device."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )


class SendOTPAPIView(APIView):
    """Mobile DRF endpoint to send a 6-digit customer login/signup Email OTP."""

    authentication_classes = []
    permission_classes = []

    def post(self, request):
        if not isinstance(request.data, dict):
            return Response(
                {"success": False, "message": "Invalid JSON payload.", "error": "Invalid JSON payload."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        email = normalize_email(request.data.get("email") or "")
        username = str(
            request.data.get("username")
            or request.data.get("name")
            or request.data.get("full_name")
            or ""
        ).strip()

        if username:
            ok_name, name_err, _ = validate_customer_otp_username(username, email)
            if not ok_name:
                return Response(
                    {"success": False, "message": name_err, "error": name_err},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        success, message, extra = request_otp(email, "customer_login", request=request)
        if not success:
            err_status = (
                status.HTTP_429_TOO_MANY_REQUESTS
                if ("cooldown_remaining" in extra or "Too many" in message)
                else status.HTTP_400_BAD_REQUEST
            )
            return Response(
                {"success": False, "message": message, "error": message, **extra},
                status=err_status,
            )

        return Response(
            {"success": True, "message": message, **extra},
            status=status.HTTP_200_OK,
        )


class VerifyOTPAPIView(APIView):
    """Mobile DRF endpoint to verify a customer Email OTP and return a DRF Token."""

    authentication_classes = []
    permission_classes = []

    def post(self, request):
        if not isinstance(request.data, dict):
            return Response(
                {"success": False, "message": "Invalid JSON payload.", "error": "Invalid JSON payload."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        email = normalize_email(request.data.get("email") or "")
        otp = str(request.data.get("otp") or "").strip()
        submitted_username = str(
            request.data.get("username")
            or request.data.get("name")
            or request.data.get("full_name")
            or ""
        ).strip()

        if submitted_username:
            ok_name, name_err, submitted_username = validate_customer_otp_username(submitted_username, email)
            if not ok_name:
                return Response(
                    {"success": False, "message": name_err, "error": name_err},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        success, message, extra = verify_otp_submission(email, otp, "customer_login", request=request)
        if not success:
            err_status = (
                status.HTTP_429_TOO_MANY_REQUESTS
                if "retry_after" in extra
                else status.HTTP_400_BAD_REQUEST
            )
            return Response(
                {"success": False, "message": message, "error": message, **extra},
                status=err_status,
            )

        user, is_new_user, err_msg, err_status = resolve_or_create_customer_from_otp(
            email,
            submitted_username=submitted_username,
        )
        if err_msg or user is None:
            return Response(
                {"success": False, "message": err_msg, "error": err_msg},
                status=err_status,
            )

        token, _ = Token.objects.get_or_create(user=user)
        return Response(
            {
                "success": True,
                "message": "Account created and verified successfully." if is_new_user else "Login successful.",
                "token": token.key,
                "is_new_user": is_new_user,
                "user": {
                    "id": user.id,
                    "username": user.username,
                    "email": user.email,
                    "first_name": user.first_name,
                },
            },
            status=status.HTTP_200_OK,
        )


class ForgotPasswordSendOTPAPIView(APIView):
    """POST /accounts/api/auth/forgot-password/send-otp/"""
    authentication_classes = []
    permission_classes = []

    def post(self, request):
        email = normalize_email(request.data.get("email", ""))
        success, message, extra = request_otp(email, purpose="forgot_password", request=request)
        if not success:
            return Response(
                {
                    "success": False,
                    "error": message,
                    "message": message,
                    "retry_after": extra.get("retry_after", 0),
                },
                status=extra.get("status_code", status.HTTP_400_BAD_REQUEST),
            )
        return Response(
            {
                "success": True,
                "message": message,
                "email": extra.get("email", email),
                "cooldown": extra.get("cooldown", 60),
            },
            status=status.HTTP_200_OK,
        )


class ForgotPasswordVerifyOTPAPIView(APIView):
    """POST /accounts/api/auth/forgot-password/verify-otp/"""
    authentication_classes = []
    permission_classes = []

    def post(self, request):
        email = normalize_email(request.data.get("email", ""))
        otp_code = str(request.data.get("otp", "") or request.data.get("otp_code", "")).strip()

        if not email or not otp_code:
            msg = "Both email and 6-digit verification code are required."
            return Response({"success": False, "error": msg, "message": msg}, status=status.HTTP_400_BAD_REQUEST)

        success, message, extra = verify_otp_submission(email, otp_code, purpose="forgot_password")
        if not success:
            return Response({"success": False, "error": message, "message": message}, status=status.HTTP_400_BAD_REQUEST)

        user = User.objects.filter(email__iexact=email).first()
        if not user:
            msg = "User account not found."
            return Response({"success": False, "error": msg, "message": msg}, status=status.HTTP_400_BAD_REQUEST)

        reset_token = create_password_reset_token(user.id, email, extra.get("otp_id", 0))
        return Response(
            {
                "success": True,
                "message": "Verification code verified. Enter your new password.",
                "reset_token": reset_token,
                "email": email,
            },
            status=status.HTTP_200_OK,
        )


class ResetPasswordAPIView(APIView):
    """POST /accounts/api/auth/reset-password/"""
    authentication_classes = []
    permission_classes = []

    def post(self, request):
        reset_token = str(request.data.get("reset_token", "")).strip()
        new_password = str(request.data.get("new_password", "")).strip()
        confirm_password = str(request.data.get("confirm_password", "")).strip()

        success, message = verify_and_apply_password_reset(
            reset_token, new_password, confirm_password
        )
        return Response(
            {
                "success": success,
                "message": message if success else "",
                "error": "" if success else message,
            },
            status=status.HTTP_200_OK if success else status.HTTP_400_BAD_REQUEST,
        )
