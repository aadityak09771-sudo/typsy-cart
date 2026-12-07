from django.conf import settings
from django.db import models
from django.utils.text import slugify


class Shop(models.Model):
    """Shop storefront entity linked to vendor accounts."""
    name = models.CharField(max_length=150, unique=True, db_index=True)
    slug = models.SlugField(max_length=170, unique=True, blank=True)
    description = models.TextField(blank=True, default="")
    phone = models.CharField(max_length=20, blank=True, default="")
    email = models.EmailField(blank=True, default="")
    address = models.TextField(blank=True, default="")
    city = models.CharField(max_length=100, default="Kanpur")
    pincode = models.CharField(max_length=10, blank=True, default="")
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "Shop"
        verbose_name_plural = "Shops"

    def __str__(self):
        return f"{self.name} ({self.city})"

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.name) or "shop"
            candidate = base
            counter = 1
            while Shop.objects.filter(slug=candidate).exclude(pk=self.pk).exists():
                candidate = f"{base}-{counter}"
                counter += 1
            self.slug = candidate
        super().save(*args, **kwargs)


VENDOR_PERMISSION_FIELDS = (
    "can_view_products",
    "can_add_products",
    "can_edit_products",
    "can_manage_inventory",
    "can_create_categories",
    "can_view_orders",
    "can_publish_directly",
)


class VendorProfile(models.Model):
    """
    Shop-specific vendor account managed exclusively by Admin.
    Never grants Django Admin or superuser permissions.
    """
    STATUS_CHOICES = [
        ("active", "Active"),
        ("suspended", "Suspended"),
        ("deactivated", "Deactivated"),
    ]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="vendor_profile",
    )
    shop = models.ForeignKey(
        Shop,
        on_delete=models.PROTECT,
        related_name="vendors",
    )
    full_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=20)
    email = models.EmailField(blank=True, default="")
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="active",
        db_index=True,
    )
    can_view_products = models.BooleanField(
        default=True,
        help_text="View own products and search TipsyCart catalog (read-only store lookup; delete is never allowed).",
    )
    can_add_products = models.BooleanField(
        default=True,
        help_text="Add new Simple or Variable products with full options under this vendor shop.",
    )
    can_edit_products = models.BooleanField(
        default=True,
        help_text="Edit ONLY this shop's products (cannot edit other vendors/store products and cannot delete).",
    )
    can_manage_inventory = models.BooleanField(
        default=True,
        help_text="Update stock and availability for this shop's products.",
    )
    can_create_categories = models.BooleanField(
        default=False,
        help_text="Allow proposing new Categories & Subcategories (always requires Admin approval before appearing live).",
    )
    can_view_orders = models.BooleanField(
        default=True,
        help_text="View customer orders containing this shop's products.",
    )
    can_publish_directly = models.BooleanField(
        default=False,
        help_text="If checked, this vendor's non-food products publish directly without waiting for Admin approval (food & categories still require approval).",
    )
    notes = models.TextField(blank=True, default="")
    invited_at = models.DateTimeField(null=True, blank=True)
    invite_accepted_at = models.DateTimeField(null=True, blank=True)
    invite_token_jti = models.CharField(max_length=64, blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_vendor_profiles",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Vendor Account"
        verbose_name_plural = "Vendor Accounts"

    def __str__(self):
        return f"{self.full_name} — {self.shop.name} ({self.get_status_display()})"

    @property
    def vendor_id(self) -> str:
        return f"VND-{self.id:04d}" if self.id else "VND-NEW"

    @property
    def is_account_active(self) -> bool:
        return (
            self.status == "active"
            and bool(self.user_id and self.user.is_active)
            and bool(self.shop_id and self.shop.is_active)
        )

    def has_perm_flag(self, perm_name: str) -> bool:
        if not self.is_account_active:
            return False
        if perm_name not in VENDOR_PERMISSION_FIELDS:
            return False
        return bool(getattr(self, perm_name, False))

    def get_permissions_dict(self) -> dict[str, bool]:
        return {field: bool(getattr(self, field, False)) for field in VENDOR_PERMISSION_FIELDS}
