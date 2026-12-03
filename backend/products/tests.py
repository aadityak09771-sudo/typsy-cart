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


class Stage4Migration0024SafetyTests(TransactionTestCase):
    """Verify products.0024 forward/reverse behavior in isolated test DB without deleting admin records."""

    def test_migration_0024_noop_reverse_and_forward_idempotency(self):
        executor = MigrationExecutor(connection)
        try:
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
            executor.migrate([("products", "0024_seed_multilingual_synonyms")])
