from django.conf import settings
from django.db import models


ROLE_PERMISSION_PRESETS = {
    "product_manager": {
        "can_view_products": True,
        "can_add_products": True,
        "can_edit_products": True,
        "can_manage_inventory": False,
        "can_create_categories": False,
        "can_view_orders": False,
        "can_process_orders": False,
        "can_pack_orders": False,
        "can_view_customer_support": False,
    },
    "order_manager": {
        "can_view_products": False,
        "can_add_products": False,
        "can_edit_products": False,
        "can_manage_inventory": False,
        "can_create_categories": False,
        "can_view_orders": True,
        "can_process_orders": True,
        "can_pack_orders": False,
        "can_view_customer_support": False,
    },
    "inventory_manager": {
        "can_view_products": True,
        "can_add_products": False,
        "can_edit_products": False,
        "can_manage_inventory": True,
        "can_create_categories": False,
        "can_view_orders": False,
        "can_process_orders": False,
        "can_pack_orders": True,
        "can_view_customer_support": False,
    },
    "customer_support": {
        "can_view_products": False,
        "can_add_products": False,
        "can_edit_products": False,
        "can_manage_inventory": False,
        "can_create_categories": False,
        "can_view_orders": True,
        "can_process_orders": False,
        "can_pack_orders": False,
        "can_view_customer_support": True,
    },
}

PERMISSION_FIELDS = (
    "can_view_products",
    "can_add_products",
    "can_edit_products",
    "can_manage_inventory",
    "can_create_categories",
    "can_view_orders",
    "can_process_orders",
    "can_pack_orders",
    "can_view_customer_support",
)


class StaffProfile(models.Model):
    """
    Restricted operational staff account managed exclusively by Admin.
    Staff users must NEVER receive unrestricted Django Admin (is_staff=True)
    or superuser privileges; all access is gated by explicit module flags.
    """
    ROLE_CHOICES = [
        ("product_manager", "Product Manager"),
        ("order_manager", "Order Manager"),
        ("inventory_manager", "Inventory Manager"),
        ("customer_support", "Customer Support"),
        ("custom", "Custom Permissions"),
    ]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="staff_profile",
    )
    full_name = models.CharField(max_length=150)
    email = models.EmailField()
    phone = models.CharField(max_length=20, blank=True, default="")
    role = models.CharField(
        max_length=30,
        choices=ROLE_CHOICES,
        default="custom",
        db_index=True,
    )

    # Granular module permissions enforced server-side
    can_view_products = models.BooleanField(
        default=False,
        help_text="Search and view TipsyCart catalog products (read-only on store/other items; delete is never allowed).",
    )
    can_add_products = models.BooleanField(
        default=False,
        help_text="Submit new Simple or Variable products with full details and images (always awaits Admin approval).",
    )
    can_edit_products = models.BooleanField(
        default=False,
        help_text="Edit permitted product submissions or drafts (cannot delete any added product).",
    )
    can_manage_inventory = models.BooleanField(
        default=False,
        help_text="Update product stock count and availability only.",
    )
    can_create_categories = models.BooleanField(
        default=False,
        help_text="Allow creating new Categories & Subcategories (submitted as Pending until Admin approves).",
    )
    can_view_orders = models.BooleanField(default=False)
    can_process_orders = models.BooleanField(default=False)
    can_pack_orders = models.BooleanField(
        default=False,
        help_text="Access the restricted order packing queue (product names, variants, quantities, packing status only).",
    )
    can_view_customer_support = models.BooleanField(default=False)

    is_active = models.BooleanField(default=True, db_index=True)
    notes = models.TextField(blank=True, default="")
    invited_at = models.DateTimeField(null=True, blank=True)
    invite_accepted_at = models.DateTimeField(null=True, blank=True)
    invite_token_jti = models.CharField(max_length=64, blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_staff_profiles",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Staff Account"
        verbose_name_plural = "Staff Accounts"

    def __str__(self):
        state = "Active" if self.is_active else "Inactive"
        return f"{self.full_name} ({self.get_role_display()} - {state})"

    def apply_role_defaults(self, role_key: str | None = None):
        target_role = role_key or self.role
        preset = ROLE_PERMISSION_PRESETS.get(target_role)
        if preset:
            for field_name, value in preset.items():
                setattr(self, field_name, value)

    def has_perm_flag(self, perm_name: str) -> bool:
        if not self.is_active or not self.user.is_active:
            return False
        if perm_name not in PERMISSION_FIELDS:
            return False
        return bool(getattr(self, perm_name, False))

    def has_any_perm(self, *perm_names: str) -> bool:
        return any(self.has_perm_flag(p) for p in perm_names)

    def get_permissions_dict(self) -> dict[str, bool]:
        return {field: bool(getattr(self, field, False)) for field in PERMISSION_FIELDS}

    @property
    def staff_id(self) -> str:
        return f"STF-{self.id:04d}" if self.id else "STF-NEW"
