import os
from decimal import Decimal

from django import forms

from products.admin import validate_direct_image_url
from products.models import Category, Product, Subcategory

ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
MAX_UPLOAD_IMAGE_BYTES = 10 * 1024 * 1024

FOOD_FIELDS = (
    "is_food_item",
    "dietary_preference",
    "ingredients",
    "allergen_info",
    "storage_instructions",
    "manufacture_date",
    "best_before_info",
    "manufacturer_packer_details",
    "fssai_license_number",
)

CATALOG_CORE_FIELDS = (
    "name",
    "product_number",
    "barcode",
    "brand",
    "description",
    "category_ref",
    "subcategory_ref",
    "product_type",
    "variant_display_style",
    "unit_type",
    "unit",
    "unit_value",
    "pack_size",
    "pieces_count",
    "original_price",
    "price",
    "discount_enabled",
    "discount_type",
    "discount_value",
    "stock",
    "is_available",
    "image",
    "image_url",
    "similar_products",
)


class PortalProductForm(forms.ModelForm):
    """
    Reusable Admin-aligned product form shared by Staff Portal and Vendor Portal.
    Supports full catalog submission as well as inventory-only restrictions.
    Never exposes Admin-only flags (`is_featured`, `is_deal_of_the_day`,
    `approval_status`, `vendor`) to Staff/Vendor callers.
    """

    class Meta:
        model = Product
        fields = list(CATALOG_CORE_FIELDS) + list(FOOD_FIELDS)

    def __init__(self, *args, field_mode: str = "full", submitted_by_user=None, vendor=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.field_mode = field_mode

        from django.db.models import Q

        cat_q = Q(is_active=True, approval_status="approved")
        sub_q = Q(is_active=True, approval_status="approved")
        if vendor is not None:
            cat_q |= Q(submitted_by_vendor=vendor, approval_status="pending")
            sub_q |= Q(submitted_by_vendor=vendor, approval_status="pending")
        if submitted_by_user is not None:
            cat_q |= Q(submitted_by=submitted_by_user, approval_status="pending")
            sub_q |= Q(submitted_by=submitted_by_user, approval_status="pending")

        if "category_ref" in self.fields:
            self.fields["category_ref"].queryset = Category.objects.filter(cat_q).order_by(
                "display_order", "name"
            )
            self.fields["category_ref"].required = True
            self.fields["category_ref"].empty_label = "Select Category"
            self.fields["category_ref"].label_from_instance = (
                lambda c: f"{c.name} [Pending Approval]" if c.approval_status != "approved" else c.name
            )
        if "subcategory_ref" in self.fields:
            self.fields["subcategory_ref"].queryset = Subcategory.objects.filter(sub_q).select_related("category").order_by("name")
            self.fields["subcategory_ref"].required = False
            self.fields["subcategory_ref"].empty_label = "None"
            self.fields["subcategory_ref"].label_from_instance = (
                lambda s: f"{s.category.name} → {s.name} [Pending Approval]" if s.approval_status != "approved" else f"{s.category.name} → {s.name}"
            )
        if "similar_products" in self.fields:
            sim_qs = Product.objects.filter(is_active=True, approval_status="approved")
            if self.instance and self.instance.pk:
                sim_qs = sim_qs.exclude(pk=self.instance.pk)
            self.fields["similar_products"].queryset = sim_qs.order_by("name")
            self.fields["similar_products"].required = False
        if "price" in self.fields:
            self.fields["price"].required = False
        if "discount_value" in self.fields and self.fields["discount_value"].initial is None:
            self.fields["discount_value"].initial = Decimal("0.00")

        for field_name in (
            "product_number",
            "barcode",
            "brand",
            "description",
            "product_type",
            "variant_display_style",
            "unit_type",
            "unit",
            "unit_value",
            "pack_size",
            "pieces_count",
            "original_price",
            "discount_enabled",
            "discount_type",
            "discount_value",
            "image",
            "image_url",
            "similar_products",
            *FOOD_FIELDS,
        ):
            if field_name in self.fields:
                self.fields[field_name].required = False

        if field_mode == "inventory_only":
            keep = {"stock", "is_available"}
            for name in list(self.fields.keys()):
                if name not in keep:
                    del self.fields[name]

    def clean_name(self):
        name = (self.cleaned_data.get("name") or "").strip()
        if not name:
            raise forms.ValidationError("Product name is required.")
        return name

    def clean_price(self):
        price = self.cleaned_data.get("price")
        if price is not None and price <= Decimal("0.00"):
            raise forms.ValidationError("Selling price must be greater than zero.")
        return price.quantize(Decimal("0.01")) if price is not None else price

    def clean_original_price(self):
        orig = self.cleaned_data.get("original_price")
        if orig is not None and orig <= Decimal("0.00"):
            raise forms.ValidationError("Original MRP must be greater than zero.")
        return orig.quantize(Decimal("0.01")) if orig is not None else orig

    def clean_stock(self):
        stock = self.cleaned_data.get("stock")
        if stock is None or stock < 0:
            raise forms.ValidationError("Stock cannot be negative.")
        return stock

    def clean_image(self):
        img = self.cleaned_data.get("image")
        if img and hasattr(img, "size"):
            if img.size > MAX_UPLOAD_IMAGE_BYTES:
                raise forms.ValidationError("Image file must be smaller than 10 MB.")
            ext = os.path.splitext(getattr(img, "name", "") or "")[1].lower()
            if ext not in ALLOWED_IMAGE_EXTENSIONS:
                raise forms.ValidationError("Supported image formats are JPG, PNG, WEBP, and GIF.")
        return img

    def clean_image_url(self):
        raw = (self.cleaned_data.get("image_url") or "").strip()
        if raw:
            return validate_direct_image_url(raw) or ""
        return ""

    def clean(self):
        cleaned = super().clean()
        if self.field_mode == "inventory_only":
            return cleaned

        cat = cleaned.get("category_ref")
        subcat = cleaned.get("subcategory_ref")
        if cat and subcat and subcat.category_id != cat.id:
            self.add_error("subcategory_ref", "Selected subcategory does not belong to the chosen category.")

        price = cleaned.get("price")
        orig = cleaned.get("original_price")
        disc_on = cleaned.get("discount_enabled")
        disc_type = cleaned.get("discount_type") or "percentage"
        disc_val = cleaned.get("discount_value")

        if disc_on and disc_val and disc_val > Decimal("0.00"):
            if disc_type == "percentage" and disc_val > Decimal("99.00"):
                self.add_error("discount_value", "Percentage discount cannot exceed 99%.")
            elif disc_type == "fixed" and orig and disc_val >= orig:
                self.add_error("discount_value", "Fixed discount cannot equal or exceed original MRP.")

        if price is None:
            if orig is not None and orig > Decimal("0.00"):
                if disc_on and disc_val and disc_val > Decimal("0.00"):
                    if disc_type == "percentage":
                        pct = min(Decimal("99.00"), max(Decimal("0.00"), Decimal(str(disc_val))))
                        price = max(Decimal("1.00"), round(Decimal(str(orig)) * (Decimal("100.00") - pct) / Decimal("100.00"), 2))
                    else:
                        price = max(Decimal("1.00"), round(Decimal(str(orig)) - Decimal(str(disc_val)), 2))
                else:
                    price = orig
                cleaned["price"] = price
            else:
                self.add_error("price", "Enter a Selling Price or Original MRP.")

        if orig is None and price is not None and price > Decimal("0.00"):
            cleaned["original_price"] = price
            orig = price

        if price is not None and orig is not None and orig < price:
            self.add_error("original_price", "Original MRP cannot be less than selling price.")

        # Default food flag when category explicitly marks food items
        if cat and getattr(cat, "is_food_category", False) and not cleaned.get("is_food_item"):
            has_food_data = any(bool(cleaned.get(f)) for f in FOOD_FIELDS if f != "is_food_item")
            if has_food_data:
                cleaned["is_food_item"] = True

        return cleaned


def _clean_taxonomy_image(img):
    if img and hasattr(img, "size"):
        if img.size > MAX_UPLOAD_IMAGE_BYTES:
            raise forms.ValidationError("Image file must be smaller than 10 MB.")
        ext = os.path.splitext(getattr(img, "name", "") or "")[1].lower()
        if ext not in ALLOWED_IMAGE_EXTENSIONS:
            raise forms.ValidationError("Supported image formats are JPG, PNG, WEBP, and GIF.")
    return img


class PortalCategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ("name", "description", "image", "image_url", "is_food_category")

    def clean_image(self):
        return _clean_taxonomy_image(self.cleaned_data.get("image"))

    def clean_image_url(self):
        raw = (self.cleaned_data.get("image_url") or "").strip()
        return validate_direct_image_url(raw) or "" if raw else ""


class PortalSubcategoryForm(forms.ModelForm):
    class Meta:
        model = Subcategory
        fields = ("category", "name", "description", "image", "image_url")

    def __init__(self, *args, submitted_by_user=None, vendor=None, **kwargs):
        super().__init__(*args, **kwargs)
        from django.db.models import Q

        cat_q = Q(is_active=True, approval_status="approved")
        if vendor is not None:
            cat_q |= Q(submitted_by_vendor=vendor, approval_status="pending")
        if submitted_by_user is not None:
            cat_q |= Q(submitted_by=submitted_by_user, approval_status="pending")
        self.fields["category"].queryset = Category.objects.filter(cat_q).order_by("display_order", "name")
        self.fields["category"].label_from_instance = (
            lambda c: f"{c.name} [Pending Approval]" if c.approval_status != "approved" else c.name
        )

    def clean_image(self):
        return _clean_taxonomy_image(self.cleaned_data.get("image"))

    def clean_image_url(self):
        raw = (self.cleaned_data.get("image_url") or "").strip()
        return validate_direct_image_url(raw) or "" if raw else ""
