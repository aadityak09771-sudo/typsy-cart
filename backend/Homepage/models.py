from decimal import Decimal
from django.db import models
from django.utils import timezone


class StoreSetting(models.Model):
    store_name = models.CharField(max_length=150, default="TipsyCart")
    tagline = models.CharField(max_length=200, default="Care • Comfort • Confidence")
    contact_email = models.EmailField(default="support@tipsycart.in")
    contact_phone = models.CharField(max_length=20, default="+91 91518 55005")
    store_address = models.TextField(default="Kanpur, Uttar Pradesh, India - 208001")
    instagram_url = models.URLField(blank=True, default="https://www.instagram.com/tipsycart7/")
    facebook_url = models.URLField(blank=True, default="")
    delivery_fee = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("0.00"), help_text="Flat delivery fee in INR")
    free_delivery_threshold = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("89.00"), help_text="Cart total above which delivery is free")
    is_store_open = models.BooleanField(default=True, help_text="Toggle store accepting orders")
    operating_hours = models.CharField(max_length=100, default="7:00 AM - 11:00 PM")
    announcement_text = models.CharField(max_length=255, blank=True, default="⚡ Fast 30-45 min delivery in Kanpur • Order your everyday essentials now!")
    updated_at = models.DateTimeField(auto_now=True)

    # Today's Deals Admin Controls
    DEALS_TIMER_MODES = [
        ("daily_midnight", "Daily Midnight Reset (24-Hour Cycle)"),
        ("fixed_datetime", "Fixed End Date & Time (Custom Offer Deadline)"),
    ]
    deals_title = models.CharField(
        max_length=100,
        default="Today's Deals",
        help_text="Heading shown on the homepage for deals section"
    )
    deals_timer_mode = models.CharField(
        max_length=30,
        choices=DEALS_TIMER_MODES,
        default="daily_midnight",
        help_text="Choose how the countdown timer operates on the homepage"
    )
    deals_end_datetime = models.DateTimeField(
        blank=True,
        null=True,
        help_text="Custom deal expiry date & time (used when Fixed End Date & Time is selected)"
    )

    # Dedicated Mobile Welcome Card & Section Controls (independent of desktop hero banner)
    mobile_welcome_badge = models.CharField(max_length=80, blank=True, default="KANPUR'S HYPERLOCAL STORE")
    mobile_welcome_title = models.CharField(max_length=120, default="Welcome to TipsyCart")
    mobile_welcome_subtitle = models.CharField(max_length=240, default="Everything you need delivered with ease.")
    mobile_welcome_cta_text = models.CharField(max_length=50, blank=True, default="Shop Now")
    mobile_welcome_cta_link = models.CharField(max_length=200, blank=True, default="/categories/")
    mobile_welcome_image = models.ImageField(upload_to="banners/mobile_welcome/", max_length=500, blank=True, null=True)
    mobile_welcome_image_url = models.CharField(max_length=500, blank=True, default="")
    mobile_welcome_bg_color = models.CharField(max_length=32, default="#0F2544")
    mobile_welcome_accent_color = models.CharField(max_length=32, default="#F59E0B")

    show_mobile_welcome_card = models.BooleanField(default=True)
    show_mobile_shop_by_category = models.BooleanField(default=True)
    show_mobile_todays_deals = models.BooleanField(default=True)
    show_mobile_promo_cards = models.BooleanField(default=True)
    show_mobile_all_categories = models.BooleanField(default=True)
    show_mobile_explore_categories = models.BooleanField(default=True)
    show_mobile_category_sections = models.BooleanField(default=True)
    mobile_section_order = models.CharField(
        max_length=255,
        default="welcome,shop_by_category,todays_deals,promo_cards,all_categories,explore_categories,category_sections",
        help_text="Comma-separated section keys controlling mobile homepage order.",
    )

    def get_mobile_welcome_image_url(self):
        if self.mobile_welcome_image:
            try:
                return self.mobile_welcome_image.url
            except Exception:
                pass
        return (self.mobile_welcome_image_url or "").strip()

    class Meta:
        verbose_name = "Store Settings"
        verbose_name_plural = "Store Settings"

    def __str__(self):
        return f"{self.store_name} Settings ({'Open' if self.is_store_open else 'Closed'})"

    @classmethod
    def get_settings(cls):
        setting = cls.objects.first()
        if not setting:
            setting = cls.objects.create(free_delivery_threshold=Decimal("89.00"))
        elif setting.free_delivery_threshold == Decimal("299.00") or float(setting.free_delivery_threshold) >= 299:
            setting.free_delivery_threshold = Decimal("89.00")
            setting.save(update_fields=["free_delivery_threshold"])
        return setting

    def is_deals_expired(self, now=None) -> bool:
        """Return True when Today's Deals uses fixed_datetime mode and its deadline has passed."""
        if self.deals_timer_mode == "fixed_datetime" and self.deals_end_datetime:
            ref = now or timezone.now()
            return ref >= self.deals_end_datetime
        return False


class HeroBanner(models.Model):
    title = models.CharField(max_length=200, default="Everything You Need in One Place")
    title_highlight = models.CharField(
        max_length=100,
        blank=True,
        default="in One Place",
        help_text="Optional phrase inside Title highlighted in brand pink",
    )
    subtitle = models.CharField(
        max_length=300,
        blank=True,
        default="Groceries, fresh produce, daily essentials, beauty, personal care and more — delivered in Kanpur.",
    )
    badge_text = models.CharField(max_length=100, blank=True, default="KANPUR'S ONLINE E-COMMERCE STORE")
    image = models.ImageField(upload_to="banners/", max_length=500, blank=True, null=True, help_text="Upload custom desktop banner image")
    image_url = models.CharField(max_length=500, blank=True, default="/static/home/images/shop-banner-desktop.png")
    button_text = models.CharField(max_length=50, default="Explore All Categories")
    button_link = models.CharField(max_length=200, default="/categories/")

    # Independent Mobile Hero Configuration
    mobile_badge_text = models.CharField(
        max_length=100,
        blank=True,
        default="",
        help_text="Optional mobile badge override (leaves desktop badge if blank)",
    )
    mobile_title = models.CharField(
        max_length=200,
        blank=True,
        default="",
        help_text="Optional mobile heading override (uses desktop title if blank)",
    )
    mobile_subtitle = models.CharField(
        max_length=300,
        blank=True,
        default="",
        help_text="Optional mobile description override (uses desktop subtitle if blank)",
    )
    mobile_button_text = models.CharField(
        max_length=50,
        blank=True,
        default="",
        help_text="Optional mobile CTA button override (uses desktop button text if blank)",
    )
    mobile_button_link = models.CharField(
        max_length=200,
        blank=True,
        default="",
        help_text="Optional mobile CTA URL override (uses desktop button link if blank)",
    )
    mobile_image = models.ImageField(
        upload_to="banners/mobile/",
        max_length=500,
        blank=True,
        null=True,
        help_text="Upload separate mobile hero image (stored independently from desktop and categories)",
    )
    mobile_image_url = models.CharField(
        max_length=500,
        blank=True,
        default="/static/home/images/home-hero-mobile.png",
        help_text="Or paste external direct image URL for mobile hero",
    )

    show_on_desktop = models.BooleanField(default=True, help_text="Display this hero banner on Desktop")
    show_on_mobile = models.BooleanField(default=True, help_text="Display this hero banner on Mobile")
    display_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["display_order", "-created_at"]
        verbose_name = "Homepage Banner"
        verbose_name_plural = "Homepage Banners"

    def __str__(self):
        return f"Banner #{self.id}: {self.title[:50]}"

    def save(self, *args, **kwargs):
        if self.image and self.image_url and self.image_url.startswith("/media/"):
            self.image_url = ""
        if self.mobile_image and self.mobile_image_url and self.mobile_image_url.startswith("/media/"):
            self.mobile_image_url = ""
        super().save(*args, **kwargs)

    def get_image_url(self):
        if self.image:
            try:
                return self.image.url
            except Exception:
                pass
        return self.image_url or "/static/home/images/shop-banner-desktop.png"

    def get_mobile_image_url(self):
        if self.mobile_image:
            try:
                return self.mobile_image.url
            except Exception:
                pass
        return (self.mobile_image_url or "").strip() or "/static/home/images/home-hero-mobile.png"


class HeroPromoCard(models.Model):
    """
    Admin-managed promotional cards for the Desktop Hero right-hand carousel
    and the compact Mobile horizontal swipeable strip below the Mobile Hero banner.
    Hero images are stored independently from Category thumbnails.
    """
    THEME_CHOICES = [
        ("mint", "Fresh Mint Green"),
        ("pink", "Blush Pink"),
        ("blue", "Cool Sky Blue"),
        ("amber", "Warm Cream & Amber"),
    ]
    BADGE_TONE_CHOICES = [
        ("green", "Green Pill"),
        ("pink", "Deep Pink Pill"),
        ("blue", "Royal Blue Pill"),
        ("orange", "Bright Orange Pill"),
        ("amber", "Amber Pill"),
    ]

    title = models.CharField(
        max_length=80,
        help_text="Custom promotional card title (e.g. Fruits & Vegetables, Up to 40% OFF, New Arrivals)",
    )
    short_description = models.CharField(
        max_length=120,
        blank=True,
        default="",
        help_text="Short 2-6 word description shown below the card title",
    )
    badge_text = models.CharField(
        max_length=40,
        blank=True,
        default="",
        help_text="Promotional badge label at top of card (e.g. Fresh & Healthy, Up to 40% OFF)",
    )
    badge_tone = models.CharField(
        max_length=20,
        choices=BADGE_TONE_CHOICES,
        default="pink",
        help_text="Color of the promotional badge pill",
    )
    theme = models.CharField(
        max_length=20,
        choices=THEME_CHOICES,
        default="pink",
        help_text="Pastel background theme of the card",
    )
    category = models.ForeignKey(
        "products.Category",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="hero_promo_cards",
        help_text="Optional linked category (used only for navigation URL if Custom URL is empty; never reuses category thumbnail)",
    )
    cta_text = models.CharField(
        max_length=40,
        blank=True,
        default="→",
        help_text="CTA text or arrow shown on the card",
    )
    target_url = models.CharField(
        max_length=255,
        blank=True,
        default="",
        help_text="Destination URL (leave blank to link to selected Category or /shop/)",
    )
    image = models.ImageField(
        upload_to="hero_cards/",
        max_length=500,
        blank=True,
        null=True,
        help_text="Independent hero card image upload (stored separately from Category images)",
    )
    image_url = models.CharField(
        max_length=500,
        blank=True,
        default="",
        help_text="Or external direct hero image URL (Cloudinary/static)",
    )
    mobile_image = models.ImageField(
        upload_to="hero_cards/mobile/",
        max_length=500,
        blank=True,
        null=True,
        help_text="Optional separate compact image for Mobile promo strip (uses desktop hero image if blank)",
    )
    mobile_image_url = models.CharField(
        max_length=500,
        blank=True,
        default="",
        help_text="Or optional external direct image URL for Mobile promo strip",
    )
    show_on_desktop = models.BooleanField(default=True, db_index=True, help_text="Show in Desktop Hero Carousel")
    show_on_mobile = models.BooleanField(default=True, db_index=True, help_text="Show in Mobile Promo Strip")
    display_order = models.PositiveIntegerField(default=0, db_index=True)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["display_order", "id"]
        verbose_name = "Hero & Promo Card"
        verbose_name_plural = "Hero & Promo Cards"

    def __str__(self):
        return f"{self.title} ({self.badge_text or 'Hero Card'})"

    def save(self, *args, **kwargs):
        if self.image and self.image_url and self.image_url.startswith("/media/"):
            self.image_url = ""
        if self.mobile_image and self.mobile_image_url and self.mobile_image_url.startswith("/media/"):
            self.mobile_image_url = ""
        super().save(*args, **kwargs)

    def get_hero_image_url(self) -> str:
        """Return ONLY independently uploaded/configured hero card image; never fall back to Category image."""
        if self.image:
            try:
                return self.image.url
            except Exception:
                pass
        return (self.image_url or "").strip()

    def get_mobile_image_url(self) -> str:
        """Return mobile-specific hero promo image if set, else the hero card image (never Category image)."""
        if self.mobile_image:
            try:
                return self.mobile_image.url
            except Exception:
                pass
        if (self.mobile_image_url or "").strip():
            return self.mobile_image_url.strip()
        return self.get_hero_image_url()

    def get_target_url(self) -> str:
        if self.target_url and self.target_url.strip():
            return self.target_url.strip()
        if self.category and getattr(self.category, "slug", ""):
            return f"/shop/?category={self.category.slug.lower()}"
        return "/shop/"


class FAQItem(models.Model):
    CATEGORY_CHOICES = [
        ("General", "General"),
        ("Ordering & Delivery", "Ordering & Delivery"),
        ("Payments", "Payments"),
        ("Returns & Refunds", "Returns & Refunds"),
        ("Account & Security", "Account & Security"),
    ]

    question = models.CharField(max_length=300)
    answer = models.TextField()
    category = models.CharField(max_length=100, choices=CATEGORY_CHOICES, default="General")
    display_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["category", "display_order", "id"]
        verbose_name = "FAQ Item"
        verbose_name_plural = "FAQ Items"

    def __str__(self):
        return f"[{self.category}] {self.question[:60]}"


class DayWiseOffer(models.Model):
    """
    Admin-managed Monday-Sunday promotional schedule extending Today's Deals
    without hardcoding discount values or altering product selling prices/inventory.
    """
    DAY_CHOICES = [
        (0, "Mon — Monday"),
        (1, "Tue — Tuesday"),
        (2, "Wed — Wednesday"),
        (3, "Thu — Thursday"),
        (4, "Fri — Friday"),
        (5, "Sat — Saturday"),
        (6, "Sun — Sunday"),
    ]
    SHORT_DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
    DAY_THEMES = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")

    day_of_week = models.PositiveSmallIntegerField(
        choices=DAY_CHOICES,
        db_index=True,
        help_text="Weekday on which this promotional theme is highlighted",
    )
    title = models.CharField(
        max_length=100,
        help_text="Card heading (e.g. Fresh Monday, Grocery Deals, Beauty Wednesday)",
    )
    subtitle = models.CharField(
        max_length=140,
        blank=True,
        help_text="Short subheading (e.g. Fruits & Veg Deals, Household Must-Haves)",
    )
    badge_text = models.CharField(
        max_length=50,
        blank=True,
        help_text="Optional short promotional badge label configured by Admin",
    )
    category = models.ForeignKey(
        "products.Category",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="daywise_offers",
        help_text="Optional category linked to this weekday offer",
    )
    featured_products = models.ManyToManyField(
        "products.Product",
        blank=True,
        related_name="daywise_offers",
        help_text="Optional active deal products to prioritize in Today's Deals on this day",
    )
    image = models.ImageField(
        upload_to="offers/",
        max_length=500,
        blank=True,
        null=True,
        help_text="Optional custom thumbnail for the day card (defaults to category image)",
    )
    image_url = models.CharField(
        max_length=500,
        blank=True,
        help_text="Optional external image URL",
    )
    target_url = models.CharField(
        max_length=255,
        blank=True,
        help_text="Optional destination link (defaults to selected category or deals)",
    )
    start_datetime = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Optional schedule start date & time",
    )
    end_datetime = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Optional schedule expiry date & time (hidden automatically once expired)",
    )
    display_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["day_of_week", "display_order", "id"]
        verbose_name = "Day-Wise Offer"
        verbose_name_plural = "Day-Wise Offers"

    def __str__(self):
        return f"{self.short_day}: {self.title}"

    @property
    def short_day(self) -> str:
        return self.SHORT_DAYS[self.day_of_week] if 0 <= self.day_of_week < 7 else "Day"

    @property
    def theme_key(self) -> str:
        return self.DAY_THEMES[self.day_of_week] if 0 <= self.day_of_week < 7 else "mon"

    def is_currently_valid(self, now=None) -> bool:
        if not self.is_active:
            return False
        ref = now or timezone.now()
        if self.start_datetime and ref < self.start_datetime:
            return False
        if self.end_datetime and ref >= self.end_datetime:
            return False
        return True

    def is_active_today(self, now=None) -> bool:
        ref = now or timezone.now()
        if not self.is_currently_valid(ref):
            return False
        return self.day_of_week == timezone.localtime(ref).weekday()

    def get_image_url(self) -> str:
        if self.image:
            try:
                return self.image.url
            except Exception:
                pass
        if self.image_url:
            return self.image_url
        if self.category:
            try:
                return self.category.get_image_url()
            except Exception:
                pass
        return ""

    def get_target_url(self) -> str:
        if self.target_url and self.target_url.strip():
            return self.target_url.strip()
        if self.category and getattr(self.category, "slug", ""):
            return f"/shop/?category={self.category.slug.lower()}"
        return "/shop/?sort=discount"


class PromoBannerCard(models.Model):
    """
    Admin-managed promotional spotlight cards shown on the Homepage
    (e.g. Under ₹99 Store, New Arrivals, Festival Campaigns, or Category spotlights).
    """
    LINK_TYPE_CHOICES = [
        ("under_99", "Under ₹99 Budget Store (/shop/?max_price=99)"),
        ("new_arrivals", "New Arrivals (/shop/?sort=newest)"),
        ("deals", "Top Discounted Deals (/shop/?sort=discount)"),
        ("category", "Specific Category"),
        ("subcategory", "Specific Subcategory"),
        ("custom", "Custom URL"),
    ]
    THEME_CHOICES = [
        ("lavender", "Pink & Lavender"),
        ("amber", "Warm Cream & Amber"),
        ("mint", "Fresh Mint Green"),
        ("sky", "Cool Sky Blue"),
    ]

    title = models.CharField(max_length=100, help_text="Main card heading (e.g. Under ₹99 Store, New Arrivals)")
    subtitle = models.CharField(
        max_length=180,
        blank=True,
        help_text="Short description below the heading",
    )
    badge_text = models.CharField(
        max_length=40,
        blank=True,
        help_text="Optional small pill label above heading (e.g. Budget Picks, Just Landed)",
    )
    button_text = models.CharField(
        max_length=40,
        default="Shop Now →",
        help_text="CTA button text",
    )
    link_type = models.CharField(
        max_length=20,
        choices=LINK_TYPE_CHOICES,
        default="under_99",
        help_text="Choose where clicking this card takes the shopper",
    )
    category = models.ForeignKey(
        "products.Category",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="promo_banner_cards",
        help_text="Used when Link Type is 'Specific Category' (or fallback image)",
    )
    subcategory = models.ForeignKey(
        "products.Subcategory",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="promo_banner_cards",
        help_text="Used when Link Type is 'Specific Subcategory'",
    )
    target_url = models.CharField(
        max_length=255,
        blank=True,
        help_text="Custom destination URL (used for 'Custom URL' or to override Link Type)",
    )
    image = models.ImageField(
        upload_to="promos/",
        max_length=500,
        blank=True,
        null=True,
        help_text="Upload custom banner image (recommended square/portrait PNG or JPG)",
    )
    image_url = models.CharField(
        max_length=500,
        blank=True,
        help_text="Or paste direct image URL (Cloudinary/static)",
    )
    theme = models.CharField(
        max_length=20,
        choices=THEME_CHOICES,
        default="lavender",
        help_text="Card background gradient theme",
    )
    display_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["display_order", "id"]
        verbose_name = "Homepage Promo Card"
        verbose_name_plural = "Homepage Promo Cards"

    def __str__(self):
        return f"{self.title} ({self.get_link_type_display()})"

    def get_target_url(self) -> str:
        if self.target_url and self.target_url.strip():
            return self.target_url.strip()
        if self.link_type == "under_99":
            return "/shop/?max_price=99"
        if self.link_type == "new_arrivals":
            return "/shop/?sort=newest"
        if self.link_type == "deals":
            return "/shop/?sort=discount"
        if self.link_type == "subcategory" and self.subcategory and getattr(self.subcategory, "slug", ""):
            cat_slug = self.subcategory.category.slug.lower() if self.subcategory.category else "all"
            return f"/shop/?category={cat_slug}&subcategory={self.subcategory.slug.lower()}"
        if self.link_type == "category" and self.category and getattr(self.category, "slug", ""):
            return f"/shop/?category={self.category.slug.lower()}"
        return "/shop/"

    def get_image_url(self) -> str:
        if self.image:
            try:
                return self.image.url
            except Exception:
                pass
        if self.image_url and self.image_url.strip():
            return self.image_url.strip()
        if self.category:
            try:
                return self.category.get_image_url()
            except Exception:
                pass
        if self.link_type == "new_arrivals":
            return "/static/home/images/cat-daily-essentials.jpg"
        return "/static/home/images/shop-banner-mobile.png"


class HeroFeatureItem(models.Model):
    """
    Admin-configurable top highlight strip items shown above the homepage category cards
    on Desktop (5-col bar) and Mobile (compact 4-col bar).
    """
    ICON_CHOICES = [
        ("truck", "Delivery Truck"),
        ("bolt", "Lightning / Fast"),
        ("badge", "Wide Range / Rosette"),
        ("tag", "Price Tag / Offers"),
        ("shield", "Shield / Easy Returns"),
        ("star", "Star / Highlight"),
    ]

    title = models.CharField(max_length=40, help_text="Short bold heading (e.g. 10 km Delivery, Best Offers)")
    subtitle = models.CharField(max_length=50, blank=True, default="", help_text="Short second line (e.g. in Kanpur, Everyday)")
    icon_key = models.CharField(max_length=20, choices=ICON_CHOICES, default="truck")
    image = models.ImageField(
        upload_to="hero_features/",
        max_length=500,
        blank=True,
        null=True,
        help_text="Optional custom icon image upload",
    )
    image_url = models.CharField(max_length=500, blank=True, default="", help_text="Or external icon image URL")
    target_url = models.CharField(max_length=255, blank=True, default="", help_text="Optional link when clicked (e.g. /shop/?sort=discount)")
    show_on_desktop = models.BooleanField(default=True, db_index=True)
    show_on_mobile = models.BooleanField(default=True, db_index=True)
    display_order = models.PositiveIntegerField(default=0, db_index=True)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["display_order", "id"]
        verbose_name = "Hero Feature Strip Item"
        verbose_name_plural = "Hero Feature Strip Items"

    def __str__(self):
        return f"{self.title} ({self.subtitle})" if self.subtitle else self.title

    def save(self, *args, **kwargs):
        if self.image and self.image_url and self.image_url.startswith("/media/"):
            self.image_url = ""
        super().save(*args, **kwargs)

    def get_image_url(self) -> str:
        if self.image:
            try:
                return self.image.url
            except Exception:
                pass
        return (self.image_url or "").strip()


class NewsletterSubscriber(models.Model):
    email = models.EmailField(unique=True, max_length=254)
    is_active = models.BooleanField(default=True)
    subscribed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-subscribed_at"]
        verbose_name = "Newsletter Subscriber"
        verbose_name_plural = "Newsletter Subscribers"

    def __str__(self):
        return self.email
