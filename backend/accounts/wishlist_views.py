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
    v = item.variant if item.variant_id and getattr(item.variant, "is_active", True) else None
    is_purchasable = bool(p.is_active and p.approval_status == "approved")
    current_price = v.price if v else p.price
    orig_price = (
        v.original_price
        if (v and v.original_price)
        else (p.original_price or current_price)
    )
    discount_pct = v.discount_percentage if v else p.discount_percentage
    in_stock = (
        bool(v.is_in_stock and v.stock > 0)
        if v
        else (
            bool(p.is_available and p.total_stock > 0)
            if p.is_variable
            else bool(p.is_available and p.stock > 0)
        )
    )
    image_url = v.get_image_url() if v else p.get_image_url()
    variant_title = v.get_title() if v else ""

    return {
        "id": item.id,
        "product_id": p.id,
        "variant_id": v.id if v else None,
        "added_at": item.created_at.isoformat(),
        "product": {
            "id": p.id,
            "name": p.name,
            "brand": p.brand or "",
            "pack_size": p.display_pack_label,
            "pieces_count": p.pieces_count,
            "price": str(current_price),
            "original_price": str(orig_price),
            "discount_percentage": discount_pct,
            "image_url": image_url,
            "in_stock": in_stock,
            "is_purchasable": is_purchasable,
            "is_variable": bool(p.is_variable),
            "variant_title": variant_title,
            "url": f"/product/{p.id}/",
        },
    }


def _parse_product_and_variant_ids(data):
    raw_pid = data.get("product_id") if isinstance(data, dict) else None
    try:
        product_id = int(raw_pid)
    except (TypeError, ValueError):
        return None, None, Response(
            {"success": False, "error": "Valid product_id is required."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    raw_vid = data.get("variant_id") if isinstance(data, dict) else None
    if raw_vid in (None, ""):
        return product_id, None, None

    try:
        variant_id = int(raw_vid)
    except (TypeError, ValueError):
        return None, None, Response(
            {"success": False, "error": "Invalid variant_id."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    return product_id, variant_id, None


def _resolve_active_product_and_variant(product_id, variant_id):
    product = Product.objects.filter(
        pk=product_id,
        is_active=True,
        approval_status="approved",
    ).first()
    if product is None:
        return None, None, Response(
            {"success": False, "error": "Product is unavailable."},
            status=status.HTTP_404_NOT_FOUND,
        )

    variant = None
    if variant_id is not None:
        variant = ProductVariant.objects.filter(
            pk=variant_id,
            product=product,
            is_active=True,
        ).first()
        if variant is None:
            return None, None, Response(
                {"success": False, "error": "Variant does not belong to this product."},
                status=status.HTTP_400_BAD_REQUEST,
            )

    return product, variant, None


class WishlistListAPIView(APIView):
    authentication_classes = [TokenAuthentication, SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        items = (
            WishlistItem.objects.filter(user=request.user)
            .select_related(
                "product__category_ref",
                "variant",
                "variant__colour",
                "variant__size",
            )
            .prefetch_related(
                "variant__images",
                "variant__colour__images",
            )
            .order_by("-created_at")
        )
        return Response({
            "success": True,
            "count": items.count(),
            "items": [_serialize_wishlist_item(it) for it in items],
        })

    def post(self, request):
        product_id, variant_id, parse_error = _parse_product_and_variant_ids(request.data)
        if parse_error is not None:
            return parse_error

        product, variant, resolve_error = _resolve_active_product_and_variant(
            product_id, variant_id
        )
        if resolve_error is not None:
            return resolve_error

        existing = WishlistItem.objects.filter(user=request.user, product=product).first()
        if existing:
            if variant is not None and existing.variant_id != variant.id:
                existing.variant = variant
                existing.save(update_fields=["variant"])
            elif variant_id is None and existing.variant_id is not None:
                # Keep existing variant selection if caller didn't override it
                pass

            return Response({
                "success": True,
                "in_wishlist": True,
                "item_id": existing.id,
                "product_id": product.id,
                "variant_id": existing.variant_id,
                "item": _serialize_wishlist_item(existing),
                "count": WishlistItem.objects.filter(user=request.user).count(),
            }, status=status.HTTP_200_OK)

        item = WishlistItem.objects.create(user=request.user, product=product, variant=variant)
        return Response({
            "success": True,
            "in_wishlist": True,
            "item_id": item.id,
            "product_id": product.id,
            "variant_id": item.variant_id,
            "item": _serialize_wishlist_item(item),
            "count": WishlistItem.objects.filter(user=request.user).count(),
        }, status=status.HTTP_201_CREATED)


class WishlistToggleAPIView(APIView):
    authentication_classes = [TokenAuthentication, SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request):
        product_id, variant_id, parse_error = _parse_product_and_variant_ids(request.data)
        if parse_error is not None:
            return parse_error

        existing = WishlistItem.objects.filter(user=request.user, product_id=product_id).first()
        if existing:
            # If item already has a saved variant and user explicitly chose a different variant, switch to it.
            if (
                existing.variant_id is not None
                and variant_id is not None
                and existing.variant_id != variant_id
            ):
                _, variant, resolve_error = _resolve_active_product_and_variant(
                    product_id, variant_id
                )
                if resolve_error is not None:
                    return resolve_error
                existing.variant = variant
                existing.save(update_fields=["variant"])
                return Response({
                    "success": True,
                    "in_wishlist": True,
                    "item_id": existing.id,
                    "product_id": product_id,
                    "variant_id": existing.variant_id,
                    "item": _serialize_wishlist_item(existing),
                    "count": WishlistItem.objects.filter(user=request.user).count(),
                })

            existing.delete()
            return Response({
                "success": True,
                "in_wishlist": False,
                "product_id": product_id,
                "variant_id": None,
                "count": WishlistItem.objects.filter(user=request.user).count(),
            })

        product, variant, resolve_error = _resolve_active_product_and_variant(
            product_id, variant_id
        )
        if resolve_error is not None:
            return resolve_error

        item = WishlistItem.objects.create(user=request.user, product=product, variant=variant)
        return Response({
            "success": True,
            "in_wishlist": True,
            "item_id": item.id,
            "product_id": product.id,
            "variant_id": item.variant_id,
            "item": _serialize_wishlist_item(item),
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
