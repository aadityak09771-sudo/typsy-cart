import json
import os
from django import forms
from django.conf import settings
from django.contrib import admin, messages
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import UploadedFile
from django.db import transaction
from django.http import JsonResponse
from django.urls import path
from django.utils.html import format_html
from django.utils.safestring import mark_safe
from PIL import Image, UnidentifiedImageError
from .models import StoreSetting, HeroBanner, HeroFeatureItem, HeroPromoCard, FAQItem, DayWiseOffer, PromoBannerCard
from .signals import purge_homepage_cache
from products.admin import validate_direct_image_url


def _validate_uploaded_image(img, label="Image", min_width=0, min_height=0):
    if img and isinstance(img, UploadedFile):
        if img.size > 15 * 1024 * 1024:
            raise forms.ValidationError(f"{label} file must be smaller than 15 MB.")
        ext = os.path.splitext(img.name)[1].lower()
        if ext not in [".jpg", ".jpeg", ".png", ".webp", ".gif"]:
            raise forms.ValidationError(f"Supported {label.lower()} formats are JPG, PNG, WEBP, and GIF.")
        try:
            if hasattr(img, "seek"):
                img.seek(0)
            with Image.open(img) as pil_img:
                fmt = (pil_img.format or "").upper()
                width, height = pil_img.size
                pil_img.verify()
        except (UnidentifiedImageError, OSError, ValueError):
            raise forms.ValidationError(f"{label} is corrupted or not a valid image file.")
        finally:
            if hasattr(img, "seek"):
                img.seek(0)
        if fmt not in {"JPEG", "PNG", "WEBP", "GIF"}:
            raise forms.ValidationError(f"Supported {label.lower()} image formats are JPG, PNG, WEBP, and GIF.")
        if (min_width and width < min_width) or (min_height and height < min_height):
            raise forms.ValidationError(
                f"{label} resolution ({width}x{height}px) is too low. Upload at least {min_width}x{min_height}px for sharp display."
            )
    return img


def _notify_if_local_fallback(request, obj, field_names=("image", "mobile_image")):
    if not request or not getattr(settings, "CLOUDINARY_STORAGE_ENABLED", False):
        return
    is_local_fn = getattr(default_storage, "is_local_file", None)
    if not callable(is_local_fn):
        return
    for fname in field_names:
        field_val = getattr(obj, fname, None)
        file_name = getattr(field_val, "name", "") if field_val else ""
        if file_name and is_local_fn(file_name):
            messages.warning(
                request,
                "Cloudinary upload limit reached; image was saved locally (/media/). Update/upgrade Cloudinary credentials for persistent cloud hosting across deploys.",
            )
            break


class HeroBannerAdminForm(forms.ModelForm):
    class Meta:
        model = HeroBanner
        fields = "__all__"

    def clean_image(self):
        return _validate_uploaded_image(self.cleaned_data.get("image"), "Desktop banner image", min_width=300, min_height=200)

    def clean_mobile_image(self):
        return _validate_uploaded_image(self.cleaned_data.get("mobile_image"), "Mobile hero image", min_width=240, min_height=180)

    def clean_image_url(self):
        return validate_direct_image_url(self.cleaned_data.get("image_url"))

    def clean_mobile_image_url(self):
        return validate_direct_image_url(self.cleaned_data.get("mobile_image_url"))

    def clean(self):
        cleaned_data = super().clean()
        image = cleaned_data.get("image") or (self.instance and self.instance.image)
        image_url = cleaned_data.get("image_url")
        if image and image_url and image_url.startswith("/media/"):
            cleaned_data["image_url"] = ""
        m_image = cleaned_data.get("mobile_image") or (self.instance and self.instance.mobile_image)
        m_url = cleaned_data.get("mobile_image_url")
        if m_image and m_url and m_url.startswith("/media/"):
            cleaned_data["mobile_image_url"] = ""
        return cleaned_data


@admin.register(HeroBanner)
class HeroBannerAdmin(admin.ModelAdmin):
    form = HeroBannerAdminForm
    list_display = (
        "banner_preview",
        "title",
        "button_text",
        "button_link",
        "show_on_desktop",
        "show_on_mobile",
        "display_order",
        "is_active",
    )
    list_display_links = ("banner_preview", "title")
    list_editable = ("show_on_desktop", "show_on_mobile", "display_order", "is_active")
    list_filter = ("is_active", "show_on_desktop", "show_on_mobile")
    search_fields = ("title", "subtitle", "badge_text", "mobile_title")
    readonly_fields = ("image_preview_large", "mobile_image_preview_large", "created_at")

    fieldsets = (
        ("Desktop Hero Content (Left Panel)", {
            "fields": ("badge_text", "title", "title_highlight", "subtitle", "button_text", "button_link"),
        }),
        ("Desktop Banner Image (Optional)", {
            "fields": ("image", "image_preview_large", "image_url"),
            "description": "Upload a desktop banner image or enter a direct URL (JPG, PNG, WEBP, max 12 MB).",
        }),
        ("Mobile Hero Banner Content (Independent < 768px Layout)", {
            "fields": (
                "mobile_badge_text",
                "mobile_title",
                "mobile_subtitle",
                "mobile_button_text",
                "mobile_button_link",
                "mobile_image",
                "mobile_image_preview_large",
                "mobile_image_url",
            ),
            "description": "Leave mobile text blank to inherit desktop copy; mobile image is stored independently from desktop and categories.",
        }),
        ("Display & Visibility", {"fields": ("show_on_desktop", "show_on_mobile", "display_order", "is_active")}),
    )

    class Media:
        js = ("products/admin_dynamic.js",)
        css = {"all": ("products/admin_dynamic.css",)}

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        _notify_if_local_fallback(request, obj, ("image", "mobile_image"))

    @admin.display(description="Preview")
    def banner_preview(self, obj):
        url = obj.get_mobile_image_url() if hasattr(obj, "get_mobile_image_url") else obj.get_image_url()
        return format_html(
            '<img src="{}" style="width: 64px; height: 40px; object-fit: cover; border-radius: 6px; border: 1px solid #e2e8f0;" />',
            url,
        )

    @admin.display(description="Current Desktop Banner Image")
    def image_preview_large(self, obj):
        if not obj or not obj.pk:
            return "Save banner first to view saved image."
        url = obj.get_image_url()
        if obj.image:
            source_badge = format_html(
                '<span style="color: #0284c7; font-weight: 600;">✓ Uploaded from Computer:</span> {}',
                obj.image.name
            )
        elif obj.image_url:
            source_badge = format_html(
                '<span style="color: #7c3aed; font-weight: 600;">✓ External Direct URL:</span> {}',
                obj.image_url
            )
        else:
            source_badge = mark_safe('<span style="color: #64748b;">Using Default Banner</span>')

        return format_html(
            '<div class="tc-current-image-container" data-current-url="{}" style="margin-top: 6px;">'
            '<img src="{}" style="max-width: 280px; max-height: 140px; object-fit: cover; border-radius: 8px; border: 1px solid #e2e8f0; padding: 4px;" /><br>'
            '<small style="display: block; margin-top: 6px; font-size: 11px;">{}</small>'
            '</div>',
            url,
            url,
            source_badge,
        )

    @admin.display(description="Current Mobile Hero Image")
    def mobile_image_preview_large(self, obj):
        if not obj or not obj.pk:
            return "Save banner first to view saved mobile image."
        url = obj.get_mobile_image_url()
        return format_html(
            '<img src="{}" style="max-width: 200px; max-height: 140px; object-fit: contain; border-radius: 8px; border: 1px solid #f5d0e2; background: #fff5fa; padding: 4px;" />',
            url,
        )


class HeroPromoCardAdminForm(forms.ModelForm):
    class Meta:
        model = HeroPromoCard
        fields = "__all__"

    def clean_image(self):
        return _validate_uploaded_image(self.cleaned_data.get("image"), "Hero card image", min_width=300, min_height=200)

    def clean_mobile_image(self):
        return _validate_uploaded_image(self.cleaned_data.get("mobile_image"), "Mobile promo card image", min_width=240, min_height=180)

    def clean_image_url(self):
        return validate_direct_image_url(self.cleaned_data.get("image_url"))

    def clean_mobile_image_url(self):
        return validate_direct_image_url(self.cleaned_data.get("mobile_image_url"))

    def clean(self):
        cleaned_data = super().clean()
        image = cleaned_data.get("image") or (self.instance and self.instance.image)
        image_url = cleaned_data.get("image_url")
        if image and image_url and image_url.startswith("/media/"):
            cleaned_data["image_url"] = ""
        m_image = cleaned_data.get("mobile_image") or (self.instance and self.instance.mobile_image)
        m_url = cleaned_data.get("mobile_image_url")
        if m_image and m_url and m_url.startswith("/media/"):
            cleaned_data["mobile_image_url"] = ""
        return cleaned_data


@admin.register(HeroPromoCard)
class HeroPromoCardAdmin(admin.ModelAdmin):
    form = HeroPromoCardAdminForm
    list_display = (
        "drag_handle",
        "hero_card_preview",
        "title",
        "badge_text",
        "category",
        "show_on_desktop",
        "show_on_mobile",
        "display_order",
        "is_active",
    )
    list_display_links = ("hero_card_preview", "title")
    list_editable = ("show_on_desktop", "show_on_mobile", "display_order", "is_active")
    list_filter = ("is_active", "show_on_desktop", "show_on_mobile", "theme", "badge_tone", "category")
    search_fields = ("title", "short_description", "badge_text", "target_url", "category__name")
    ordering = ("display_order", "id")
    readonly_fields = ("hero_image_preview_large", "mobile_card_image_preview_large", "created_at", "updated_at")

    fieldsets = (
        ("Card Identity & Promo Copy", {
            "fields": ("badge_text", "badge_tone", "theme", "title", "short_description"),
        }),
        ("Destination & CTA", {
            "fields": ("category", "cta_text", "target_url"),
            "description": "Category selection is optional and sets destination URL when Custom URL is empty. Category thumbnails are NEVER reused for hero cards.",
        }),
        ("Independent Desktop Hero Image", {
            "fields": ("image", "hero_image_preview_large", "image_url"),
            "description": "Upload a dedicated hero image (JPG, PNG, WEBP, max 12 MB) or enter an external direct URL.",
        }),
        ("Optional Separate Mobile Card Image", {
            "fields": ("mobile_image", "mobile_card_image_preview_large", "mobile_image_url"),
            "description": "Optional separate image for mobile stacked category cards. Automatically falls back to the Hero Image when blank.",
        }),
        ("Visibility & Sort Order", {
            "fields": ("is_active", "show_on_desktop", "show_on_mobile", "display_order"),
        }),
    )

    class Media:
        js = ("products/admin_dynamic.js", "homepage/admin_hero_cards.js")
        css = {"all": ("products/admin_dynamic.css", "homepage/admin_hero_cards.css")}

    def get_urls(self):
        custom_urls = [
            path(
                "reorder/",
                self.admin_site.admin_view(self.reorder_view),
                name="homepage_heropromocard_reorder",
            ),
        ]
        return custom_urls + super().get_urls()

    def reorder_view(self, request):
        if request.method != "POST":
            return JsonResponse({"ok": False, "error": "POST required"}, status=405)
        if not self.has_change_permission(request):
            return JsonResponse({"ok": False, "error": "Permission denied"}, status=403)
        try:
            payload = json.loads(request.body.decode("utf-8") or "{}")
            ordered_ids = [int(i) for i in payload.get("ordered_ids", [])]
        except Exception:
            return JsonResponse({"ok": False, "error": "Invalid payload"}, status=400)
        if not ordered_ids:
            return JsonResponse({"ok": False, "error": "No card IDs supplied"}, status=400)

        with transaction.atomic():
            existing = {c.id: c for c in HeroPromoCard.objects.filter(id__in=ordered_ids)}
            to_update = []
            for idx, cid in enumerate(ordered_ids, start=1):
                card = existing.get(cid)
                if card and card.display_order != idx:
                    card.display_order = idx
                    to_update.append(card)
            if to_update:
                HeroPromoCard.objects.bulk_update(to_update, ["display_order"])
        purge_homepage_cache()
        return JsonResponse({"ok": True, "updated": len(ordered_ids)})

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        _notify_if_local_fallback(request, obj, ("image", "mobile_image"))

    @admin.display(description="Order")
    def drag_handle(self, obj):
        return format_html(
            '<span class="tc-drag-handle" data-card-id="{}" title="Drag to reorder">⋮⋮</span>',
            obj.id,
        )

    @admin.display(description="Hero Image")
    def hero_card_preview(self, obj):
        url = obj.get_hero_image_url()
        if not url:
            return mark_safe('<span style="display:inline-flex;align-items:center;justify-content:center;width:44px;height:34px;border-radius:6px;background:#fdf2f8;color:#be185d;font-size:11px;font-weight:700;border:1px dashed #f9a8d4;">No Img</span>')
        return format_html(
            '<img src="{}" style="width: 44px; height: 34px; object-fit: cover; border-radius: 6px; border: 1px solid #e2e8f0;" />',
            url,
        )

    @admin.display(description="Current Independent Hero Image")
    def hero_image_preview_large(self, obj):
        if not obj or not obj.pk:
            return "Save card first to view uploaded hero image."
        url = obj.get_hero_image_url()
        if not url:
            return mark_safe('<span style="color:#64748b;">No independent hero image uploaded yet (uses clean icon badge; category thumbnail is never reused).</span>')
        return format_html(
            '<div class="tc-current-image-container" data-current-url="{}" style="margin-top:6px;">'
            '<img src="{}" style="max-width:220px;max-height:140px;object-fit:cover;border-radius:8px;border:1px solid #e2e8f0;" />'
            '</div>',
            url,
            url,
        )

    @admin.display(description="Current Mobile Promo Image")
    def mobile_card_image_preview_large(self, obj):
        if not obj or not obj.pk:
            return "Save card first to view mobile promo image."
        url = obj.get_mobile_image_url()
        if not url:
            return mark_safe('<span style="color:#64748b;">No mobile image uploaded.</span>')
        return format_html(
            '<img src="{}" style="max-width:160px;max-height:110px;object-fit:cover;border-radius:8px;border:1px solid #f5d0e2;" />',
            url,
        )


@admin.register(StoreSetting)
class StoreSettingAdmin(admin.ModelAdmin):
    list_display = ("store_name", "contact_phone", "contact_email", "delivery_fee", "free_delivery_threshold", "is_store_open", "updated_at")

    fieldsets = (
        ("Store Identity", {"fields": ("store_name", "tagline", "is_store_open", "announcement_text", "operating_hours")}),
        ("Today's Deals Settings (Homepage)", {
            "fields": ("deals_title", "deals_timer_mode", "deals_end_datetime"),
            "description": "Configure the countdown timer heading and expiry schedule for Today's Deals section on the homepage.",
        }),
        ("Mobile Welcome Card (App Home)", {
            "fields": (
                "show_mobile_welcome_card",
                "mobile_welcome_badge",
                "mobile_welcome_title",
                "mobile_welcome_subtitle",
                "mobile_welcome_cta_text",
                "mobile_welcome_cta_link",
                "mobile_welcome_image",
                "mobile_welcome_image_url",
                "mobile_welcome_bg_color",
                "mobile_welcome_accent_color",
            ),
            "description": "Dedicated Welcome Card shown on the mobile app Home screen (separate from desktop website Hero Banner).",
        }),
        ("Mobile Home Section Visibility & Ordering", {
            "fields": (
                "show_mobile_shop_by_category",
                "show_mobile_todays_deals",
                "show_mobile_promo_cards",
                "show_mobile_all_categories",
                "show_mobile_explore_categories",
                "show_mobile_category_sections",
                "mobile_section_order",
            ),
        }),
        ("Contact & Location", {"fields": ("contact_email", "contact_phone", "store_address")}),
        ("Delivery & Checkout Fees", {"fields": ("delivery_fee", "free_delivery_threshold")}),
        ("Social Media Links", {"fields": ("instagram_url", "facebook_url")}),
    )

    def has_add_permission(self, request):
        if StoreSetting.objects.exists():
            return False
        return super().has_add_permission(request)

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(FAQItem)
class FAQItemAdmin(admin.ModelAdmin):
    list_display = ("question", "category", "display_order", "is_active")
    list_filter = ("category", "is_active")
    list_editable = ("display_order", "is_active")
    search_fields = ("question", "answer")
    ordering = ("category", "display_order", "id")

    fieldsets = (
        ("FAQ Info", {"fields": ("category", "question", "answer")}),
        ("Display", {"fields": ("display_order", "is_active")}),
    )


@admin.register(DayWiseOffer)
class DayWiseOfferAdmin(admin.ModelAdmin):
    list_display = (
        "day_of_week",
        "title",
        "subtitle",
        "category",
        "is_active",
        "start_datetime",
        "end_datetime",
        "display_order",
    )
    list_filter = ("day_of_week", "is_active", "category")
    list_editable = ("is_active", "display_order")
    search_fields = ("title", "subtitle", "badge_text", "category__name")
    filter_horizontal = ("featured_products",)
    ordering = ("day_of_week", "display_order", "id")

    fieldsets = (
        ("Weekday & Text", {"fields": ("day_of_week", "title", "subtitle", "badge_text")}),
        ("Target Category & Deal Products", {
            "fields": ("category", "featured_products", "target_url"),
            "description": "Select a category and/or existing discounted/deal products without altering selling prices or inventory.",
        }),
        ("Thumbnail Image (Optional)", {"fields": ("image", "image_url")}),
        ("Schedule & Status", {"fields": ("is_active", "display_order", "start_datetime", "end_datetime")}),
    )


@admin.register(PromoBannerCard)
class PromoBannerCardAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "link_type",
        "theme",
        "display_order",
        "is_active",
        "image_preview",
    )
    list_filter = ("link_type", "theme", "is_active")
    list_editable = ("display_order", "is_active", "theme")
    search_fields = ("title", "subtitle", "badge_text")
    ordering = ("display_order", "id")

    fieldsets = (
        ("Card Text & CTA", {"fields": ("badge_text", "title", "subtitle", "button_text")}),
        ("Destination Link", {
            "fields": ("link_type", "category", "subcategory", "target_url"),
            "description": "Pick Under ₹99, New Arrivals, Top Deals, a Category/Subcategory, or a Custom URL.",
        }),
        ("Image & Appearance", {"fields": ("image", "image_url", "theme")}),
        ("Visibility & Order", {"fields": ("is_active", "display_order")}),
    )

    @admin.display(description="Image")
    def image_preview(self, obj):
        url = obj.get_image_url()
        if not url:
            return "—"
        return format_html('<img src="{}" style="height:36px;width:36px;object-fit:contain;border-radius:6px;border:1px solid #e2e8f0;" />', url)


class HeroFeatureItemAdminForm(forms.ModelForm):
    class Meta:
        model = HeroFeatureItem
        fields = "__all__"

    def clean_image(self):
        return _validate_uploaded_image(self.cleaned_data.get("image"), "Feature icon image")

    def clean_image_url(self):
        return validate_direct_image_url(self.cleaned_data.get("image_url"))

    def clean(self):
        cleaned_data = super().clean()
        image = cleaned_data.get("image") or (self.instance and self.instance.image)
        image_url = cleaned_data.get("image_url")
        if image and image_url and image_url.startswith("/media/"):
            cleaned_data["image_url"] = ""
        return cleaned_data


@admin.register(HeroFeatureItem)
class HeroFeatureItemAdmin(admin.ModelAdmin):
    form = HeroFeatureItemAdminForm
    list_display = (
        "drag_handle",
        "feature_icon_preview",
        "title",
        "subtitle",
        "icon_key",
        "show_on_desktop",
        "show_on_mobile",
        "display_order",
        "is_active",
    )
    list_display_links = ("feature_icon_preview", "title")
    list_editable = ("show_on_desktop", "show_on_mobile", "display_order", "is_active")
    list_filter = ("is_active", "show_on_desktop", "show_on_mobile", "icon_key")
    search_fields = ("title", "subtitle", "target_url")
    ordering = ("display_order", "id")
    readonly_fields = ("feature_icon_preview_large", "created_at", "updated_at")

    fieldsets = (
        ("Feature Strip Text & Icon", {
            "fields": ("title", "subtitle", "icon_key", "target_url"),
            "description": "Controls the top highlight strip above the homepage category cards on both Desktop and Mobile.",
        }),
        ("Optional Custom Icon Image", {
            "fields": ("image", "feature_icon_preview_large", "image_url"),
            "description": "Leave blank to use the clean SVG icon selected above, or upload a custom icon (JPG, PNG, WEBP, GIF).",
        }),
        ("Visibility & Sort Order", {
            "fields": ("is_active", "show_on_desktop", "show_on_mobile", "display_order"),
        }),
    )

    class Media:
        js = ("products/admin_dynamic.js", "homepage/admin_hero_cards.js")
        css = {"all": ("products/admin_dynamic.css", "homepage/admin_hero_cards.css")}

    def get_urls(self):
        custom_urls = [
            path(
                "reorder/",
                self.admin_site.admin_view(self.reorder_view),
                name="homepage_herofeatureitem_reorder",
            ),
        ]
        return custom_urls + super().get_urls()

    def reorder_view(self, request):
        if request.method != "POST":
            return JsonResponse({"ok": False, "error": "POST required"}, status=405)
        if not self.has_change_permission(request):
            return JsonResponse({"ok": False, "error": "Permission denied"}, status=403)
        try:
            payload = json.loads(request.body.decode("utf-8") or "{}")
            ordered_ids = [int(i) for i in payload.get("ordered_ids", [])]
        except Exception:
            return JsonResponse({"ok": False, "error": "Invalid payload"}, status=400)
        if not ordered_ids:
            return JsonResponse({"ok": False, "error": "No item IDs supplied"}, status=400)

        with transaction.atomic():
            existing = {c.id: c for c in HeroFeatureItem.objects.filter(id__in=ordered_ids)}
            to_update = []
            for idx, cid in enumerate(ordered_ids, start=1):
                item = existing.get(cid)
                if item and item.display_order != idx:
                    item.display_order = idx
                    to_update.append(item)
            if to_update:
                HeroFeatureItem.objects.bulk_update(to_update, ["display_order"])
        purge_homepage_cache()
        return JsonResponse({"ok": True, "updated": len(ordered_ids)})

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        _notify_if_local_fallback(request, obj, ("image",))

    @admin.display(description="Order")
    def drag_handle(self, obj):
        return format_html(
            '<span class="tc-drag-handle" data-card-id="{}" title="Drag to reorder">⋮⋮</span>',
            obj.id,
        )

    @admin.display(description="Icon")
    def feature_icon_preview(self, obj):
        url = obj.get_image_url()
        if not url:
            return format_html(
                '<span style="display:inline-flex;align-items:center;justify-content:center;padding:3px 8px;border-radius:6px;background:#fdf2f8;color:#be185d;font-size:11px;font-weight:700;border:1px solid #fbcfe8;">{}</span>',
                obj.get_icon_key_display(),
            )
        return format_html(
            '<img src="{}" style="width:32px;height:32px;object-fit:contain;border-radius:6px;border:1px solid #e2e8f0;" />',
            url,
        )

    @admin.display(description="Current Icon Image Preview")
    def feature_icon_preview_large(self, obj):
        if not obj or not obj.pk:
            return "Save item first to view custom icon preview."
        url = obj.get_image_url()
        if not url:
            return mark_safe('<span style="color:#64748b;">Using built-in clean SVG icon.</span>')
        return format_html(
            '<img src="{}" style="max-width:96px;max-height:96px;object-fit:contain;border-radius:8px;border:1px solid #e2e8f0;" />',
            url,
        )
