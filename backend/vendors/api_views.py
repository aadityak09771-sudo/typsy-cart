from django.contrib.auth import authenticate
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.response import Response
from rest_framework.views import APIView

from products.models import Product

from .permissions import (
    VENDOR_API_AUTH_CLASSES,
    VENDOR_API_PERMISSIONS,
    clear_vendor_login_failures,
    get_active_vendor_profile,
    is_vendor_login_locked,
    record_vendor_login_failure,
)
from .services import (
    VendorServiceError,
    create_vendor_product,
    get_vendor_orders_summary,
    serialize_vendor_product,
    serialize_vendor_profile,
    update_vendor_product,
)


class VendorLoginAPIView(APIView):
    authentication_classes = []
    permission_classes = []

    def post(self, request):
        username = str(request.data.get("username") or "").strip()
        if is_vendor_login_locked(request, username):
            return Response(
                {"success": False, "error": "Too many failed login attempts. Try again later."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        password = request.data.get("password") or ""
        if not username or not password:
            return Response(
                {"success": False, "error": "Username and password are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        user = authenticate(request=request, username=username, password=password)
        if user is None:
            record_vendor_login_failure(request, username)
            return Response(
                {"success": False, "error": "Invalid vendor credentials."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        vendor = get_active_vendor_profile(user)
        if vendor is None:
            record_vendor_login_failure(request, username)
            return Response(
                {"success": False, "error": "Vendor account is inactive, suspended, or unavailable."},
                status=status.HTTP_403_FORBIDDEN,
            )

        clear_vendor_login_failures(request, username)
        token, _ = Token.objects.get_or_create(user=user)

        return Response({
            "success": True,
            "token": token.key,
            "vendor": serialize_vendor_profile(vendor),
        })


class VendorLogoutAPIView(APIView):
    authentication_classes = VENDOR_API_AUTH_CLASSES
    permission_classes = VENDOR_API_PERMISSIONS

    def post(self, request):
        if request.auth and hasattr(request.auth, "delete"):
            request.auth.delete()
        return Response({"success": True, "message": "Vendor logged out."})


class VendorMeAPIView(APIView):
    authentication_classes = VENDOR_API_AUTH_CLASSES
    permission_classes = VENDOR_API_PERMISSIONS

    def get(self, request):
        return Response({
            "success": True,
            "vendor": serialize_vendor_profile(request.vendor_profile),
        })


class VendorDashboardAPIView(APIView):
    authentication_classes = VENDOR_API_AUTH_CLASSES
    permission_classes = VENDOR_API_PERMISSIONS

    def get(self, request):
        vendor = request.vendor_profile
        own_products = Product.objects.filter(vendor=vendor)
        return Response({
            "success": True,
            "vendor": serialize_vendor_profile(vendor),
            "stats": {
                "total_products": own_products.count(),
                "approved_products": own_products.filter(approval_status="approved").count(),
                "pending_products": own_products.filter(approval_status="pending").count(),
                "rejected_products": own_products.filter(approval_status="rejected").count(),
                "low_stock_products": own_products.filter(stock__lte=10).count(),
            },
        })


class VendorProductsAPIView(APIView):
    authentication_classes = VENDOR_API_AUTH_CLASSES
    permission_classes = VENDOR_API_PERMISSIONS

    def get(self, request):
        from products.services.admin_search import normalize_admin_search_query, search_products_queryset

        vendor = request.vendor_profile
        q = normalize_admin_search_query(request.GET.get("q", ""))
        qs = Product.objects.filter(vendor=vendor).select_related("category_ref", "subcategory_ref").order_by("-created_at")
        if q:
            qs = search_products_queryset(qs, q)
        products = qs[:100]
        return Response({
            "success": True,
            "products": [serialize_vendor_product(p) for p in products],
        })

    def post(self, request):
        try:
            product = create_vendor_product(
                request.vendor_profile,
                request.data,
                uploaded_image=request.FILES.get("image"),
                gallery_files=request.FILES.getlist("gallery_images"),
            )
            return Response({
                "success": True,
                "product": serialize_vendor_product(product),
            }, status=status.HTTP_201_CREATED)
        except VendorServiceError as exc:
            return Response({"success": False, "error": exc.message}, status=exc.status)


class VendorProductDetailAPIView(APIView):
    authentication_classes = VENDOR_API_AUTH_CLASSES
    permission_classes = VENDOR_API_PERMISSIONS

    def get(self, request, product_id):
        product = get_object_or_404(Product, pk=product_id, vendor=request.vendor_profile)
        return Response({"success": True, "product": serialize_vendor_product(product)})

    def patch(self, request, product_id):
        product = get_object_or_404(Product, pk=product_id, vendor=request.vendor_profile)
        try:
            updated = update_vendor_product(
                request.vendor_profile,
                product,
                request.data,
                uploaded_image=request.FILES.get("image"),
                gallery_files=request.FILES.getlist("gallery_images"),
            )
            return Response({"success": True, "product": serialize_vendor_product(updated)})
        except VendorServiceError as exc:
            return Response({"success": False, "error": exc.message}, status=exc.status)


class VendorOrdersAPIView(APIView):
    authentication_classes = VENDOR_API_AUTH_CLASSES
    permission_classes = VENDOR_API_PERMISSIONS

    def get(self, request):
        orders = get_vendor_orders_summary(request.vendor_profile, limit=50)
        return Response({
            "success": True,
            "orders": orders,
        })
