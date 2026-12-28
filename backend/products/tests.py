from decimal import Decimal
from unittest.mock import patch

from django.core.cache import cache
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import Client, TestCase, TransactionTestCase

from Homepage.models import FAQItem, HeroBanner, StoreSetting
from products.models import Category, Product, SearchSynonym, Subcategory


class MultilingualSearchAndConditionalFoodTests(TestCase):
    def setUp(self):
        cache.clear()
        self.veg_cat, _ = Category.objects.get_or_create(
            slug="fresh-vegetables-search-test",
            defaults={"name": "Fresh Vegetables Search Test", "is_active": True, "is_food_category": True},
        )
        self.care_cat, _ = Category.objects.get_or_create(
            slug="personal-care-search-test",
            defaults={"name": "Personal Care Search Test", "is_active": True, "is_food_category": False},
        )
        self.onion = Product.objects.create(
            name="Fresh Red Onion 1 kg",
            brand="Kanpur Farm",
            product_number="TC-ON-1",
            barcode="8901001001",
            category=self.veg_cat.name,
            category_ref=self.veg_cat,
            pack_size="1 kg",
            pieces_count=10,
            price=Decimal("42.00"),
            original_price=Decimal("55.00"),
            stock=30,
            is_active=True,
            approval_status="approved",
            is_food_item=True,
            dietary_preference="veg",
            ingredients="Fresh red onions",
            storage_instructions="Store in a cool dry basket.",
            fssai_license_number="10012011000999",
        )
        self.potato = Product.objects.create(
            name="Farm Potato 2 kg",
            brand="Kanpur Farm",
            category=self.veg_cat.name,
            category_ref=self.veg_cat,
            price=Decimal("60.00"),
            original_price=Decimal("70.00"),
            stock=25,
            is_active=True,
            approval_status="approved",
        )
        self.tomato = Product.objects.create(
            name="Country Tomato 1 kg",
            category=self.veg_cat.name,
            category_ref=self.veg_cat,
            price=Decimal("39.00"),
            original_price=Decimal("60.00"),
            stock=25,
            is_active=True,
            approval_status="approved",
        )
        self.milk = Product.objects.create(
            name="Toned Milk 500 ml",
            category=self.veg_cat.name,
            category_ref=self.veg_cat,
            price=Decimal("28.00"),
            original_price=Decimal("30.00"),
            stock=20,
            is_active=True,
            approval_status="approved",
        )
        self.rice = Product.objects.create(
            name="Super Basmati Rice 5 kg",
            category=self.veg_cat.name,
            category_ref=self.veg_cat,
            price=Decimal("420.00"),
            original_price=Decimal("480.00"),
            stock=12,
            is_active=True,
            approval_status="approved",
        )
        self.pending_onion = Product.objects.create(
            name="Hidden Pending Onion Bag",
            category=self.veg_cat.name,
            category_ref=self.veg_cat,
            price=Decimal("35.00"),
            original_price=Decimal("40.00"),
            stock=10,
            is_active=False,
            approval_status="pending",
        )
        self.soap = Product.objects.create(
            name="Gentle Bathing Soap Pack",
            brand="PureCare",
            category=self.care_cat.name,
            category_ref=self.care_cat,
            pack_size="4 x 75g",
            pieces_count=4,
            price=Decimal("120.00"),
            original_price=Decimal("150.00"),
            stock=18,
            is_active=True,
            approval_status="approved",
            is_food_item=False,
        )

    def tearDown(self):
        cache.clear()

    def test_english_hindi_and_hinglish_synonym_search_and_visibility(self):
        client = Client()
        cases = [
            ("Onion", "Fresh Red Onion 1 kg"),
            ("pyaaz", "Fresh Red Onion 1 kg"),
            ("Piaz", "Fresh Red Onion 1 kg"),
            ("प्याज", "Fresh Red Onion 1 kg"),
            ("Aloo", "Farm Potato 2 kg"),
            ("आलू", "Farm Potato 2 kg"),
            ("Tamatar", "Country Tomato 1 kg"),
            ("टमाटर", "Country Tomato 1 kg"),
            ("Dudh", "Toned Milk 500 ml"),
            ("दूध", "Toned Milk 500 ml"),
            ("Chawal", "Super Basmati Rice 5 kg"),
            ("चावल", "Super Basmati Rice 5 kg"),
        ]
        for query, expected_name in cases:
            resp = client.get(f"/api/search/?q={query}")
            self.assertEqual(resp.status_code, 200)
            names = [item["name"] for item in resp.json()["results"]]
            self.assertIn(expected_name, names, f"Expected {expected_name} for query '{query}', got {names}")
            self.assertNotIn("Hidden Pending Onion Bag", names)

            ssr_resp = client.get(f"/search/?q={query}")
            self.assertEqual(ssr_resp.status_code, 200)
            self.assertContains(ssr_resp, expected_name)
            self.assertNotContains(ssr_resp, "Hidden Pending Onion Bag")

    def test_typo_tolerance_category_filter_and_no_unrelated_results(self):
        client = Client()
        # Typo query finds Onion without polluting with unrelated items
        typo_resp = client.get("/api/search/?q=onoin")
        self.assertEqual(typo_resp.status_code, 200)
        self.assertIn("Fresh Red Onion 1 kg", [r["name"] for r in typo_resp.json()["results"]])

        # Unrelated query returns 0 results cleanly instead of dumping unrelated products
        gibberish_resp = client.get("/api/search/?q=zzqxmnvbn12345")
        self.assertEqual(gibberish_resp.status_code, 200)
        self.assertEqual(gibberish_resp.json()["total"], 0)
        self.assertEqual(gibberish_resp.json()["results"], [])

        # Category filter prevents non-matching categories from appearing
        filtered = client.get(f"/api/search/?q=pyaaz&category={self.care_cat.slug}")
        self.assertEqual(filtered.status_code, 200)
        self.assertEqual(filtered.json()["total"], 0)

        # Admin-added custom SearchSynonym works dynamically
        SearchSynonym.objects.create(canonical_term="soap", aliases="sabun, साबुन")
        soap_resp = client.get("/api/search/?q=साबुन")
        self.assertEqual(soap_resp.status_code, 200)
        self.assertIn("Gentle Bathing Soap Pack", [r["name"] for r in soap_resp.json()["results"]])

    def test_product_cards_and_conditional_food_details_do_not_fabricate(self):
        client = Client()
        # Non-food product renders specs (brand/pack/pieces) WITHOUT food/FSSAI card
        soap_detail = client.get(f"/product/{self.soap.id}/")
        self.assertEqual(soap_detail.status_code, 200)
        self.assertContains(soap_detail, "PureCare")
        self.assertContains(soap_detail, "4 x 75g")
        self.assertContains(soap_detail, "4 pcs")
        self.assertNotContains(soap_detail, "FSSAI Licence No.")

        # Food product renders real label metadata cleanly
        onion_detail = client.get(f"/product/{self.onion.id}/")
        self.assertEqual(onion_detail.status_code, 200)
        self.assertContains(onion_detail, "Food &amp; Label Information")
        self.assertContains(onion_detail, "Vegetarian")
        self.assertContains(onion_detail, "10012011000999")
        self.assertContains(onion_detail, "Fresh red onions")

        # Shop card displays brand, pack size, pieces, and wishlist heart
        shop_resp = client.get(f"/shop/?category={self.veg_cat.slug}")
        self.assertEqual(shop_resp.status_code, 200)
        self.assertContains(shop_resp, "Kanpur Farm")
        self.assertContains(shop_resp, "10 pcs")
        self.assertContains(shop_resp, f'data-wishlist-product-id="{self.onion.id}"')


class SmartSearchMultilingualTypoTests(TestCase):
    """Verify Phase 2 English, Hindi, Hinglish, and spelling-tolerance queries without false positives."""

    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        self.veg_cat = Category.objects.create(name="Vegetables Phase2", slug="veg-phase2", is_active=True)
        self.hh_cat = Category.objects.create(name="Household Phase2", slug="household-phase2", is_active=True)

        self.onion = Product.objects.create(
            name="Onion", category=self.veg_cat.name, category_ref=self.veg_cat,
            price=Decimal("40.00"), stock=50, is_active=True, approval_status="approved",
        )
        self.tomato = Product.objects.create(
            name="Tomatoes", category=self.veg_cat.name, category_ref=self.veg_cat,
            price=Decimal("35.00"), stock=50, is_active=True, approval_status="approved",
        )
        self.potato = Product.objects.create(
            name="Potato", category=self.veg_cat.name, category_ref=self.veg_cat,
            price=Decimal("30.00"), stock=50, is_active=True, approval_status="approved",
        )
        # Regression traps that previously matched 'alu' substring
        self.foil = Product.objects.create(
            name="Freshwrapp Aluminium Kitchen Foil", category=self.hh_cat.name, category_ref=self.hh_cat,
            price=Decimal("120.00"), stock=20, is_active=True, approval_status="approved",
        )
        self.value_pad = Product.objects.create(
            name="Whisper Choice Super Saver Pack", category=self.hh_cat.name, category_ref=self.hh_cat,
            description="Great value daily essentials pack",
            price=Decimal("150.00"), stock=20, is_active=True, approval_status="approved",
        )

    def test_required_multilingual_and_typo_queries_and_suggestions_api(self):
        client = Client()
        cases = {
            "onion": "Onion",
            "onions": "Onion",
            "pyaaz": "Onion",
            "pyaz": "Onion",
            "piyaaaz": "Onion",
            "tomato": "Tomatoes",
            "tamatar": "Tomatoes",
            "potato": "Potato",
            "aloo": "Potato",
            "प्याज": "Onion",
            "टमाटर": "Tomatoes",
            "आलू": "Potato",
        }
        for q, expected_name in cases.items():
            res = client.get("/api/search/", {"q": q})
            self.assertEqual(res.status_code, 200, f"Search API failed for {q}")
            names = [item["name"] for item in res.json()["results"]]
            self.assertIn(expected_name, names, f"Expected '{expected_name}' for query '{q}', got {names}")
            if q == "aloo":
                self.assertNotIn("Freshwrapp Aluminium Kitchen Foil", names)
                self.assertNotIn("Whisper Choice Super Saver Pack", names)

            sugg_res = client.get("/api/search/suggestions/", {"q": q})
            self.assertEqual(sugg_res.status_code, 200)
            sugg_names = [item["name"] for item in sugg_res.json().get("products", [])]
            self.assertIn(expected_name, sugg_names, f"Suggestions missing '{expected_name}' for '{q}'")

            shop_res = client.get("/shop/", {"search": q})
            self.assertEqual(shop_res.status_code, 200)
            self.assertContains(shop_res, expected_name)
            if q == "aloo":
                self.assertNotContains(shop_res, "Freshwrapp Aluminium Kitchen Foil")
                self.assertNotContains(shop_res, "Whisper Choice Super Saver Pack")

    def test_related_multiword_fallback_in_website_and_admin(self):
        from django.contrib.auth.models import User

        p1 = Product.objects.create(
            name="Britannia Good Day Butter Cookies",
            brand="Britannia",
            category=self.hh_cat.name,
            category_ref=self.hh_cat,
            price=Decimal("30.00"),
            stock=25,
            is_active=True,
            approval_status="approved",
        )
        p2 = Product.objects.create(
            name="Marie Gold Biscuits",
            brand="Britannia",
            category=self.hh_cat.name,
            category_ref=self.hh_cat,
            price=Decimal("20.00"),
            stock=15,
            is_active=True,
            approval_status="approved",
        )
        client = Client()

        # Website API + SSR search should return related Britannia products instead of empty results
        api_res = client.get("/api/search/", {"q": "Britannia Choco Bakes"})
        self.assertEqual(api_res.status_code, 200)
        api_names = [item["name"] for item in api_res.json()["results"]]
        self.assertIn(p1.name, api_names)
        self.assertIn(p2.name, api_names)
        self.assertNotIn("Onion", api_names)

        ssr_res = client.get("/search/", {"q": "Britannia Choco Bakes"})
        self.assertEqual(ssr_res.status_code, 200)
        self.assertContains(ssr_res, p1.name)
        self.assertContains(ssr_res, p2.name)

        # Admin changelist search should also return related Britannia products instead of 0 results
        admin_user = User.objects.create_superuser("search_admin", "search_admin@example.com", "AdminPass123!")
        client.force_login(admin_user)
        admin_res = client.get("/admin/products/product/", {"q": "Britannia Choco Bakes"})
        self.assertEqual(admin_res.status_code, 200)
        self.assertContains(admin_res, p1.name)
        self.assertContains(admin_res, p2.name)
        self.assertNotContains(admin_res, "0 products")


class Stage4DeltaSyncSafetyTests(TestCase):
    """Verify sync_initial_data.run_sync is delta-only, idempotent, and preserves existing valid data."""

    def test_delta_sync_preserves_valid_refs_positive_original_price_and_skips_saves(self):
        from sync_initial_data import run_sync

        custom_cat = Category.objects.create(name="Custom Gourmet", slug="custom-gourmet", is_active=True)
        custom_sub = Subcategory.objects.create(category=custom_cat, name="Artisan Oils", is_active=True)
        product = Product.objects.create(
            name="Cold Pressed Olive Oil",
            category=custom_cat.name,
            subcategory=custom_sub.name,
            category_ref=custom_cat,
            subcategory_ref=custom_sub,
            price=Decimal("499.00"),
            original_price=Decimal("650.00"),
            stock=12,
            is_active=True,
            approval_status="approved",
        )

        # Ensure initial setup is idempotent and zero-write for already-clean products
        orig_save = Product.save
        with patch.object(Product, "save", autospec=True, side_effect=orig_save) as spy_save:
            run_sync()
            self.assertEqual(spy_save.call_count, 0)

        product.refresh_from_db()
        self.assertEqual(product.category_ref_id, custom_cat.id)
        self.assertEqual(product.subcategory_ref_id, custom_sub.id)
        self.assertEqual(product.original_price, Decimal("650.00"))
        self.assertTrue(Category.objects.filter(name="Groceries").exists())
        self.assertIsNotNone(StoreSetting.get_settings())
        self.assertTrue(HeroBanner.objects.exists())
        self.assertTrue(FAQItem.objects.exists())

    def test_delta_sync_backfills_missing_fields_deterministically_and_repeats_as_noop(self):
        from sync_initial_data import run_sync

        cat = Category.objects.create(name="Organic Snacks", slug="organic-snacks", is_active=True)
        sub = Subcategory.objects.create(category=cat, name="Roasted Seeds", is_active=True)
        legacy_item = Product.objects.create(
            name="Pumpkin Seeds Pack",
            category="organic snacks",
            subcategory="roasted seeds",
            price=Decimal("180.00"),
            original_price=Decimal("220.00"),
            stock=25,
            is_active=True,
            approval_status="approved",
        )
        # Simulate unlinked legacy row / missing original_price via direct queryset update
        Product.objects.filter(pk=legacy_item.pk).update(
            category_ref=None,
            subcategory_ref=None,
            original_price=Decimal("0.00"),
        )

        orig_save = Product.save
        with patch.object(Product, "save", autospec=True, side_effect=orig_save) as spy_save:
            run_sync()
            self.assertEqual(spy_save.call_count, 1)

        legacy_item.refresh_from_db()
        self.assertEqual(legacy_item.category_ref_id, cat.id)
        self.assertEqual(legacy_item.subcategory_ref_id, sub.id)
        self.assertEqual(legacy_item.original_price, Decimal("180.00"))

        # Second invocation must be an exact no-op
        with patch.object(Product, "save", autospec=True, side_effect=orig_save) as spy_save_repeat:
            run_sync()
            self.assertEqual(spy_save_repeat.call_count, 0)

    def test_delta_sync_prevents_case_duplicates_and_cleans_existing_seed_duplicates(self):
        from sync_initial_data import run_sync

        # Admin renamed core categories to ALL-CAPS on production
        for cname in ("Daily Essentials", "Groceries", "Personal Care", "Period Care", "Safety"):
            Category.objects.filter(name__iexact=cname).update(name=cname.upper())
        daily = Category.objects.get(name="DAILY ESSENTIALS")
        groceries = Category.objects.get(name="GROCERIES")

        # Simulate an accidental Title-Case duplicate created by earlier case-sensitive sync
        dup_daily = Category.objects.create(name="Daily Essentials", slug="daily-essentials-1", is_active=True)
        prod = Product.objects.create(
            name="All-Caps Soap",
            category=daily.name,
            category_ref=dup_daily,
            price=Decimal("40.00"),
            original_price=Decimal("45.00"),
            stock=10,
            is_active=True,
            approval_status="approved",
        )

        run_sync()

        self.assertEqual(Category.objects.filter(name__iexact="Daily Essentials").count(), 1)
        self.assertEqual(Category.objects.filter(name__iexact="Groceries").count(), 1)
        self.assertTrue(Category.objects.filter(pk=daily.pk, name="DAILY ESSENTIALS").exists())
        self.assertTrue(Category.objects.filter(pk=groceries.pk, name="GROCERIES").exists())
        self.assertFalse(Category.objects.filter(pk=dup_daily.pk).exists())
        prod.refresh_from_db()
        self.assertEqual(prod.category_ref_id, daily.id)


class Stage4Migration0024SafetyTests(TransactionTestCase):
    """Verify products.0024 forward/reverse behavior in isolated test DB without deleting admin records."""

    def test_migration_0024_noop_reverse_and_forward_idempotency(self):
        executor = MigrationExecutor(connection)
        try:
            executor.migrate([("products", "0023_searchsynonym")])
            executor.loader.build_graph()
            executor.migrate([("products", "0024_seed_multilingual_synonyms")])
            onion = SearchSynonym.objects.get(canonical_term="onion")
            onion.aliases = f"{onion.aliases}, kanda_custom"
            onion.save()

            custom_syn = SearchSynonym.objects.create(
                canonical_term="paneer",
                aliases="paneer, cottage cheese, पनीर",
                is_active=True,
            )

            # Reverse 0024 -> 0023 must be a safe noop that preserves both seeded & admin-created rows
            executor.loader.build_graph()
            executor.migrate([("products", "0023_searchsynonym")])

            self.assertTrue(SearchSynonym.objects.filter(pk=onion.pk).exists())
            self.assertIn("kanda_custom", SearchSynonym.objects.get(pk=onion.pk).aliases)
            self.assertTrue(SearchSynonym.objects.filter(pk=custom_syn.pk, canonical_term="paneer").exists())

            # Forward 0023 -> 0024 keeps existing customizations and ensures all 12 core synonyms exist
            executor.loader.build_graph()
            executor.migrate([("products", "0024_seed_multilingual_synonyms")])

            self.assertIn("kanda_custom", SearchSynonym.objects.get(canonical_term="onion").aliases)
            self.assertTrue(SearchSynonym.objects.filter(canonical_term="paneer").exists())
            self.assertGreaterEqual(SearchSynonym.objects.count(), 13)
        finally:
            executor.loader.build_graph()
            executor.migrate(executor.loader.graph.leaf_nodes("products"))


class AdminAutoPriceFromDiscountTests(TestCase):
    """Verify leaving Selling Price blank in Admin auto-calculates Price from MRP + Discount."""

    def setUp(self):
        self.cat = Category.objects.create(name="Discount Auto Test", slug="discount-auto-test", is_active=True)

    def test_admin_form_calculates_price_from_original_price_and_percentage_when_price_left_blank(self):
        from products.admin import ProductAdminForm

        form = ProductAdminForm(
            data={
                "name": "Auto Discount Tea 500g",
                "category": "Groceries",
                "category_ref": str(self.cat.id),
                "product_type": "simple",
                "variant_display_style": "colour",
                "unit_type": "weight",
                "unit": "g",
                "original_price": "500.00",
                "price": "",
                "discount_enabled": "on",
                "discount_type": "percentage",
                "discount_value": "20.00",
                "stock": "15",
                "is_available": "on",
                "is_active": "on",
                "approval_status": "approved",
            }
        )
        self.assertTrue(form.is_valid(), form.errors.as_json())
        self.assertEqual(form.cleaned_data["price"], Decimal("400.00"))
        saved = form.save()
        saved.refresh_from_db()
        self.assertEqual(saved.price, Decimal("400.00"))
        self.assertEqual(saved.original_price, Decimal("500.00"))
        self.assertTrue(saved.discount_enabled)
        self.assertEqual(saved.discount_percentage, 20)

    def test_admin_form_calculates_price_from_fixed_discount_when_price_left_blank(self):
        from products.admin import ProductAdminForm

        form = ProductAdminForm(
            data={
                "name": "Auto Fixed Discount Honey",
                "category": "Groceries",
                "category_ref": str(self.cat.id),
                "product_type": "simple",
                "variant_display_style": "colour",
                "unit_type": "weight",
                "unit": "g",
                "original_price": "500.00",
                "price": "",
                "discount_enabled": "on",
                "discount_type": "fixed",
                "discount_value": "75.00",
                "stock": "10",
                "is_available": "on",
                "is_active": "on",
                "approval_status": "approved",
            }
        )
        self.assertTrue(form.is_valid(), form.errors.as_json())
        saved = form.save()
        saved.refresh_from_db()
        self.assertEqual(saved.price, Decimal("425.00"))
        self.assertEqual(saved.discount_type, "fixed")

    def test_product_model_save_auto_calculates_price_when_omitted(self):
        prod = Product.objects.create(
            name="Model Auto Price Pack",
            category=self.cat.name,
            category_ref=self.cat,
            original_price=Decimal("200.00"),
            price=None,
            discount_enabled=True,
            discount_type="percentage",
            discount_value=Decimal("25.00"),
            stock=5,
            is_active=True,
            approval_status="approved",
        )
        prod.refresh_from_db()
        self.assertEqual(prod.price, Decimal("150.00"))


class VariantMultiImageTests(TestCase):
    """Verify multiple images per ProductVariant in models, Admin widget, and product detail storefront."""

    def setUp(self):
        from django.contrib.auth import get_user_model
        from products.models import ProductSize, ProductVariant, ProductVariantImage

        User = get_user_model()
        self.admin_user = User.objects.create_superuser("var_admin", "var_admin@tipsycart.in", "StrongPass!2026A")
        self.cat = Category.objects.create(name="Variant Gallery Test", slug="variant-gallery-test", is_active=True)
        self.product = Product.objects.create(
            name="Organic Trail Mix",
            category=self.cat.name,
            category_ref=self.cat,
            product_type="variable",
            unit_type="weight",
            price=Decimal("250.00"),
            original_price=Decimal("300.00"),
            stock=20,
            is_active=True,
            approval_status="approved",
        )
        self.size = ProductSize.objects.create(product=self.product, name="500 g", display_order=1)
        self.variant = ProductVariant.objects.create(
            product=self.product,
            size=self.size,
            variant_name="500 g Pack",
            price=Decimal("250.00"),
            original_price=Decimal("300.00"),
            stock=12,
            is_active=True,
        )
        self.ProductVariantImage = ProductVariantImage

    def test_variant_multiple_images_ordering_and_product_detail_serialization(self):
        img1 = self.ProductVariantImage.objects.create(
            variant=self.variant,
            image_url="https://res.cloudinary.com/demo/image/upload/pack-side.jpg",
            display_order=2,
            is_primary=False,
        )
        img2 = self.ProductVariantImage.objects.create(
            variant=self.variant,
            image_url="https://res.cloudinary.com/demo/image/upload/pack-front.jpg",
            display_order=1,
            is_primary=True,
        )
        img3 = self.ProductVariantImage.objects.create(
            variant=self.variant,
            image_url="https://res.cloudinary.com/demo/image/upload/pack-back.jpg",
            display_order=3,
            is_primary=False,
        )

        all_imgs = self.variant.get_all_images()
        self.assertEqual(len(all_imgs), 3)
        self.assertEqual(all_imgs[0]["id"], img2.id)
        self.assertIn("pack-front.jpg", self.variant.get_image_url())
        self.assertTrue(all("f_auto,q_auto" in i["url"] for i in all_imgs))
        self.assertEqual([i["id"] for i in all_imgs], [img2.id, img1.id, img3.id])

        resp = Client().get(f"/product/{self.product.id}/", HTTP_HOST="tipsycart.in")
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode("utf-8")
        self.assertIn("pack-front.jpg", html)
        self.assertIn("pack-side.jpg", html)
        self.assertIn("pack-back.jpg", html)

    def test_admin_renders_variant_multi_image_widget_and_uploads_multiple_files(self):
        import tempfile
        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.test import override_settings

        tiny_png = (
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
            b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc`\x00\x00"
            b"\x00\x02\x00\x01H\xaf\xa4q\x00\x00\x00\x00IEND\xaeB`\x82"
        )
        client = Client()
        client.force_login(self.admin_user)
        sess = client.session
        sess["admin_mfa_verified_uid"] = self.admin_user.pk
        sess.save()

        change_url = f"/admin/products/product/{self.product.id}/change/"
        get_resp = client.get(change_url, HTTP_HOST="tipsycart.in")
        self.assertEqual(get_resp.status_code, 200)
        self.assertContains(get_resp, "tc-vim-upload-btn")

        f1 = SimpleUploadedFile("var_one.png", tiny_png, content_type="image/png")
        f2 = SimpleUploadedFile("var_two.png", tiny_png, content_type="image/png")
        post_data = {
            "name": self.product.name,
            "category": self.cat.name,
            "category_ref": str(self.cat.id),
            "product_type": "variable",
            "unit_type": "weight",
            "original_price": "300.00",
            "price": "",
            "discount_enabled": "on",
            "discount_type": "percentage",
            "discount_value": "10.00",
            "stock": "20",
            "is_available": "on",
            "is_active": "on",
            "approval_status": "approved",
            "variant_display_style": "colour",
            "gallery_images-TOTAL_FORMS": "0",
            "gallery_images-INITIAL_FORMS": "0",
            "gallery_images-MIN_NUM_FORMS": "0",
            "gallery_images-MAX_NUM_FORMS": "1000",
            "colours-TOTAL_FORMS": "0",
            "colours-INITIAL_FORMS": "0",
            "colours-MIN_NUM_FORMS": "0",
            "colours-MAX_NUM_FORMS": "1000",
            "sizes-TOTAL_FORMS": "1",
            "sizes-INITIAL_FORMS": "1",
            "sizes-MIN_NUM_FORMS": "0",
            "sizes-MAX_NUM_FORMS": "1000",
            "sizes-0-id": str(self.size.id),
            "sizes-0-product": str(self.product.id),
            "sizes-0-name": self.size.name,
            "sizes-0-display_order": "1",
            "sizes-0-is_active": "on",
            "variants-TOTAL_FORMS": "1",
            "variants-INITIAL_FORMS": "1",
            "variants-MIN_NUM_FORMS": "0",
            "variants-MAX_NUM_FORMS": "1000",
            "variants-0-id": str(self.variant.id),
            "variants-0-product": str(self.product.id),
            "variants-0-size": str(self.size.id),
            "variants-0-variant_name": self.variant.variant_name,
            "variants-0-original_price": "300.00",
            "variants-0-price": "250.00",
            "variants-0-stock": "12",
            "variants-0-sku": self.variant.sku,
            "variants-0-is_active": "on",
            "variant_bulk_files_variants-0": [f1, f2],
        }
        with tempfile.TemporaryDirectory() as tmp_media:
            with override_settings(
                MEDIA_ROOT=tmp_media,
                STORAGES={
                    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
                    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
                },
            ):
                post_resp = client.post(change_url, data=post_data, HTTP_HOST="tipsycart.in")
                self.assertEqual(post_resp.status_code, 302)

        self.product.refresh_from_db()
        self.assertEqual(self.product.price, Decimal("270.00"))
        self.assertEqual(self.variant.images.count(), 2)
        self.assertEqual(self.variant.images.filter(is_primary=True).count(), 1)


class AdminPanelProductSearchTests(TestCase):
    """Verify Admin, Inventory, Portal, and API product search across case, partial, multi-word, SKU, barcode, and empty/no-match queries."""

    def setUp(self):
        from django.contrib.auth import get_user_model
        from rest_framework.authtoken.models import Token
        from rest_framework.test import APIClient
        from products.models import ProductColour, ProductSize, ProductVariant
        from staff_portal.models import StaffProfile
        from vendors.models import Shop, VendorProfile

        cache.clear()
        User = get_user_model()
        self.admin_user = User.objects.create_superuser("admin_search", "admin_search@tipsycart.in", "StrongPass!2026S")
        self.customer_user = User.objects.create_user("cust_search", "cust_search@tipsycart.in", "CustPass!2026S")

        self.dairy_cat = Category.objects.create(name="Dairy & Bakery", slug="dairy-bakery-search", is_active=True, approval_status="approved")
        self.butter_sub = Subcategory.objects.create(category=self.dairy_cat, name="Farm Butter", slug="farm-butter-search", is_active=True, approval_status="approved")

        self.butter = Product.objects.create(
            name="Amul Pasteurised Butter 500g",
            brand="Amul",
            product_number="SKU-AMUL-500",
            barcode="8901262010016",
            category=self.dairy_cat.name,
            subcategory=self.butter_sub.name,
            category_ref=self.dairy_cat,
            subcategory_ref=self.butter_sub,
            product_type="simple",
            price=Decimal("275.00"),
            original_price=Decimal("285.00"),
            stock=18,
            is_active=True,
            approval_status="approved",
        )
        self.rusk = Product.objects.create(
            name="Britannia Toastea Premium Bake Rusk",
            brand="Britannia",
            product_number="SKU-RUSK-200",
            barcode="8901063010123",
            category="Snacks & Biscuits",
            category_ref=self.dairy_cat,
            product_type="variable",
            price=Decimal("45.00"),
            original_price=Decimal("50.00"),
            stock=12,
            is_active=True,
            approval_status="approved",
        )
        self.size_200 = ProductSize.objects.create(product=self.rusk, name="200 g Family Pack", display_order=1)
        self.colour_gold = ProductColour.objects.create(product=self.rusk, name="Golden Roast", color_code="#d4a373", display_order=1)
        self.variant_200 = ProductVariant.objects.create(
            product=self.rusk,
            size=self.size_200,
            colour=self.colour_gold,
            variant_name="200 g Roasted Rusk",
            sku="VAR-RUSK-200G",
            barcode="8901063999001",
            price=Decimal("45.00"),
            original_price=Decimal("50.00"),
            stock=12,
            is_active=True,
        )

        # Vendor & Staff setup
        self.shop = Shop.objects.create(name="Kanpur Search Mart", city="Kanpur", pincode="208001")
        self.vendor_user = User.objects.create_user("vendor_search_u", "vendor_search@tipsycart.in", "VendorPass!123")
        self.vendor = VendorProfile.objects.create(
            user=self.vendor_user,
            shop=self.shop,
            full_name="Vendor Search Owner",
            phone="9876543211",
            status="active",
            can_view_products=True,
        )
        self.pending_vendor_item = Product.objects.create(
            name="Desi Cow Bilona Ghee 1L",
            brand="Kanpur Pure",
            product_number="VND-GHEE-1L",
            barcode="8909998887771",
            category=self.dairy_cat.name,
            category_ref=self.dairy_cat,
            vendor=self.vendor,
            price=Decimal("850.00"),
            original_price=Decimal("950.00"),
            stock=5,
            is_active=False,
            approval_status="pending",
        )

        self.staff_user = User.objects.create_user("staff_search_u", "staff_search@tipsycart.in", "StaffPass!123")
        self.staff = StaffProfile.objects.create(
            user=self.staff_user,
            full_name="Staff Search User",
            phone="9876543212",
            role="product_manager",
            is_active=True,
            can_view_products=True,
            can_manage_inventory=True,
        )

        self.admin_token = Token.objects.create(user=self.admin_user)
        self.staff_token = Token.objects.create(user=self.staff_user)
        self.vendor_token = Token.objects.create(user=self.vendor_user)
        self.APIClient = APIClient

    def tearDown(self):
        cache.clear()

    def _login_admin(self, client):
        client.force_login(self.admin_user)
        sess = client.session
        sess["admin_mfa_verified_uid"] = self.admin_user.pk
        sess.save()

    def test_admin_changelist_search_case_partial_multiword_spaces_fields_and_no_results(self):
        client = Client()
        self._login_admin(client)

        matching_queries = [
            ("AMUL", self.butter.name),
            ("amul", self.butter.name),
            ("pasteur", self.butter.name),
            ("  amul    butter  ", self.butter.name),
            ("500g pasteurised amul", self.butter.name),
            ("sku-amul-500", self.butter.name),
            ("8901262010016", self.butter.name),
            ("farm butter", self.butter.name),
            ("VAR-RUSK-200G", self.rusk.name),
            ("8901063999001", self.rusk.name),
            ("golden roast", self.rusk.name),
            ("200 g family", self.rusk.name),
            (f"#{self.butter.id}", self.butter.name),
            (f"TC-PRD-{self.rusk.id}", self.rusk.name),
            ("Britannia Choco Bakes", self.rusk.name),
        ]
        for query, expected_name in matching_queries:
            resp = client.get("/admin/products/product/", {"q": query}, HTTP_HOST="tipsycart.in")
            self.assertEqual(resp.status_code, 200, f"Admin search failed for {query!r}")
            self.assertContains(resp, expected_name, msg_prefix=f"Missing {expected_name} for {query!r}")

        # Empty / whitespace query returns HTTP 200 with catalog products
        empty_resp = client.get("/admin/products/product/", {"q": "   "}, HTTP_HOST="tipsycart.in")
        self.assertEqual(empty_resp.status_code, 200)
        self.assertContains(empty_resp, self.butter.name)

        # Unrelated query returns HTTP 200 and 0 products without error
        none_resp = client.get("/admin/products/product/", {"q": "zzqxmnvbn99999"}, HTTP_HOST="tipsycart.in")
        self.assertEqual(none_resp.status_code, 200)
        self.assertContains(none_resp, "0 products")

        # Special chars in quick filter links are properly URL-encoded
        amp_resp = client.get("/admin/products/product/", {"q": "Dairy & Bakery"}, HTTP_HOST="tipsycart.in")
        self.assertEqual(amp_resp.status_code, 200)
        self.assertContains(amp_resp, self.butter.name)
        self.assertContains(amp_resp, "q=Dairy%20%26%20Bakery")

        # Explicit sorting + quick filter alongside search works cleanly
        sorted_resp = client.get(
            "/admin/products/product/",
            {"q": "butter", "quick_filter": "simple", "o": "3"},
            HTTP_HOST="tipsycart.in",
        )
        self.assertEqual(sorted_resp.status_code, 200)
        self.assertContains(sorted_resp, self.butter.name)

        # Non-staff user cannot access admin changelist
        non_admin = Client()
        non_admin.force_login(self.customer_user)
        blocked = non_admin.get("/admin/products/product/", {"q": "amul"}, HTTP_HOST="tipsycart.in")
        self.assertEqual(blocked.status_code, 302)

    def test_admin_search_preserves_order_item_sales_aggregates_with_variants(self):
        from orders.models import Order, OrderItem
        from products.models import ProductSize, ProductVariant

        s2 = ProductSize.objects.create(product=self.rusk, name="400 g Mega Pack", display_order=2)
        ProductVariant.objects.create(
            product=self.rusk,
            size=s2,
            variant_name="400 g Rusk Pack",
            sku="VAR-RUSK-400G",
            price=Decimal("85.00"),
            original_price=Decimal("95.00"),
            stock=6,
            is_active=True,
        )
        order = Order.objects.create(
            user=self.customer_user,
            full_name="Test Buyer",
            phone="9876543210",
            address="Geeta Nagar",
            city="Kanpur",
            state="Uttar Pradesh",
            pincode="208025",
            total_amount=Decimal("90.00"),
            payment_method="COD",
            status="Delivered",
        )
        OrderItem.objects.create(
            order=order,
            product=self.rusk,
            variant=self.variant_200,
            variant_name="200 g Roasted Rusk",
            variant_sku="VAR-RUSK-200G",
            product_name=self.rusk.name,
            price=Decimal("45.00"),
            quantity=2,
        )

        client = Client()
        self._login_admin(client)
        resp = client.get("/admin/products/product/", {"q": "RUSK"}, HTTP_HOST="tipsycart.in")
        self.assertEqual(resp.status_code, 200)
        obj_list = list(resp.context["cl"].result_list)
        rusk_row = next(p for p in obj_list if p.pk == self.rusk.pk)
        self.assertEqual(rusk_row.units_sold_annotated, 2)

    def test_inventory_portal_and_api_product_search(self):
        from products.services.portal_catalog_ui import portal_catalog_search

        client = Client()
        self._login_admin(client)

        # Admin Inventory search supports multi-word, case-insensitive, barcode & bad category safety
        inv_ok = client.get("/admin/inventory/", {"q": "  amul   butter ", "category": "invalid-id"}, HTTP_HOST="tipsycart.in")
        self.assertEqual(inv_ok.status_code, 200)
        self.assertContains(inv_ok, self.butter.name)

        inv_bar = client.get("/admin/inventory/", {"q": "8901063999001"}, HTTP_HOST="tipsycart.in")
        self.assertEqual(inv_bar.status_code, 200)
        self.assertContains(inv_bar, self.rusk.name)

        inv_none = client.get("/admin/inventory/", {"q": "nomatch_xyz_999"}, HTTP_HOST="tipsycart.in")
        self.assertEqual(inv_none.status_code, 200)
        self.assertNotContains(inv_none, self.butter.name)

        # Shared portal catalog search finds pending vendor items with multi-word & extra spaces
        pending_hits = portal_catalog_search("  BILONA   cow ghee ")
        self.assertTrue(any(item["id"] == self.pending_vendor_item.id for item in pending_hits))
        self.assertEqual(portal_catalog_search("zzznomatch999"), [])

        # Staff portal products view
        staff_client = Client()
        staff_client.force_login(self.staff_user)
        staff_res = staff_client.get("/staff/products/", {"q": "  pasteurised   AMUL "})
        self.assertEqual(staff_res.status_code, 200)
        self.assertContains(staff_res, self.butter.name)

        # Vendor portal products view preserves ownership & searches flexibly
        vendor_client = Client()
        vendor_client.force_login(self.vendor_user)
        vendor_res = vendor_client.get("/vendor/products/", {"q": "  bilona  GHEE "})
        self.assertEqual(vendor_res.status_code, 200)
        self.assertContains(vendor_res, self.pending_vendor_item.name)
        self.assertNotContains(vendor_res, self.butter.name)

        # REST APIs: /api/admin/product-submissions/?q=, /api/staff/products/?q=, /api/vendor/products/?q=
        api = self.APIClient()
        self.assertIn(api.get("/api/admin/product-submissions/?q=bilona").status_code, (401, 403))

        api.credentials(HTTP_AUTHORIZATION=f"Token {self.admin_token.key}")
        admin_api = api.get("/api/admin/product-submissions/", {"q": "  cow   bilona "})
        self.assertEqual(admin_api.status_code, 200)
        self.assertEqual([item["id"] for item in admin_api.json()["submissions"]], [self.pending_vendor_item.id])

        api.credentials(HTTP_AUTHORIZATION=f"Token {self.staff_token.key}")
        staff_api = api.get("/api/staff/products/", {"q": "VAR-RUSK-200G"})
        self.assertEqual(staff_api.status_code, 200)
        self.assertEqual([item["id"] for item in staff_api.json()["products"]], [self.rusk.id])

        api.credentials(HTTP_AUTHORIZATION=f"Token {self.vendor_token.key}")
        vendor_api = api.get("/api/vendor/products/", {"q": "8909998887771"})
        self.assertEqual(vendor_api.status_code, 200)
        self.assertEqual([item["id"] for item in vendor_api.json()["products"]], [self.pending_vendor_item.id])


class AdminImageReplaceAndDashboardUserTests(TestCase):
    def setUp(self):
        import shutil
        import tempfile
        from django.conf import settings
        from django.contrib.auth import get_user_model
        from django.test import override_settings

        self._tmpdir = tempfile.mkdtemp(prefix="tc_admin_img_test_")
        self._override = override_settings(
            MEDIA_ROOT=self._tmpdir,
            STORAGES={
                "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
                "staticfiles": settings.STORAGES["staticfiles"],
            },
            CLOUDINARY_STORAGE_ENABLED=False,
        )
        self._override.enable()
        self.addCleanup(self._override.disable)
        self.addCleanup(lambda: shutil.rmtree(self._tmpdir, ignore_errors=True))

        User = get_user_model()
        self.admin_user = User.objects.create_superuser(
            username="admin_img_tester",
            email="admin-img@tipsycart.in",
            password="StrongAdminPass!123",
        )
        self.customer_user = User.objects.create_user(
            username="regular_buyer_img",
            email="buyer-img@tipsycart.in",
            password="StrongBuyerPass!123",
        )
        self.category = Category.objects.create(
            name="Admin Img Test Cat",
            slug="admin-img-test-cat",
            is_active=True,
            image=self._png_file("cat_initial.png", (200, 40, 40)),
        )
        self.product = Product.objects.create(
            name="Admin Img Test Product",
            category=self.category.name,
            category_ref=self.category,
            price=Decimal("99.00"),
            original_price=Decimal("120.00"),
            stock=10,
            is_active=True,
            approval_status="approved",
            image=self._png_file("prod_initial.png", (40, 200, 40)),
        )

    @staticmethod
    def _png_file(filename: str, color=(120, 120, 200)):
        import io
        from PIL import Image
        from django.core.files.uploadedfile import SimpleUploadedFile

        buf = io.BytesIO()
        Image.new("RGB", (64, 64), color).save(buf, format="PNG")
        return SimpleUploadedFile(filename, buf.getvalue(), content_type="image/png")

    def _login_admin(self, client):
        client.force_login(self.admin_user)
        sess = client.session
        sess["admin_mfa_verified_uid"] = self.admin_user.pk
        sess.save()

    def _product_post_payload(self, **overrides):
        data = {
            "name": self.product.name,
            "product_number": "",
            "barcode": "",
            "brand": "",
            "description": "",
            "category_ref": str(self.category.id),
            "subcategory_ref": "",
            "product_type": "simple",
            "variant_display_style": "colour",
            "unit_type": "none",
            "unit": "",
            "unit_value": "",
            "pack_size": "",
            "pieces_count": "",
            "original_price": "120.00",
            "price": "99.00",
            "discount_enabled": "on",
            "discount_type": "percentage",
            "discount_value": "17.50",
            "stock": "10",
            "is_available": "on",
            "image_url": "",
            "is_active": "on",
            "approval_status": "approved",
            "rejection_reason": "",
            "dietary_preference": "",
            "ingredients": "",
            "allergen_info": "",
            "storage_instructions": "",
            "manufacture_date": "",
            "best_before_info": "",
            "manufacturer_packer_details": "",
            "fssai_license_number": "",
            "gallery_images-TOTAL_FORMS": "0",
            "gallery_images-INITIAL_FORMS": "0",
            "gallery_images-MIN_NUM_FORMS": "0",
            "gallery_images-MAX_NUM_FORMS": "1000",
            "colours-TOTAL_FORMS": "0",
            "colours-INITIAL_FORMS": "0",
            "colours-MIN_NUM_FORMS": "0",
            "colours-MAX_NUM_FORMS": "1000",
            "sizes-TOTAL_FORMS": "0",
            "sizes-INITIAL_FORMS": "0",
            "sizes-MIN_NUM_FORMS": "0",
            "sizes-MAX_NUM_FORMS": "1000",
            "variants-TOTAL_FORMS": "0",
            "variants-INITIAL_FORMS": "0",
            "variants-MIN_NUM_FORMS": "0",
            "variants-MAX_NUM_FORMS": "1000",
        }
        data.update(overrides)
        return data

    def test_product_and_category_clear_and_replace_image_flows(self):
        import os
        from django.conf import settings

        client = Client()
        self._login_admin(client)
        prod_url = f"/admin/products/product/{self.product.id}/change/"

        # 1. Clear + Replacement upload submitted together -> replaces cleanly without contradiction error
        resp_both = client.post(
            prod_url,
            self._product_post_payload(
                **{
                    "image-clear": "on",
                    "image": self._png_file("prod_replaced_both.png", (10, 10, 220)),
                }
            ),
            HTTP_HOST="tipsycart.in",
        )
        self.assertEqual(resp_both.status_code, 302)
        self.product.refresh_from_db()
        self.assertIn("prod_replaced_both", self.product.image.name)

        # 2. Clear only + Save and continue editing, then upload replacement + Save
        resp_clear = client.post(
            prod_url,
            self._product_post_payload(**{"image-clear": "on", "_continue": "Save and continue editing"}),
            HTTP_HOST="tipsycart.in",
        )
        self.assertEqual(resp_clear.status_code, 302)
        self.product.refresh_from_db()
        self.assertEqual(self.product.image.name, "")

        resp_upload = client.post(
            prod_url,
            self._product_post_payload(image=self._png_file("prod_after_clear.png", (220, 220, 10))),
            HTTP_HOST="tipsycart.in",
        )
        self.assertEqual(resp_upload.status_code, 302)
        self.product.refresh_from_db()
        self.assertIn("prod_after_clear", self.product.image.name)

        # 3. Direct replace without Clear checkbox
        resp_direct = client.post(
            prod_url,
            self._product_post_payload(image=self._png_file("prod_direct_replace.png", (90, 90, 90))),
            HTTP_HOST="tipsycart.in",
        )
        self.assertEqual(resp_direct.status_code, 302)
        self.product.refresh_from_db()
        self.assertIn("prod_direct_replace", self.product.image.name)

        # 4. Category Clear + Replacement upload submitted together -> replaces cleanly
        cat_url = f"/admin/products/category/{self.category.id}/change/"
        cat_resp = client.post(
            cat_url,
            {
                "name": self.category.name,
                "slug": self.category.slug,
                "description": "",
                "image-clear": "on",
                "image": self._png_file("cat_replaced_both.png", (180, 50, 180)),
                "image_url": "",
                "show_on_homepage": "on",
                "homepage_display_order": "0",
                "homepage_card_size": "medium",
                "homepage_display_style": "compact",
                "display_order": "0",
                "is_active": "on",
                "approval_status": "approved",
                "rejection_reason": "",
            },
            HTTP_HOST="tipsycart.in",
        )
        self.assertEqual(cat_resp.status_code, 302)
        self.category.refresh_from_db()
        self.assertIn("cat_replaced_both", self.category.image.name)

        # 5. Verify admin_dynamic.js includes Clear/File mutual-exclusion handlers
        js_path = os.path.join(settings.BASE_DIR, "products", "static", "products", "admin_dynamic.js")
        with open(js_path, "r", encoding="utf-8") as fh:
            js_src = fh.read()
        self.assertIn("clearCheckbox.checked = false", js_src)
        self.assertIn('fileInput.value = ""', js_src)
        self.assertIn('input[type="checkbox"][name$="-clear"]', js_src)

    def test_admin_index_handles_anonymous_and_deleted_user_orders_without_500(self):
        from orders.models import Order

        Order.objects.create(
            user=None,
            full_name="",
            phone="9876543210",
            address="Geeta Nagar",
            city="Kanpur",
            state="Uttar Pradesh",
            pincode="208025",
            total_amount=Decimal("150.00"),
            payment_method="COD",
            status="Pending",
        )
        Order.objects.create(
            user=None,
            full_name="Deleted Customer",
            phone="0000000000",
            address="[Deleted / Anonymized]",
            city="Kanpur",
            state="Uttar Pradesh",
            pincode="208025",
            total_amount=Decimal("240.00"),
            payment_method="COD",
            status="Delivered",
        )
        Order.objects.create(
            user=self.customer_user,
            full_name="",
            phone="9123456789",
            address="Kakadeo",
            city="Kanpur",
            state="Uttar Pradesh",
            pincode="208025",
            total_amount=Decimal("85.00"),
            payment_method="COD",
            status="Confirmed",
        )

        # Authenticated admin loads /admin/ cleanly with HTTP 200
        client = Client()
        self._login_admin(client)
        resp = client.get("/admin/", HTTP_HOST="tipsycart.in")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Guest")
        self.assertContains(resp, "Deleted Customer")
        self.assertContains(resp, self.customer_user.username)

        # Anonymous & non-staff users are redirected to admin login (permissions preserved)
        anon = Client()
        self.assertEqual(anon.get("/admin/", HTTP_HOST="tipsycart.in").status_code, 302)

        non_staff = Client()
        non_staff.force_login(self.customer_user)
        self.assertEqual(non_staff.get("/admin/", HTTP_HOST="tipsycart.in").status_code, 302)
