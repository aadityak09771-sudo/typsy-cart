import logging
from datetime import timedelta
from django.db import transaction
from django.db.models.signals import post_save, post_delete, m2m_changed
from django.dispatch import receiver
from django.core.cache import cache
from django.utils import timezone

from products.models import Product, Category, Subcategory, ProductVariant, ProductImage
from Homepage.models import HeroBanner, HeroFeatureItem, HeroPromoCard, StoreSetting, DayWiseOffer, PromoBannerCard
from orders.models import Coupon

logger = logging.getLogger(__name__)

HOMEPAGE_CACHE_KEY = "tc_homepage_data_v2"


def get_homepage_cache_key(target_date=None) -> str:
    day = target_date or timezone.localdate()
    return f"{HOMEPAGE_CACHE_KEY}_{day.isoformat()}"


def purge_homepage_cache():
    """Purges the cached homepage context so visitors immediately see new products, offers, or banners."""
    try:
        today = timezone.localdate()
        keys = [
            HOMEPAGE_CACHE_KEY,
            get_homepage_cache_key(today),
            get_homepage_cache_key(today - timedelta(days=1)),
            get_homepage_cache_key(today + timedelta(days=1)),
        ]
        if cache.get_many(keys):
            cache.delete_many(keys)
            logger.info("Homepage cache purged successfully.")
    except Exception as e:
        logger.warning("Failed to purge homepage cache: %s", e)


@receiver([post_save, post_delete], sender=Product)
@receiver([post_save, post_delete], sender=Category)
@receiver([post_save, post_delete], sender=Subcategory)
@receiver([post_save, post_delete], sender=ProductVariant)
@receiver([post_save, post_delete], sender=ProductImage)
@receiver([post_save, post_delete], sender=HeroBanner)
@receiver([post_save, post_delete], sender=HeroFeatureItem)
@receiver([post_save, post_delete], sender=HeroPromoCard)
@receiver([post_save, post_delete], sender=StoreSetting)
@receiver([post_save, post_delete], sender=DayWiseOffer)
@receiver([post_save, post_delete], sender=PromoBannerCard)
@receiver([post_save, post_delete], sender=Coupon)
def invalidate_homepage_cache(sender, **kwargs):
    transaction.on_commit(purge_homepage_cache)


@receiver(m2m_changed, sender=DayWiseOffer.featured_products.through)
def invalidate_homepage_cache_on_offer_m2m(sender, **kwargs):
    transaction.on_commit(purge_homepage_cache)
