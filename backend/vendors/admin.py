from django import forms
from django.contrib import admin, messages
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils.html import format_html
from rest_framework.authtoken.models import Token

from .models import Shop, VendorProfile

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
        help_text="Required on creation (min 8 chars). Leave blank on edit to keep existing password, or enter new password to reset.",
    )

    class Meta:
        model = VendorProfile
        fields = [
            "shop",
            "full_name",
            "phone",
            "email",
            "status",
            "can_publish_directly",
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
            self.fields["password"].required = True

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
        if not self.instance.pk and len(password) < 8:
            raise forms.ValidationError("Password must be at least 8 characters long.")
        if self.instance.pk and password and len(password) < 8:
            raise forms.ValidationError("New password must be at least 8 characters long.")
        return password

    def save(self, commit=True):
        vendor = super().save(commit=False)
        username = self.cleaned_data.get("username", "").strip()
        password = self.cleaned_data.get("password", "").strip()
        email = self.cleaned_data.get("email", "").strip().lower()
        full_name = self.cleaned_data.get("full_name", "").strip()

        with transaction.atomic():
            if not vendor.pk:
                user = User.objects.create_user(
                    username=username,
                    email=email,
                    password=password,
                )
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
                Token.objects.filter(user=user).delete()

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
        "can_publish_directly",
        "products_count",
        "created_at",
    )
    list_filter = ("status", "can_publish_directly", "shop", "created_at")
    search_fields = ("full_name", "phone", "email", "user__username", "shop__name")
    readonly_fields = ("created_by", "created_at", "updated_at")
    actions = ("activate_vendors", "suspend_vendors", "deactivate_vendors")
    list_per_page = 25

    fieldsets = (
        ("Credentials & Shop Link", {
            "fields": ("username", "password", "shop", "full_name", "phone", "email"),
            "description": "Vendors sign in at /vendor/login/ and manage only products belonging to their shop.",
        }),
        ("Access & Publishing Controls", {
            "fields": ("status", "can_publish_directly"),
        }),
        ("Admin Notes & Audit", {
            "fields": ("notes", "created_by", "created_at", "updated_at"),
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
                Token.objects.filter(user=obj.user).delete()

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

    def _set_vendor_status(self, request, queryset, new_status: str, label: str):
        is_active = new_status == "active"
        for vendor in queryset.select_related("user"):
            vendor.status = new_status
            vendor.save(update_fields=["status", "updated_at"])
            vendor.user.is_active = is_active
            vendor.user.is_staff = False
            vendor.user.is_superuser = False
            vendor.user.save(update_fields=["is_active", "is_staff", "is_superuser"])
            if not is_active:
                Token.objects.filter(user=vendor.user).delete()
        self.message_user(request, f"Selected vendor accounts marked {label}.", level=messages.SUCCESS)

    @admin.action(description="Activate selected vendor accounts")
    def activate_vendors(self, request, queryset):
        self._set_vendor_status(request, queryset, "active", "Active")

    @admin.action(description="Suspend selected vendor accounts")
    def suspend_vendors(self, request, queryset):
        self._set_vendor_status(request, queryset, "suspended", "Suspended")

    @admin.action(description="Deactivate selected vendor accounts (revokes access)")
    def deactivate_vendors(self, request, queryset):
        self._set_vendor_status(request, queryset, "deactivated", "Deactivated")
