from django.contrib.auth import authenticate
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.response import Response
from rest_framework.views import APIView

from orders.models import Order
from products.models import Product

from .permissions import (
    STAFF_API_AUTH_CLASSES,
    clear_staff_login_failures,
    get_active_staff_profile,
    is_staff_login_locked,
    record_staff_login_failure,
    staff_api_permissions,
)
from .services import (
    StaffServiceError,
    create_staff_product,
    serialize_staff_order,
    serialize_staff_product,
    serialize_staff_profile,
    update_staff_order_status,
    update_staff_product,
)


class StaffLoginAPIView(APIView):
    authentication_classes = []
    permission_classes = []

    def post(self, request):
        username = str(request.data.get("username") or "").strip()
        if is_staff_login_locked(request, username):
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
            record_staff_login_failure(request, username)
            return Response(
                {"success": False, "error": "Invalid staff credentials."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        profile = get_active_staff_profile(user)
        if profile is None:
            record_staff_login_failure(request, username)
            return Response(
                {"success": False, "error": "Staff portal access denied or account deactivated."},
                status=status.HTTP_403_FORBIDDEN,
            )

        clear_staff_login_failures(request, username)
        token, _ = Token.objects.get_or_create(user=user)

        return Response({
            "success": True,
            "token": token.key,
            "staff": serialize_staff_profile(profile),
        })


class StaffLogoutAPIView(APIView):
    authentication_classes = STAFF_API_AUTH_CLASSES
    permission_classes = staff_api_permissions()

    def post(self, request):
        if request.auth and hasattr(request.auth, "delete"):
            request.auth.delete()
        return Response({"success": True, "message": "Staff logged out."})


class StaffMeAPIView(APIView):
    authentication_classes = STAFF_API_AUTH_CLASSES
    permission_classes = staff_api_permissions()

    def get(self, request):
        return Response({
            "success": True,
            "staff": serialize_staff_profile(request.staff_profile),
        })


class StaffDashboardAPIView(APIView):
    authentication_classes = STAFF_API_AUTH_CLASSES
    permission_classes = staff_api_permissions()

    def get(self, request):
        profile = request.staff_profile
        modules = {}
        if profile.has_any_perm("can_view_products", "can_manage_inventory"):
            modules["products"] = {
                "total": Product.objects.count(),
                "low_stock": Product.objects.filter(stock__lte=10).count(),
            }
        if profile.has_any_perm("can_view_orders", "can_process_orders", "can_view_customer_support"):
            modules["orders"] = {
                "total": Order.objects.count(),
                "pending": Order.objects.filter(status__in=["Pending", "Confirmed", "Processing"]).count(),
            }

        return Response({
            "success": True,
            "staff": serialize_staff_profile(profile),
            "modules": modules,
        })


class StaffProductsAPIView(APIView):
    authentication_classes = STAFF_API_AUTH_CLASSES

    def get_permissions(self):
        if self.request.method == "POST":
            return [perm() for perm in staff_api_permissions("can_add_products")]
        return [perm() for perm in staff_api_permissions("can_view_products", "can_manage_inventory")]

    def get(self, request):
        from products.services.admin_search import normalize_admin_search_query, search_products_queryset

        q = normalize_admin_search_query(request.GET.get("q", ""))
        qs = Product.objects.select_related("category_ref", "subcategory_ref", "vendor__shop").order_by("-created_at")
        if q:
            qs = search_products_queryset(qs, q)
        products = qs[:100]
        return Response({
            "success": True,
            "products": [serialize_staff_product(p) for p in products],
        })

    def post(self, request):
        try:
            product = create_staff_product(
                request.staff_profile,
                request.data,
                uploaded_image=request.FILES.get("image"),
                gallery_files=request.FILES.getlist("gallery_images"),
            )
            return Response({
                "success": True,
                "product": serialize_staff_product(product),
            }, status=status.HTTP_201_CREATED)
        except StaffServiceError as exc:
            return Response({"success": False, "error": exc.message}, status=exc.status)


class StaffProductDetailAPIView(APIView):
    authentication_classes = STAFF_API_AUTH_CLASSES

    def get_permissions(self):
        if self.request.method == "GET":
            return [perm() for perm in staff_api_permissions("can_view_products", "can_manage_inventory")]
        return [perm() for perm in staff_api_permissions("can_edit_products", "can_manage_inventory")]

    def get(self, request, product_id):
        product = get_object_or_404(Product, pk=product_id)
        return Response({"success": True, "product": serialize_staff_product(product)})

    def patch(self, request, product_id):
        product = get_object_or_404(Product, pk=product_id)
        try:
            updated = update_staff_product(
                request.staff_profile,
                product,
                request.data,
                uploaded_image=request.FILES.get("image"),
                gallery_files=request.FILES.getlist("gallery_images"),
            )
            return Response({"success": True, "product": serialize_staff_product(updated)})
        except StaffServiceError as exc:
            return Response({"success": False, "error": exc.message}, status=exc.status)


class StaffOrdersAPIView(APIView):
    authentication_classes = STAFF_API_AUTH_CLASSES
    permission_classes = staff_api_permissions("can_view_orders", "can_process_orders", "can_view_customer_support")

    def get(self, request):
        include_support = request.staff_profile.has_perm_flag("can_view_customer_support")
        orders = Order.objects.prefetch_related("items").order_by("-created_at")[:50]
        return Response({
            "success": True,
            "orders": [serialize_staff_order(o, include_support_fields=include_support) for o in orders],
        })


class StaffOrderDetailAPIView(APIView):
    authentication_classes = STAFF_API_AUTH_CLASSES
    permission_classes = staff_api_permissions("can_process_orders")

    def patch(self, request, order_id):
        order = get_object_or_404(Order, pk=order_id)
        try:
            updated = update_staff_order_status(request.staff_profile, order, request.data.get("status", ""))
            return Response({
                "success": True,
                "order": serialize_staff_order(
                    updated,
                    include_support_fields=request.staff_profile.has_perm_flag("can_view_customer_support"),
                ),
            })
        except StaffServiceError as exc:
            return Response({"success": False, "error": exc.message}, status=exc.status)
