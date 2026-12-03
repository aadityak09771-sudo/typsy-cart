import os
import sys
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django
django.setup()

from products.models import Product, Category, Subcategory
from Homepage.models import StoreSetting, HeroBanner, FAQItem

def run_sync():
    print("Synchronizing Categories from existing products...")
    initial_categories = [
        ("Daily Essentials", 1, "Everyday essentials for home and lifestyle."),
        ("Groceries", 2, "Fresh groceries, snacks, beverages and staples."),
        ("Personal Care", 3, "Bath, hygiene and grooming personal care items."),
        ("Period Care", 4, "Quality feminine hygiene and comfort products."),
        ("Safety", 5, "Personal safety alarms and protection devices."),
    ]

    for name, order, desc in initial_categories:
        cat, created = Category.objects.get_or_create(
            name=name,
            defaults={"display_order": order, "description": desc, "is_active": True}
        )
        if created:
            print(f"Created Category: {name}")

    # Link only missing Category / Subcategory / invalid original_price (strictly delta-only)
    synced_products = 0
    for p in Product.objects.select_related("category_ref", "subcategory_ref").order_by("id"):
        dirty_fields = []
        active_cat = p.category_ref

        if active_cat is None:
            cat_name = str(p.category or "").strip()
            if cat_name:
                active_cat = Category.objects.filter(name__iexact=cat_name).order_by("id").first()
                if active_cat is None:
                    active_cat, _ = Category.objects.get_or_create(
                        name=cat_name,
                        defaults={"is_active": True},
                    )
                p.category_ref = active_cat
                dirty_fields.append("category_ref")

        if p.subcategory_ref_id is None and active_cat is not None:
            sub_name = str(p.subcategory or "").strip()
            if sub_name:
                subcat = Subcategory.objects.filter(category=active_cat, name__iexact=sub_name).order_by("id").first()
                if subcat is None:
                    subcat, _ = Subcategory.objects.get_or_create(
                        category=active_cat,
                        name=sub_name,
                        defaults={"is_active": True},
                    )
                p.subcategory_ref = subcat
                dirty_fields.append("subcategory_ref")

        if p.original_price is None or p.original_price <= 0:
            p.original_price = p.price
            dirty_fields.append("original_price")

        if dirty_fields:
            p.save(update_fields=dirty_fields)
            synced_products += 1

    print(f"Delta-synced {synced_products} products (existing valid references & positive MRPs preserved)!")
    print(f"Total Categories in DB: {Category.objects.count()}")
    print(f"Total Subcategories in DB: {Subcategory.objects.count()}")

    # Initialize default StoreSetting if not exists
    StoreSetting.get_settings()
    print("StoreSetting initialized: OK")

    # Initialize default HeroBanner if not exists
    if not HeroBanner.objects.exists():
        HeroBanner.objects.create(
            title="Everything you need, all in one cart.",
            subtitle="From fresh groceries to personal care and safety essentials, shop what matters with TipsyCart.",
            badge_text="KANPUR'S HYPERLOCAL LIFESTYLE STORE",
            button_text="Explore Products",
            button_link="/shop/",
            is_active=True,
        )
        print("Default HeroBanner created: OK")

    # Initialize default FAQs if empty
    if not FAQItem.objects.exists():
        faqs = [
            ("What are TipsyCart's delivery hours in Kanpur?", "We deliver every day between 7:00 AM and 11:00 PM across Kanpur.", "Ordering & Delivery", 1),
            ("How long does delivery usually take?", "Hyperlocal orders within Kanpur city typically arrive within 30 to 45 minutes.", "Ordering & Delivery", 2),
            ("Is packaging discreet for personal care items?", "Yes, 100%. All feminine hygiene and safety items are shipped in opaque, tamper-evident packaging.", "General", 3),
            ("What payment methods are supported?", "We accept UPI (Google Pay, PhonePe, Paytm), Net Banking, Cards, and Cash on Delivery (COD).", "Payments", 4),
            ("What is the return policy?", "Unopened and damaged-in-transit items can be replaced or refunded within 24 hours of delivery.", "Returns & Refunds", 5),
        ]
        for q, a, c, o in faqs:
            FAQItem.objects.create(question=q, answer=a, category=c, display_order=o, is_active=True)
        print("Default FAQs created: OK")

if __name__ == "__main__":
    run_sync()
