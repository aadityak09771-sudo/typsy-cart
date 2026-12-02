from django import forms
from django.contrib import admin, messages
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils.html import format_html
from rest_framework.authtoken.models import Token

from .models import StaffProfile, PERMISSION_FIELDS

User = get_user_model()


class StaffProfileAdminForm(forms.ModelForm):
    username = forms.CharField(
        max_length=150,
        required=False,
        help_text="Login username for the Staff Portal (/staff/login/).",
    )
    password = forms.CharField(
        widget=forms.PasswordInput(render_value=False),
        required=False,
        help_text="Required on creation (min 8 chars). Leave blank on edit to keep existing password, or enter a new password to reset credentials.",
    )
    apply_role_preset = forms.BooleanField(
        required=False,
        initial=False,
        help_text="Check to overwrite individual permission flags below with the selected Role preset on save.",
    )

    class Meta:
        model = StaffProfile
        fields = [
            "full_name",
            "email",
            "phone",
            "role",
            "can_view_products",
            "can_add_products",
            "can_edit_products",
            "can_manage_inventory",
            "can_view_orders",
            "can_process_orders",
            "can_view_customer_support",
            "is_active",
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
            self.fields["apply_role_preset"].initial = True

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
        if not email:
            raise forms.ValidationError("Email address is required.")
        qs = User.objects.filter(email__iexact=email)
        if self.instance.pk and self.instance.user_id:
            qs = qs.exclude(pk=self.instance.user_id)
        if qs.exists():
            raise forms.ValidationError("Another account already uses this email address.")
        return email

    def clean_password(self):
        password = self.cleaned_data.get("password", "").strip()
        if not self.instance.pk and len(password) < 8:
            raise forms.ValidationError("Password must be at least 8 characters long.")
        if self.instance.pk and password and len(password) < 8:
            raise forms.ValidationError("New password must be at least 8 characters long.")
        return password

    def save(self, commit=True):
        profile = super().save(commit=False)
        username = self.cleaned_data.get("username", "").strip()
        password = self.cleaned_data.get("password", "").strip()
        email = self.cleaned_data.get("email", "").strip().lower()
        full_name = self.cleaned_data.get("full_name", "").strip()
        is_new_profile = not profile.pk
        apply_preset = bool(self.cleaned_data.get("apply_role_preset"))
        has_any_explicit_flag = any(bool(getattr(profile, field, False)) for field in PERMISSION_FIELDS)

        if profile.role != "custom" and (apply_preset or (is_new_profile and not has_any_explicit_flag)):
            profile.apply_role_defaults(profile.role)

        with transaction.atomic():
            if not profile.pk:
                user = User.objects.create_user(
                    username=username,
                    email=email,
                    password=password,
                )
            else:
                user = profile.user
                if username:
                    user.username = username
                user.email = email
                if password:
                    user.set_password(password)

            if full_name:
                parts = full_name.split(None, 1)
                user.first_name = parts[0]
                user.last_name = parts[1] if len(parts) > 1 else ""

            # Strict privilege isolation: staff never get Django Admin or superuser rights
            user.is_staff = False
            user.is_superuser = False
            user.is_active = bool(profile.is_active)
            user.save()

            if not profile.is_active:
                Token.objects.filter(user=user).delete()

            profile.user = user
            if commit:
                profile.save()

        return profile


@admin.register(StaffProfile)
class StaffProfileAdmin(admin.ModelAdmin):
    form = StaffProfileAdminForm
    list_display = (
        "staff_id",
        "full_name",
        "username_display",
        "email",
        "role",
        "permissions_summary",
        "is_active",
        "created_at",
    )
    list_filter = ("role", "is_active", "can_view_products", "can_view_orders", "can_manage_inventory")
    search_fields = ("full_name", "email", "user__username", "phone")
    list_editable = ("is_active",)
    readonly_fields = ("created_by", "created_at", "updated_at")
    actions = ("activate_staff_accounts", "deactivate_staff_accounts")
    list_per_page = 25

    fieldsets = (
        ("Credentials & Identity", {
            "fields": ("username", "password", "full_name", "email", "phone", "is_active"),
            "description": "Staff users log in at /staff/login/ and never receive Django Admin or superuser access.",
        }),
        ("Role & Granular Permissions", {
            "fields": ("role", "apply_role_preset", *PERMISSION_FIELDS),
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
            should_be_active = bool(obj.is_active)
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

    @admin.display(description="Username")
    def username_display(self, obj):
        return obj.user.username

    @admin.display(description="Assigned Permissions")
    def permissions_summary(self, obj):
        labels = [
            f.replace("can_", "").replace("_", " ").title()
            for f in PERMISSION_FIELDS
            if getattr(obj, f, False)
        ]
        if not labels:
            return format_html('<span style="color:#64748b;">None</span>')
        return format_html('<span style="font-size:12px;">{}</span>', ", ".join(labels))

    @admin.action(description="Activate selected staff accounts")
    def activate_staff_accounts(self, request, queryset):
        for profile in queryset.select_related("user"):
            profile.is_active = True
            profile.save(update_fields=["is_active", "updated_at"])
            profile.user.is_active = True
            profile.user.is_staff = False
            profile.user.is_superuser = False
            profile.user.save(update_fields=["is_active", "is_staff", "is_superuser"])
        self.message_user(request, "Selected staff accounts activated.", level=messages.SUCCESS)

    @admin.action(description="Deactivate selected staff accounts (revokes access)")
    def deactivate_staff_accounts(self, request, queryset):
        for profile in queryset.select_related("user"):
            profile.is_active = False
            profile.save(update_fields=["is_active", "updated_at"])
            profile.user.is_active = False
            profile.user.save(update_fields=["is_active"])
            Token.objects.filter(user=profile.user).delete()
        self.message_user(request, "Selected staff accounts deactivated and tokens revoked.", level=messages.WARNING)
