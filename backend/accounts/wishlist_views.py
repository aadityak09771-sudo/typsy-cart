from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.authentication import SessionAuthentication, TokenAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import WishlistItem
from products.models import Product, ProductVariant


def _serialize_wishlist_item(item: WishlistItem) -> dict:
    p = item.product
    is_purchasable = bool(p.is_active and p.approval_status == "approved")
    current_price = item.variant.price if item.variant_id else p.price
    orig_price = (
        item.variant.original_price
        if (item.variant_id and item.variant.original_price)
        else (p.original_price or current_price)
    )
    in_stock = (
        bool(item.variant.is_in_stock and item.variant.stock > 0)
        if item.variant_id
        else bool(p.is_available and p.stock > 0)
    )
    return {
        "id": item.id,
        "product_id": p.id,
        "variant_id": item.variant_id,
        "added_at": item.created_at.isoformat(),
        "product": {
            "id": p.id,
            "name": p.name,
            "brand": p.brand or "",
            "pack_size": p.display_pack_label,
            "pieces_count": p.pieces_count,
            "price": str(current_price),
            "original_price": str(orig_price),
            "discount_percentage": p.discount_percentage,
            "image_url": p.get_image_url(),
            "in_stock": in_stock,
            "is_purchasable": is_purchasable,
            "url": f"/product/{p.id}/",
        },
    }


class WishlistListAPIView(APIView):
    authentication_classes = [TokenAuthentication, SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        items = (
            WishlistItem.objects.filter(user=request.user)
            .select_related("product__category_ref", "variant")
            .order_by("-created_at")
        )
        return Response({
            "success": True,
            "count": items.count(),
            "items": [_serialize_wishlist_item(it) for it in items],
        })


class WishlistToggleAPIView(APIView):
    authentication_classes = [TokenAuthentication, SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request):
        raw_pid = request.data.get("product_id")
        try:
            product_id = int(raw_pid)
        except (TypeError, ValueError):
            return Response(
                {"success": False, "error": "Valid product_id is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        existing = WishlistItem.objects.filter(user=request.user, product_id=product_id).first()
        if existing:
            existing.delete()
            return Response({
                "success": True,
                "in_wishlist": False,
                "product_id": product_id,
                "count": WishlistItem.objects.filter(user=request.user).count(),
            })

        # Only active & approved products can be added to wishlist
        product = Product.objects.filter(
            pk=product_id,
            is_active=True,
            approval_status="approved",
        ).first()
        if product is None:
            return Response(
                {"success": False, "error": "Product is unavailable."},
                status=status.HTTP_404_NOT_FOUND,
            )

        variant = None
        raw_vid = request.data.get("variant_id")
        if raw_vid not in (None, ""):
            try:
                vid = int(raw_vid)
            except (TypeError, ValueError):
                return Response(
                    {"success": False, "error": "Invalid variant_id."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            variant = ProductVariant.objects.filter(pk=vid, product=product, is_active=True).first()
            if variant is None:
                return Response(
                    {"success": False, "error": "Variant does not belong to this product."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        item = WishlistItem.objects.create(user=request.user, product=product, variant=variant)
        return Response({
            "success": True,
            "in_wishlist": True,
            "item_id": item.id,
            "product_id": product.id,
            "count": WishlistItem.objects.filter(user=request.user).count(),
        }, status=status.HTTP_201_CREATED)


class WishlistDetailAPIView(APIView):
    authentication_classes = [TokenAuthentication, SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def delete(self, request, item_id):
        item = get_object_or_404(WishlistItem, pk=item_id, user=request.user)
        item.delete()
        return Response({
            "success": True,
            "count": WishlistItem.objects.filter(user=request.user).count(),
        })
