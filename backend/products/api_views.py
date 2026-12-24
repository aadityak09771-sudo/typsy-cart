from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.authentication import SessionAuthentication, TokenAuthentication
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from products.models import Product
from products.services.catalog_service import (
    CatalogServiceError,
    approve_product_submission,
    reject_product_submission,
    serialize_product_submission,
)


class IsAuthorizedAdminUser(BasePermission):
    """Strict Admin-only API permission (never allows non-is_staff Staff or Vendor accounts)."""

    def has_permission(self, request, view):
        user = getattr(request, "user", None)
        return bool(
            user
            and user.is_authenticated
            and user.is_active
            and user.is_staff
            and not hasattr(user, "vendor_profile")
            and not hasattr(user, "staff_profile")
        )


class AdminProductSubmissionsListAPIView(APIView):
    authentication_classes = [TokenAuthentication, SessionAuthentication]
    permission_classes = [IsAuthorizedAdminUser]

    def get(self, request):
        from products.services.admin_search import normalize_admin_search_query, search_products_queryset

        status_filter = str(request.GET.get("approval_status") or "").strip().lower()
        q = normalize_admin_search_query(request.GET.get("q", ""))
        qs = (
            Product.objects.select_related(
                "category_ref",
                "subcategory_ref",
                "vendor__shop",
                "submitted_by",
                "reviewed_by",
            )
            .order_by("-created_at")
        )
        if status_filter in ("pending", "approved", "rejected"):
            qs = qs.filter(approval_status=status_filter)
        elif str(request.GET.get("only_submissions", "")).lower() in ("1", "true"):
            qs = qs.filter(approval_status__in=("pending", "rejected"))
        if q:
            qs = search_products_queryset(qs, q)

        return Response({
            "success": True,
            "submissions": [serialize_product_submission(p) for p in qs[:100]],
        })


class AdminProductSubmissionDetailAPIView(APIView):
    authentication_classes = [TokenAuthentication, SessionAuthentication]
    permission_classes = [IsAuthorizedAdminUser]

    def get(self, request, product_id):
        product = get_object_or_404(
            Product.objects.select_related("category_ref", "subcategory_ref", "vendor__shop", "submitted_by", "reviewed_by"),
            pk=product_id,
        )
        return Response({
            "success": True,
            "submission": serialize_product_submission(product),
        })


class AdminApproveSubmissionAPIView(APIView):
    authentication_classes = [TokenAuthentication, SessionAuthentication]
    permission_classes = [IsAuthorizedAdminUser]

    def post(self, request, product_id):
        product = get_object_or_404(Product, pk=product_id)
        try:
            updated = approve_product_submission(request.user, product)
            return Response({
                "success": True,
                "submission": serialize_product_submission(updated),
            })
        except CatalogServiceError as exc:
            return Response({"success": False, "error": exc.message}, status=exc.status)


class AdminRejectSubmissionAPIView(APIView):
    authentication_classes = [TokenAuthentication, SessionAuthentication]
    permission_classes = [IsAuthorizedAdminUser]

    def post(self, request, product_id):
        product = get_object_or_404(Product, pk=product_id)
        reason = request.data.get("rejection_reason", "")
        try:
            updated = reject_product_submission(request.user, product, reason)
            return Response({
                "success": True,
                "submission": serialize_product_submission(updated),
            })
        except CatalogServiceError as exc:
            return Response({"success": False, "error": exc.message}, status=exc.status)
