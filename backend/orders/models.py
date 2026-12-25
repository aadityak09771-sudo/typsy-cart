
from decimal import Decimal
from django.conf import settings
from django.db import models
from django.utils import timezone
from products.models import Product, Category


class Cart(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="cart",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Cart - {self.user}"


class CartItem(models.Model):
    cart = models.ForeignKey(
        Cart,
        on_delete=models.CASCADE,
        related_name="items",
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
    )
    variant = models.ForeignKey(
        "products.ProductVariant",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="cart_items",
    )
    quantity = models.PositiveIntegerField(default=1)

    class Meta:
        unique_together = [["cart", "product", "variant"]]

    def __str__(self):
        title = f"{self.product.name} ({self.variant.get_title()})" if self.variant else self.product.name
        return f"{title} × {self.quantity}"

    @property
    def unit_price(self):
        if self.variant:
            return self.variant.price
        return self.product.price

    @property
    def subtotal(self):
        return self.unit_price * self.quantity

    @property
    def image_url(self):
        if self.variant:
            return self.variant.get_image_url()
        return self.product.get_image_url()


class Order(models.Model):
    STATUS_CHOICES = [
        ("Pending", "Pending"),
        ("Confirmed", "Confirmed"),
        ("Processing", "Processing"),
        ("Packed", "Packed"),
        ("Assigned", "Assigned"),
        ("Accepted", "Accepted"),
        ("Picked Up", "Picked Up"),
        ("Out for Delivery", "Out for Delivery"),
        ("Delivered", "Delivered"),
        ("Delivery Failed", "Delivery Failed"),
        ("Cancelled", "Cancelled"),
    ]

    PAYMENT_CHOICES = [
        ("COD", "Cash on Delivery"),
        ("UPI", "UPI / Online Payment"),
        ("Pending", "Payment Pending"),
    ]

    # Logged-in customers ke liye user linked hoga.
    # Guest checkout ke liye user None ho sakta hai.
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="orders",
        null=True,
        blank=True,
    )

    full_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=15)
    address_label = models.CharField(max_length=40, blank=True, default="")
    house_flat_number = models.CharField(max_length=100, blank=True, default="")
    floor_number = models.CharField(max_length=50, blank=True, default="")
    building_street = models.CharField(max_length=200, blank=True, default="")
    area_locality = models.CharField(max_length=150, blank=True, default="")
    delivery_instructions = models.CharField(max_length=255, blank=True, default="")
    address = models.TextField()
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=100)
    pincode = models.CharField(max_length=10)

    item_total = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
        help_text="Server-verified items subtotal before discounts, tax, and rider tip",
    )
    tax_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
        help_text="GST / tax component if applicable",
    )
    delivery_fee = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
        help_text="Delivery charge in INR (currently free ₹0.00)",
    )
    rider_tip = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
        help_text="Optional customer tip for the delivery partner",
    )
    tip_recipient = models.ForeignKey(
        "delivery.DeliveryPartner",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="received_tips",
    )
    tip_released = models.BooleanField(default=False, db_index=True)
    tip_released_at = models.DateTimeField(null=True, blank=True)

    total_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
    )

    discount_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
        help_text="Discount applied to this order via coupon or promotion",
    )

    coupon = models.ForeignKey(
        "Coupon",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="orders",
    )
    idempotency_key = models.CharField(
        max_length=80,
        blank=True,
        default="",
        db_index=True,
        help_text="Client-supplied idempotency key to prevent duplicate order placement on double submit",
    )
    building_photo = models.FileField(
        upload_to="order_building_photos/",
        max_length=500,
        blank=True,
        null=True,
        help_text="Optional customer door/building photo (deleted automatically after delivery)",
    )
    building_photo_uploaded_at = models.DateTimeField(null=True, blank=True)
    building_photo_deleted_at = models.DateTimeField(null=True, blank=True)

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="Pending",
    )

    payment_method = models.CharField(
        max_length=10,
        choices=PAYMENT_CHOICES,
        default="COD",
    )
    payment_status = models.CharField(
        max_length=20,
        default="Pending",
        db_index=True,
    )
    razorpay_order_id = models.CharField(
        max_length=100,
        blank=True,
        default="",
        db_index=True,
    )
    razorpay_payment_id = models.CharField(
        max_length=100,
        blank=True,
        default="",
        db_index=True,
    )
    razorpay_signature = models.CharField(
        max_length=255,
        blank=True,
        default="",
    )
    delivery_address_ref = models.ForeignKey(
        "accounts.CustomerAddress",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="orders",
        help_text="Optional saved customer address used for this order",
    )
    delivery_latitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True,
        help_text="Validated delivery latitude when explicitly provided by customer",
    )
    delivery_longitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True,
        help_text="Validated delivery longitude when explicitly provided by customer",
    )

    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def has_valid_coordinates(self) -> bool:
        return self.delivery_latitude is not None and self.delivery_longitude is not None

    def get_google_maps_search_url(self) -> str:
        """
        Return the free Google Maps URL (no API key required) using exact validated
        order coordinates when available, or full delivery address otherwise.
        """
        from urllib.parse import quote_plus

        if self.has_valid_coordinates:
            return f"https://www.google.com/maps/search/?api=1&query={self.delivery_latitude},{self.delivery_longitude}"
        full_addr = ", ".join(p for p in [self.address, self.city, self.state, self.pincode] if p)
        return f"https://www.google.com/maps/search/?api=1&query={quote_plus(full_addr)}"

    def get_map_directions_url(self) -> str:
        """
        Return the free address-based Google Maps navigation URL without
        depending on OpenStreetMap tiles or paid APIs.
        """
        return self.get_google_maps_search_url()

    def get_google_maps_directions_url(self) -> str:
        """
        Return a URL-encoded Google Maps Directions URL (free universal link, no API key needed)
        preferring two-wheeler navigation to validated coordinates or full delivery address.
        """
        from urllib.parse import quote_plus

        if self.has_valid_coordinates:
            dest = f"{self.delivery_latitude},{self.delivery_longitude}"
        else:
            dest = quote_plus(", ".join(p for p in [self.address, self.city, self.state, self.pincode] if p))
        return f"https://www.google.com/maps/dir/?api=1&destination={dest}&travelmode=two-wheeler"

    def __str__(self):
        customer = self.full_name or (
            str(self.user) if self.user else "Guest"
        )
        return f"Order #{self.id} - {customer}"

    @property
    def step_info(self):
        """
        Calculates the 6-step progress lifecycle for the order.
        Returns:
            - step_num (1..6)
            - total_steps (6)
            - remaining (5..0)
            - status_label
            - next_step_label
            - percent (5% to 100%)
            - is_delivered (bool)
            - is_cancelled (bool)
            - steps (list of dicts with step name, icon, desc, state)
        """
        current_status = self.status
        try:
            if hasattr(self, "delivery_assignment") and self.delivery_assignment:
                assign_status = self.delivery_assignment.status
                if assign_status == "Delivered":
                    current_status = "Delivered"
                elif assign_status == "Out for Delivery":
                    current_status = "Out for Delivery"
                elif assign_status == "Picked Up":
                    current_status = "Picked Up"
                elif assign_status in ("Assigned", "Accepted") and current_status not in (
                    "Picked Up", "Out for Delivery", "Delivered"
                ):
                    current_status = "Assigned"
        except Exception:
            pass

        if current_status == "Cancelled":
            return {
                "step_num": 0,
                "total_steps": 6,
                "remaining": 0,
                "status_label": "Order Cancelled",
                "next_step_label": "None",
                "percent": 0,
                "is_cancelled": True,
                "is_delivered": False,
                "steps": [],
            }

        if current_status == "Delivered":
            step_num = 6
            status_label = "Delivered at Doorstep"
            next_step_label = "Order Completed"
            percent = 100
        elif current_status == "Out for Delivery":
            step_num = 5
            status_label = "Out for Delivery (On The Way)"
            next_step_label = "Doorstep Handover"
            percent = 83
        elif current_status in ("Assigned", "Accepted", "Picked Up"):
            step_num = 4
            status_label = "Picked Up — Rider On Standby" if current_status == "Picked Up" else "Rider Assigned"
            next_step_label = "Out for Delivery"
            percent = 66
        elif current_status in ("Processing", "Packed"):
            step_num = 3
            status_label = "Preparing & Packing Order"
            next_step_label = "Rider Assignment"
            percent = 50
        elif current_status == "Confirmed":
            step_num = 2
            status_label = "Store Confirmed"
            next_step_label = "Preparing Your Order"
            percent = 33
        else:  # Pending or newly placed
            step_num = 1
            status_label = "Order Received"
            next_step_label = "Waiting for Store Confirmation"
            percent = 15

        remaining = max(0, 6 - step_num)

        step_definitions = [
            {"num": 1, "name": "Order Received", "desc": "Order received by TipsyCart store", "icon": "🛍️"},
            {"num": 2, "name": "Store Confirmed", "desc": "Store confirmed your order", "icon": "📋"},
            {"num": 3, "name": "Preparing", "desc": "Packing your items with care", "icon": "📦"},
            {"num": 4, "name": "Rider Assigned", "desc": "Assigned to a delivery partner", "icon": "🛵"},
            {"num": 5, "name": "Out for Delivery", "desc": "Rider is on the way to your address", "icon": "🚚"},
            {"num": 6, "name": "Delivered", "desc": "Safely delivered at your doorstep", "icon": "🎉"},
        ]

        steps = []
        for s in step_definitions:
            if s["num"] < step_num:
                state = "completed"
            elif s["num"] == step_num:
                state = "active" if step_num < 6 else "completed"
            else:
                state = "pending"
            steps.append({**s, "state": state})

        return {
            "step_num": step_num,
            "total_steps": 6,
            "remaining": remaining,
            "status_label": status_label,
            "next_step_label": next_step_label,
            "percent": percent,
            "is_cancelled": False,
            "is_delivered": (step_num == 6),
            "steps": steps,
        }

    @property
    def eta_display(self):
        """Returns the dynamic ETA time and subtext based on live assignment status."""
        current_status = self.status
        try:
            if hasattr(self, "delivery_assignment") and self.delivery_assignment:
                assign_status = self.delivery_assignment.status
                if assign_status == "Delivered":
                    return {"time": "✅ Delivered", "sub": "Order delivered safely to your location"}
                elif assign_status == "Out for Delivery":
                    return {"time": "⚡ In 10 - 15 Mins", "sub": "Driver is on the way! Please keep your phone reachable"}
                elif assign_status == "Picked Up":
                    return {"time": "📦 In 15 - 25 Mins", "sub": "Parcel picked up from hub and in transit"}
                elif assign_status in ("Assigned", "Accepted"):
                    return {"time": "🚚 In 25 - 35 Mins", "sub": "Driver dispatched to store to collect your parcel"}
        except Exception:
            pass

        if current_status == "Delivered":
            return {"time": "✅ Delivered", "sub": "Order delivered safely to your location"}
        elif current_status == "Out for Delivery":
            return {"time": "⚡ In 10 - 15 Mins", "sub": "Driver is on the way! Please keep your phone reachable"}
        elif current_status == "Picked Up":
            return {"time": "📦 In 15 - 25 Mins", "sub": "Parcel picked up from hub and in transit"}
        elif current_status in ("Assigned", "Accepted"):
            return {"time": "🚚 In 25 - 35 Mins", "sub": "Driver dispatched to store to collect your parcel"}
        elif current_status in ("Confirmed", "Processing", "Packed", "Pending"):
            return {"time": "🕒 In 30 - 45 Mins", "sub": "Store is packing your everyday essentials"}
        elif current_status == "Cancelled":
            return {"time": "❌ Cancelled", "sub": "This order was cancelled"}
        return {"time": "🕒 Expected Today", "sub": "Processing your delivery"}


class OrderItem(models.Model):
    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name="items",
    )

    product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,
    )

    variant = models.ForeignKey(
        "products.ProductVariant",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="order_items",
    )

    variant_name = models.CharField(
        max_length=150,
        blank=True,
        default="",
        help_text="Selected variant details e.g. Colour: Black, Size: L",
    )

    variant_sku = models.CharField(
        max_length=100,
        blank=True,
        default="",
        help_text="Variant SKU",
    )

    product_name = models.CharField(max_length=200)

    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
    )

    quantity = models.PositiveIntegerField()

    @property
    def subtotal(self):
        return self.price * self.quantity

    @property
    def image_url(self):
        if self.variant:
            return self.variant.get_image_url()
        if self.product:
            if hasattr(self.product, "get_image_url"):
                return self.product.get_image_url()
            return getattr(self.product, "image_url", "")
        return ""

    def __str__(self):
        desc = f"{self.product_name} ({self.variant_name})" if self.variant_name else self.product_name
        return f"{desc} × {self.quantity}"


class Coupon(models.Model):
    DISCOUNT_TYPE_CHOICES = [
        ("percentage", "Percentage (%)"),
        ("fixed", "Fixed Amount (₹)"),
    ]

    code = models.CharField(
        max_length=50,
        unique=True,
        db_index=True,
        help_text="Coupon promo code (e.g. WELCOME10, TIPSY50)",
    )
    discount_type = models.CharField(
        max_length=20,
        choices=DISCOUNT_TYPE_CHOICES,
        default="percentage",
    )
    discount_value = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        help_text="Percentage discount (e.g. 10 for 10%) or fixed amount in ₹",
    )
    min_order_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
        help_text="Minimum cart order amount required to use this coupon",
    )
    max_discount_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Maximum discount cap in ₹ (useful for percentage coupons)",
    )
    usage_limit = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Total number of times this coupon can be redeemed across all users",
    )
    times_used = models.PositiveIntegerField(
        default=0,
        editable=False,
    )
    start_date = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Start date and time from when this coupon becomes active",
    )
    end_date = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Expiry date and time for this coupon",
    )
    first_order_only = models.BooleanField(
        default=False,
        help_text="Restrict coupon to authenticated customers with no prior qualifying orders",
    )
    per_user_limit = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Maximum active/successful redemptions allowed per authenticated customer",
    )
    exclude_discounted_items = models.BooleanField(
        default=False,
        help_text="Exclude products already discounted through Today's Deals or existing product discounts",
    )
    is_active = models.BooleanField(
        default=True,
        help_text="Enable or disable this coupon",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Discount Coupon"
        verbose_name_plural = "Discounts & Coupons"

    def __str__(self):
        desc = f"{self.discount_value}% OFF" if self.discount_type == "percentage" else f"₹{self.discount_value} OFF"
        return f"{self.code} ({desc})"

    def save(self, *args, **kwargs):
        if self.code:
            self.code = self.code.strip().upper()
        super().save(*args, **kwargs)

    def is_currently_available(self) -> tuple[bool, str]:
        """Check coupon active toggle, schedule window, and global usage limit."""
        now = timezone.now()
        if not self.is_active:
            return False, "This coupon is currently inactive."
        if self.start_date and now < self.start_date:
            return False, "This coupon promotion has not started yet."
        if self.end_date and now > self.end_date:
            return False, "This coupon has expired."
        if self.usage_limit is not None and self.times_used >= self.usage_limit:
            return False, "This coupon has reached its maximum usage limit."
        return True, "Coupon is active."

    def is_valid(self, order_amount: Decimal) -> tuple[bool, str]:
        ok, reason = self.is_currently_available()
        if not ok:
            return False, reason
        if order_amount < self.min_order_amount:
            return False, f"Minimum order amount of ₹{self.min_order_amount} required to use this coupon."
        return True, "Coupon is valid."

    def calculate_discount(self, order_amount: Decimal) -> Decimal:
        if order_amount <= 0:
            return Decimal("0.00")
        if self.discount_type == "percentage":
            pct = min(Decimal("100"), max(Decimal("0"), self.discount_value))
            discount = (order_amount * pct) / Decimal("100")
        else:
            discount = min(order_amount, self.discount_value)

        if self.max_discount_amount and discount > self.max_discount_amount:
            discount = self.max_discount_amount

        return max(Decimal("0.00"), round(discount, 2))


class CouponRedemption(models.Model):
    """
    Tracks per-customer coupon reservations and successful redemptions tied to an Order.
    Pending/active orders reserve eligibility (is_active=True); Delivered transitions
    status='redeemed'; Cancelled and Delivery Failed transition status='released' (is_active=False).
    """
    STATUS_CHOICES = [
        ("reserved", "Reserved (Order Active)"),
        ("redeemed", "Redeemed (Delivered)"),
        ("released", "Released (Cancelled / Delivery Failed)"),
    ]

    coupon = models.ForeignKey(
        Coupon,
        on_delete=models.CASCADE,
        related_name="redemptions",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="coupon_redemptions",
    )
    order = models.OneToOneField(
        Order,
        on_delete=models.CASCADE,
        related_name="coupon_redemption",
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="reserved",
        db_index=True,
    )
    is_active = models.BooleanField(
        default=True,
        db_index=True,
        help_text="True while reservation/redemption counts toward user and coupon limits",
    )
    enforce_single_per_user = models.BooleanField(
        default=False,
        db_index=True,
        help_text="Enforces database-level 1 active/successful redemption per (coupon, user)",
    )
    discount_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Coupon Redemption"
        verbose_name_plural = "Coupon Redemptions"
        indexes = [
            models.Index(fields=["coupon", "user", "is_active"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["coupon", "user"],
                condition=models.Q(is_active=True, enforce_single_per_user=True),
                name="uniq_active_single_use_coupon_redemption_per_user",
            ),
        ]

    def __str__(self):
        return f"{self.coupon.code} -> {self.user} (Order #{self.order_id}: {self.status})"


class PortalNotification(models.Model):
    """
    Database-backed in-app notification for Admin, Delivery Partners,
    Customers, and authorized Staff Portal accounts.
    Uses unique event_key for idempotency and prevents duplicate alerts.
    """

    ROLE_CHOICES = [
        ("admin", "Admin"),
        ("driver", "Driver"),
        ("customer", "Customer"),
        ("staff", "Staff"),
    ]

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="portal_notifications",
    )
    role = models.CharField(
        max_length=20,
        choices=ROLE_CHOICES,
        db_index=True,
    )
    event_type = models.CharField(max_length=50, db_index=True)
    event_key = models.CharField(max_length=140, unique=True)
    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="notifications",
    )
    title = models.CharField(max_length=140)
    message = models.TextField()
    action_url = models.CharField(max_length=255, blank=True, default="")
    metadata = models.JSONField(default=dict, blank=True)
    is_read = models.BooleanField(default=False, db_index=True)
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-id"]
        verbose_name = "Portal Notification"
        verbose_name_plural = "Portal Notifications"
        indexes = [
            models.Index(fields=["recipient", "role", "is_read", "id"]),
            models.Index(fields=["recipient", "role", "-created_at"]),
        ]

    def __str__(self):
        return f"[{self.role}] {self.recipient} - {self.title}"


class RazorpayPaymentIntent(models.Model):
    STATUS_CHOICES = [
        ("created", "Created"),
        ("paid", "Paid"),
        ("failed", "Failed"),
        ("expired", "Expired"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="razorpay_intents",
    )
    razorpay_order_id = models.CharField(max_length=100, unique=True, db_index=True)
    razorpay_payment_id = models.CharField(max_length=100, blank=True, default="")
    amount_paise = models.PositiveIntegerField()
    currency = models.CharField(max_length=10, default="INR")
    subtotal = models.DecimalField(max_digits=10, decimal_places=2)
    discount_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    coupon_code = models.CharField(max_length=50, blank=True, default="")
    delivery_payload = models.JSONField(default=dict)
    items_payload = models.JSONField(default=list)
    clear_user_cart = models.BooleanField(default=False)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="created", db_index=True)
    order = models.ForeignKey(
        Order,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="razorpay_intents",
    )
    error_message = models.CharField(max_length=255, blank=True, default="")
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-id"]
        verbose_name = "Razorpay Payment Intent"
        verbose_name_plural = "Razorpay Payment Intents"

    def __str__(self):
        return f"Intent {self.razorpay_order_id} ({self.status})"


class OrderBuildingPhotoUpload(models.Model):
    """
    Temporary staged door/building photo uploaded before checkout completion.
    Linked to an Order once placed and automatically purged after delivery or 24h expiry.
    """

    upload_token = models.CharField(max_length=64, unique=True, db_index=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="staged_building_photos",
    )
    session_key = models.CharField(max_length=64, blank=True, default="", db_index=True)
    file_path = models.CharField(max_length=500)
    original_name = models.CharField(max_length=255, blank=True, default="")
    content_type = models.CharField(max_length=64, default="image/jpeg")
    size_bytes = models.PositiveIntegerField(default=0)
    attached_order = models.ForeignKey(
        Order,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="photo_upload_records",
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    expires_at = models.DateTimeField(db_index=True)
    deleted_at = models.DateTimeField(null=True, blank=True, db_index=True)

    class Meta:
        ordering = ["-id"]
        verbose_name = "Order Building Photo Upload"
        verbose_name_plural = "Order Building Photo Uploads"

    def __str__(self):
        return f"PhotoUpload {self.upload_token[:8]} -> Order #{self.attached_order_id or 'staged'}"
