from django import forms
from django.contrib import admin, messages
from django.contrib.auth import get_user_model
from django.db import transaction
from django.urls import reverse
from django.utils.html import format_html

from accounts.services.email_service import send_portal_invitation_email
from accounts.services.portal_auth import (
    create_portal_invitation_token,
    revoke_user_sessions_and_tokens,
)
from .models import Shop, VENDOR_PERMISSION_FIELDS, VendorProfile

User = get_user_model()


@admin.register(Shop)
class ShopAdmin(admin.ModelAdmin):
    list_display = ("name", "city", "pincode", "phone", "is_active", "vendor_count", "created_at")
    list_filter = ("is_active", "city")
    search_fields = ("name", "city", "pincode", "email", "phone")
    list_editable = ("is_active",)
    prepopulated_fields = {"slug": ("name",)}

    @admin.display(description="Vendors")
    def vendor_count(self, obj):
        return obj.vendors.count()


class VendorProfileAdminForm(forms.ModelForm):
    username = forms.CharField(
        max_length=150,
        required=False,
        help_text="Login username for the Vendor Portal (/vendor/login/).",
    )
    password = forms.CharField(
        widget=forms.PasswordInput(render_value=False),
        required=False,
        help_text="Enter a password (min 8 chars), or leave blank on creation and check 'Send invitation email' below.",
    )
    send_invitation_email = forms.BooleanField(
        required=False,
        initial=False,
        help_text="Send a single-use password setup link to the vendor's email via Resend.",
    )
    permissions_explicit = forms.BooleanField(
        required=False,
        initial=True,
        widget=forms.HiddenInput(),
    )

    class Meta:
        model = VendorProfile
        fields = [
            "shop",
            "full_name",
            "phone",
            "email",
            "status",
            *VENDOR_PERMISSION_FIELDS,
            "notes",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk and getattr(self.instance, "user_id", None):
            self.fields["username"].initial = self.instance.user.username
            if not self.instance.email:
                self.fields["email"].initial = self.instance.user.email
        else:
            self.fields["username"].required = True

    def clean_username(self):
        username = self.cleaned_data.get("username", "").strip()
        if not self.instance.pk:
            if not username:
                raise forms.ValidationError("Username is required.")
            if User.objects.filter(username__iexact=username).exists():
                raise forms.ValidationError("A user with this username already exists.")
        elif username and User.objects.filter(username__iexact=username).exclude(pk=self.instance.user_id).exists():
            raise forms.ValidationError("Another user already uses this username.")
        return username

    def clean_email(self):
        email = self.cleaned_data.get("email", "").strip().lower()
        if email:
            qs = User.objects.filter(email__iexact=email)
            if self.instance.pk and self.instance.user_id:
                qs = qs.exclude(pk=self.instance.user_id)
            if qs.exists():
                raise forms.ValidationError("Another user already uses this email address.")
        return email

    def clean_password(self):
        password = self.cleaned_data.get("password", "").strip()
        if password and len(password) < 8:
            raise forms.ValidationError("Password must be at least 8 characters long.")
        return password

    def clean(self):
        cleaned = super().clean()
        send_inv = bool(cleaned.get("send_invitation_email"))
        email = (cleaned.get("email") or "").strip()
        if send_inv and not email:
            self.add_error("email", "Email address is required when sending an invitation link.")
        if not self.instance.pk:
            pwd = (cleaned.get("password") or "").strip()
            if not pwd and not send_inv:
                self.add_error(
                    "password",
                    "Provide an initial password (min 8 chars) or check 'Send invitation email'.",
                )
        return cleaned

    def save(self, commit=True):
        vendor = super().save(commit=False)
        username = self.cleaned_data.get("username", "").strip()
        password = self.cleaned_data.get("password", "").strip()
        email = self.cleaned_data.get("email", "").strip().lower()
        full_name = self.cleaned_data.get("full_name", "").strip()

        # Backward compatibility: programmatic callers omitting new permission checkboxes get standard vendor defaults
        if (
            not vendor.pk
            and not self.data.get("permissions_explicit")
            and not any(k in self.data for k in VENDOR_PERMISSION_FIELDS if k != "can_publish_directly")
        ):
            vendor.can_view_products = True
            vendor.can_add_products = True
            vendor.can_edit_products = True
            vendor.can_manage_inventory = True
            vendor.can_view_orders = True

        with transaction.atomic():
            if not vendor.pk:
                user = User.objects.create_user(
                    username=username,
                    email=email,
                    password=password or None,
                )
                if not password:
                    user.set_unusable_password()
            else:
                user = vendor.user
                if username:
                    user.username = username
                if email:
                    user.email = email
                if password:
                    user.set_password(password)

            if full_name:
                parts = full_name.split(None, 1)
                user.first_name = parts[0]
                user.last_name = parts[1] if len(parts) > 1 else ""

            # Strict privilege isolation: vendors never get Django Admin or superuser rights
            user.is_staff = False
            user.is_superuser = False
            user.is_active = vendor.status == "active"
            user.save()

            if vendor.status != "active":
                vendor.invite_token_jti = ""
                revoke_user_sessions_and_tokens(user)

            vendor.user = user
            if commit:
                vendor.save()

        return vendor


@admin.register(VendorProfile)
class VendorProfileAdmin(admin.ModelAdmin):
    form = VendorProfileAdminForm
    list_display = (
        "vendor_id",
        "full_name",
        "shop",
        "phone",
        "status_badge",
        "permissions_summary",
        "can_publish_directly",
        "products_count",
        "last_login_display",
        "invited_at",
        "created_at",
    )
    list_filter = ("status", "can_create_categories", "can_publish_directly", "shop", "created_at")
    search_fields = ("full_name", "phone", "email", "user__username", "shop__name")
    readonly_fields = ("last_login_display", "invited_at", "invite_accepted_at", "created_by", "created_at", "updated_at")
    actions = ("activate_vendors", "suspend_vendors", "deactivate_vendors", "send_vendor_invitations")
    list_per_page = 25

    fieldsets = (
        ("Credentials & Shop Link", {
            "fields": ("username", "password", "send_invitation_email", "shop", "full_name", "phone", "email"),
            "description": "Vendors sign in at /vendor/login/ and manage only products belonging to their shop.",
        }),
        ("Access, Permissions & Publishing Controls", {
            "fields": ("status", *VENDOR_PERMISSION_FIELDS, "permissions_explicit"),
            "description": (
                "Control exact capabilities for this vendor account. 'Can view products' allows searching the store catalog (read-only) & viewing own products. "
                "'Can edit products' applies strictly to this vendor's own products (deleting products is never allowed). "
                "Enable 'Can create categories' ONLY if this vendor may propose new Categories & Subcategories (always enters Admin Pending Approval). "
                "Without 'Can publish directly', every new product/edit enters the Admin Approval Queue."
            ),
        }),
        ("Admin Notes & Audit", {
            "fields": ("notes", "last_login_display", "invited_at", "invite_accepted_at", "created_by", "created_at", "updated_at"),
        }),
    )

    def save_model(self, request, obj, form, change):
        if not change and not obj.created_by_id:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)
        if obj.user_id:
            should_be_active = obj.status == "active"
            update_fields = []
            if obj.user.is_active != should_be_active:
                obj.user.is_active = should_be_active
                update_fields.append("is_active")
            if obj.user.is_staff:
                obj.user.is_staff = False
                update_fields.append("is_staff")
            if obj.user.is_superuser:
                obj.user.is_superuser = False
                update_fields.append("is_superuser")
            if update_fields:
                obj.user.save(update_fields=update_fields)
            if not should_be_active:
                if obj.invite_token_jti:
                    obj.invite_token_jti = ""
                    obj.save(update_fields=["invite_token_jti", "updated_at"])
                revoke_user_sessions_and_tokens(obj.user)
            elif form is not None and form.cleaned_data.get("send_invitation_email"):
                token = create_portal_invitation_token("vendor", obj)
                setup_url = request.build_absolute_uri(reverse("vendors:setup_password", kwargs={"token": token}))
                ok, info = send_portal_invitation_email(
                    to_email=obj.email or obj.user.email,
                    recipient_name=obj.full_name,
                    portal_type="vendor",
                    setup_url=setup_url,
                    role_or_shop=obj.shop.name,
                )
                if ok:
                    self.message_user(request, f"Invitation email prepared/sent for {obj.full_name}.", level=messages.SUCCESS)
                else:
                    self.message_user(request, f"Vendor saved, but invitation email failed: {info}", level=messages.WARNING)

    @admin.display(description="Last Login")
    def last_login_display(self, obj):
        return obj.user.last_login if obj.user_id and obj.user.last_login else "Never"

    @admin.display(description="Status", ordering="status")
    def status_badge(self, obj):
        colors = {
            "active": ("#dcfce7", "#166534"),
            "suspended": ("#fef9c3", "#854d0e"),
            "deactivated": ("#fee2e2", "#991b1b"),
        }
        bg, fg = colors.get(obj.status, ("#f1f5f9", "#334155"))
        return format_html(
            '<span style="background:{};color:{};padding:3px 9px;border-radius:12px;font-size:11px;font-weight:700;">{}</span>',
            bg, fg, obj.get_status_display(),
        )

    @admin.display(description="Products")
    def products_count(self, obj):
        return obj.products.count()

    @admin.display(description="Permissions")
    def permissions_summary(self, obj):
        labels = [
            f.replace("can_", "").replace("_", " ").title()
            for f in VENDOR_PERMISSION_FIELDS
            if getattr(obj, f, False)
        ]
        if not labels:
            return format_html('<span style="color:#64748b;">None</span>')
        return format_html('<span style="font-size:11.5px;">{}</span>', ", ".join(labels))

    def _set_vendor_status(self, request, queryset, new_status: str, label: str):
        is_active = new_status == "active"
        for vendor in queryset.select_related("user"):
            vendor.status = new_status
            update_cols = ["status", "updated_at"]
            if not is_active and vendor.invite_token_jti:
                vendor.invite_token_jti = ""
                update_cols.append("invite_token_jti")
            vendor.save(update_fields=update_cols)
            vendor.user.is_active = is_active
            vendor.user.is_staff = False
            vendor.user.is_superuser = False
            vendor.user.save(update_fields=["is_active", "is_staff", "is_superuser"])
            if not is_active:
                revoke_user_sessions_and_tokens(vendor.user)
        self.message_user(request, f"Selected vendor accounts marked {label}.", level=messages.SUCCESS)

    @admin.action(description="Activate selected vendor accounts")
    def activate_vendors(self, request, queryset):
        self._set_vendor_status(request, queryset, "active", "Active")

    @admin.action(description="Suspend selected vendor accounts (revokes sessions & tokens)")
    def suspend_vendors(self, request, queryset):
        self._set_vendor_status(request, queryset, "suspended", "Suspended")

    @admin.action(description="Deactivate selected vendor accounts (revokes sessions & tokens)")
    def deactivate_vendors(self, request, queryset):
        self._set_vendor_status(request, queryset, "deactivated", "Deactivated")

    @admin.action(description="Send / resend setup invitation email")
    def send_vendor_invitations(self, request, queryset):
        sent = 0
        for vendor in queryset.select_related("user", "shop"):
            email = vendor.email or vendor.user.email
            if vendor.status != "active" or not email:
                continue
            token = create_portal_invitation_token("vendor", vendor)
            setup_url = request.build_absolute_uri(reverse("vendors:setup_password", kwargs={"token": token}))
            ok, _ = send_portal_invitation_email(
                to_email=email,
                recipient_name=vendor.full_name,
                portal_type="vendor",
                setup_url=setup_url,
                role_or_shop=vendor.shop.name,
            )
            if ok:
                sent += 1
        self.message_user(request, f"Processed setup invitation(s) for {sent} active vendor account(s).", level=messages.SUCCESS)
