
from django.conf import settings
from django.db import models
from django.utils import timezone
from django.contrib.auth.hashers import make_password, check_password
from django.contrib.auth.models import User


class PushDevice(models.Model):
    PLATFORM_CHOICES = [
        ("android", "Android"),
        ("ios", "iOS"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="push_devices",
    )

    expo_push_token = models.CharField(
        max_length=255,
        unique=True,
    )

    platform = models.CharField(
        max_length=10,
        choices=PLATFORM_CHOICES,
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user.username} - {self.platform}"


class EmailOTP(models.Model):
    PURPOSE_CHOICES = [
        ("customer_login", "Customer Login"),
        ("delivery_login", "Delivery Partner Login"),
        ("forgot_password", "Forgot Password"),
        ("admin_mfa", "Admin MFA Verification"),
        ("account_deletion", "Account Deletion Verification"),
    ]

    email = models.EmailField(db_index=True)
    otp_hash = models.CharField(max_length=128)
    purpose = models.CharField(max_length=32, choices=PURPOSE_CHOICES, db_index=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    max_attempts = models.PositiveSmallIntegerField(default=5)
    is_used = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    expires_at = models.DateTimeField(db_index=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["email", "purpose", "is_used"]),
        ]

    def __str__(self):
        status = "Used" if self.is_used else ("Expired" if timezone.now() > self.expires_at else "Active")
        return f"{self.email} [{self.purpose}] ({status})"

    def set_otp(self, raw_otp: str):
        self.otp_hash = make_password(str(raw_otp).strip(), hasher="pbkdf2_sha256")

    def verify_otp(self, raw_otp: str):
        if self.is_used:
            return False, "This verification code has already been used. Please request a new code."

        if timezone.now() > self.expires_at:
            return False, "This verification code has expired. Please request a new code."

        if self.attempts >= self.max_attempts:
            self.is_used = True
            self.save(update_fields=["is_used"])
            return False, "Maximum verification attempts exceeded. Please request a new code."

        clean_otp = str(raw_otp or "").strip()
        if check_password(clean_otp, self.otp_hash):
            self.is_used = True
            self.save(update_fields=["is_used"])
            return True, "Verification successful."

        self.attempts += 1
        if self.attempts >= self.max_attempts:
            self.is_used = True
            self.save(update_fields=["attempts", "is_used"])
            return False, "Invalid verification code. Maximum attempts reached. Please request a new code."

        self.save(update_fields=["attempts"])
        remaining = self.max_attempts - self.attempts
        return False, f"Invalid verification code. {remaining} attempt{'s' if remaining != 1 else ''} remaining."


class Customer(User):
    class Meta:
        proxy = True
        verbose_name = "Customer"
        verbose_name_plural = "Customers"


class AdminMFASettings(models.Model):
    """
    Backward-compatible Multi-Factor Authentication state for Django Admin / Superuser accounts.
    Existing superusers are never deleted, renamed, or locked out during rollout.
    """

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="admin_mfa",
    )
    is_enabled = models.BooleanField(default=False)
    totp_secret = models.CharField(max_length=64, blank=True, default="")
    backup_codes_hashes = models.JSONField(default=list, blank=True)
    enrolled_at = models.DateTimeField(null=True, blank=True)
    last_verified_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Admin MFA Setting"
        verbose_name_plural = "Admin MFA Settings"

    def __str__(self):
        state = "Enabled" if self.is_enabled else "Disabled"
        return f"Admin MFA ({self.user.username}): {state}"


class WishlistItem(models.Model):
    """Saved customer wishlist items strictly isolated per authenticated user."""
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="wishlist_items",
    )
    product = models.ForeignKey(
        "products.Product",
        on_delete=models.CASCADE,
        related_name="wishlisted_by",
    )
    variant = models.ForeignKey(
        "products.ProductVariant",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="wishlisted_by",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        unique_together = [["user", "product"]]
        indexes = [
            models.Index(fields=["user", "-created_at"]),
        ]
        verbose_name = "Wishlist Item"
        verbose_name_plural = "Wishlist Items"

    def __str__(self):
        return f"{self.user.username} -> {self.product.name}"


def validate_lat_lng_pair(raw_lat, raw_lng):
    """
    Validate an optional latitude/longitude pair.
    Returns `(lat_decimal, lng_decimal)` or `(None, None)`. Raises ValidationError on invalid ranges or partial pairs.
    """
    from decimal import Decimal, InvalidOperation
    from django.core.exceptions import ValidationError

    has_lat = raw_lat not in (None, "")
    has_lng = raw_lng not in (None, "")
    if not has_lat and not has_lng:
        return None, None
    if has_lat != has_lng:
        raise ValidationError("Both latitude and longitude must be provided together.")
    try:
        lat = Decimal(str(raw_lat)).quantize(Decimal("0.000001"))
        lng = Decimal(str(raw_lng)).quantize(Decimal("0.000001"))
    except (InvalidOperation, ValueError, TypeError):
        raise ValidationError("Invalid map coordinates format.")
    if lat < Decimal("-90") or lat > Decimal("90") or lng < Decimal("-180") or lng > Decimal("180"):
        raise ValidationError("Coordinates are out of valid latitude/longitude bounds.")
    return lat, lng


class CustomerAddress(models.Model):
    """Saved delivery address & optional validated pin coordinates strictly owned by a customer."""

    LABEL_CHOICES = [
        ("Home", "Home"),
        ("Work", "Work"),
        ("House", "House"),
        ("Office", "Office"),
        ("Other", "Other"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="saved_addresses",
    )
    label = models.CharField(max_length=40, choices=LABEL_CHOICES, default="Home")
    full_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=15)
    house_flat_number = models.CharField(max_length=100, blank=True, default="")
    floor_number = models.CharField(max_length=50, blank=True, default="")
    building_street = models.CharField(max_length=200, blank=True, default="")
    area_locality = models.CharField(max_length=150, blank=True, default="")
    address_line = models.TextField()
    landmark = models.CharField(max_length=150, blank=True, default="")
    delivery_instructions = models.CharField(max_length=255, blank=True, default="")
    city = models.CharField(max_length=100, default="Kanpur")
    state = models.CharField(max_length=100, default="Uttar Pradesh")
    pincode = models.CharField(max_length=10)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    is_default = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-is_default", "-updated_at"]
        indexes = [
            models.Index(fields=["user", "is_default"]),
        ]
        verbose_name = "Customer Address"
        verbose_name_plural = "Customer Addresses"

    def __str__(self):
        return f"{self.label}: {self.full_name}, {self.city} - {self.pincode}"

    def clean(self):
        lat, lng = validate_lat_lng_pair(self.latitude, self.longitude)
        self.latitude = lat
        self.longitude = lng

    @property
    def short_display(self) -> str:
        return f"{self.city}, {self.pincode}"


class AccountDeletionRequest(models.Model):
    """
    Privacy-preserving audit record for OTP-verified Google Play account deletion requests.
    Stores only non-reversible SHA-256 email digest and last 4 phone digits (never raw PII).
    """

    STATUS_CHOICES = [
        ("pending_verification", "Pending OTP Verification"),
        ("completed", "Completed"),
        ("blocked", "Blocked"),
        ("cancelled", "Cancelled"),
    ]

    reference_code = models.CharField(max_length=32, unique=True, db_index=True)
    email_sha256 = models.CharField(max_length=64, db_index=True)
    phone_last4 = models.CharField(max_length=4, blank=True, default="")
    reason = models.CharField(max_length=120, blank=True, default="")
    status = models.CharField(
        max_length=32,
        choices=STATUS_CHOICES,
        default="pending_verification",
        db_index=True,
    )
    summary = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    requested_at = models.DateTimeField(auto_now_add=True, db_index=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-requested_at"]
        verbose_name = "Account Deletion Request"
        verbose_name_plural = "Account Deletion Requests"

    def __str__(self):
        return f"{self.reference_code} [{self.status}]"


