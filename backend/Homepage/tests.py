from decimal import Decimal
from html import escape as html_escape
import json
import re
import xml.etree.ElementTree as ET
from unittest.mock import patch

from django.db import connection
from django.template.loader import render_to_string
from django.test import Client, RequestFactory, TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from django.contrib.auth import get_user_model
from django.core.cache import cache
from Homepage.models import FAQItem
from orders.models import Coupon, Order
from products.models import Category, Subcategory, Product, ProductColour, ProductSize, ProductVariant


class SitemapAndCanonicalSEOTests(TestCase):
    def setUp(self):
        self.active_cat = Category.objects.create(
            name="Personal Care SEO",
            slug="personal-care-seo",
            is_active=True,
            display_order=1,
        )
        self.inactive_cat = Category.objects.create(
            name="Hidden Category",
            slug="hidden-category",
            is_active=False,
            display_order=2,
        )
        self.active_sub = Subcategory.objects.create(
            category=self.active_cat,
            name="Bath Soaps SEO",
            slug="bath-soaps-seo",
            description="Gentle herbal bath soaps and body cleansing bars for daily care.",
            is_active=True,
            display_order=1,
        )
        self.inactive_sub = Subcategory.objects.create(
            category=self.active_cat,
            name="Hidden Subcategory",
            slug="hidden-subcategory",
            is_active=False,
            display_order=2,
        )
        self.active_product = Product.objects.create(
            name="Active Herbal Soap",
            category=self.active_cat.name,
            category_ref=self.active_cat,
            subcategory=self.active_sub.name,
            subcategory_ref=self.active_sub,
            price=Decimal("99.00"),
            stock=10,
            is_active=True,
            is_available=True,
        )
        self.inactive_product = Product.objects.create(
            name="Inactive Draft Soap",
            category=self.active_cat.name,
            category_ref=self.active_cat,
            price=Decimal("149.00"),
            stock=5,
            is_active=False,
            is_available=False,
        )

    def _parse_sitemap_locs(self, response):
        root = ET.fromstring(response.content)
        ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        return [
            elem.text
            for elem in root.findall("sm:url/sm:loc", ns)
            if elem.text
        ]

    @patch.dict("os.environ", {"RENDER_EXTERNAL_HOSTNAME": "typsy-cart.onrender.com"}, clear=False)
    def test_sitemap_uses_canonical_domain_even_when_render_host_env_set(self):
        response = self.client.get("/sitemap.xml", HTTP_HOST="typsy-cart.onrender.com")
        self.assertEqual(response.status_code, 200)
        self.assertIn("application/xml", response["Content-Type"])
        body = response.content.decode("utf-8")
        self.assertNotIn("onrender.com", body)

        locs = self._parse_sitemap_locs(response)
        self.assertGreater(len(locs), 0)
        for loc in locs:
            self.assertTrue(
                loc.startswith("https://tipsycart.in/"),
                f"Expected canonical domain prefix in {loc}",
            )

    def test_sitemap_includes_all_public_routes_and_excludes_private_routes(self):
        response = self.client.get("/sitemap.xml", HTTP_HOST="tipsycart.in")
        self.assertEqual(response.status_code, 200)
        locs = self._parse_sitemap_locs(response)

        expected_static = [
            "https://tipsycart.in/",
            "https://tipsycart.in/shop/",
            "https://tipsycart.in/categories/",
            "https://tipsycart.in/about/",
            "https://tipsycart.in/contact/",
            "https://tipsycart.in/help-center/",
            "https://tipsycart.in/faqs/",
            "https://tipsycart.in/returns-refunds/",
            "https://tipsycart.in/privacy-policy/",
            "https://tipsycart.in/terms-conditions/",
            "https://tipsycart.in/shipping-delivery/",
        ]
        for url in expected_static:
            self.assertIn(url, locs)

        # Active category, subcategory, and product included
        self.assertIn("https://tipsycart.in/shop/?category=personal-care-seo", locs)
        self.assertIn(
            "https://tipsycart.in/shop/?category=personal-care-seo&subcategory=bath-soaps-seo",
            locs,
        )
        self.assertIn(f"https://tipsycart.in/product/{self.active_product.id}/", locs)

        # Inactive items excluded
        self.assertNotIn("https://tipsycart.in/shop/?category=hidden-category", locs)
        self.assertNotIn(
            "https://tipsycart.in/shop/?category=personal-care-seo&subcategory=hidden-subcategory",
            locs,
        )
        self.assertNotIn(f"https://tipsycart.in/product/{self.inactive_product.id}/", locs)

        # Private / non-indexable paths excluded
        excluded_fragments = [
            "/admin/",
            "/driver/",
            "/delivery/",
            "/accounts/",
            "/login/",
            "/register/",
            "/dashboard/",
            "/cart/",
            "/checkout/",
            "/track-order/",
            "/search/",
            "/orders/",
            "/api/",
        ]
        for loc in locs:
            for frag in excluded_fragments:
                self.assertNotIn(frag, loc, f"Private route {frag} leaked into sitemap: {loc}")

    def test_sitemap_includes_more_than_500_active_products(self):
        now = timezone.now()
        bulk_products = [
            Product(
                name=f"Bulk SEO Product {i}",
                category=self.active_cat.name,
                category_ref=self.active_cat,
                price=Decimal("50.00"),
                stock=5,
                is_active=True,
                is_available=True,
                created_at=now,
            )
            for i in range(510)
        ]
        created = Product.objects.bulk_create(bulk_products)
        response = self.client.get("/sitemap.xml", HTTP_HOST="tipsycart.in")
        locs = self._parse_sitemap_locs(response)
        product_locs = [u for u in locs if "/product/" in u]
        self.assertGreaterEqual(len(product_locs), 511)
        self.assertIn(f"https://tipsycart.in/product/{created[-1].id}/", locs)

    @patch.dict("os.environ", {"RENDER_EXTERNAL_HOSTNAME": "typsy-cart.onrender.com"}, clear=False)
    def test_robots_txt_canonical_sitemap_and_driver_disallow(self):
        response = self.client.get("/robots.txt", HTTP_HOST="tipsycart.in")
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/plain", response["Content-Type"])
        body = response.content.decode("utf-8")
        self.assertNotIn("onrender.com", body)
        self.assertIn("Sitemap: https://tipsycart.in/sitemap.xml", body)
        for disallowed in [
            "Disallow: /admin/",
            "Disallow: /driver/",
            "Disallow: /delivery/",
            "Disallow: /accounts/",
            "Disallow: /dashboard/",
            "Disallow: /checkout/",
            "Disallow: /cart/",
            "Disallow: /login/",
            "Disallow: /register/",
            "Disallow: /track-order/",
        ]:
            self.assertIn(disallowed, body)

    @patch.dict("os.environ", {"RENDER_EXTERNAL_HOSTNAME": "typsy-cart.onrender.com"}, clear=False)
    def test_public_templates_canonical_and_og_url_match_production_domain(self):
        routes_and_expected = [
            ("/", "https://tipsycart.in/"),
            ("/shop/", "https://tipsycart.in/shop/"),
            (
                "/shop/?category=personal-care-seo",
                "https://tipsycart.in/shop/?category=personal-care-seo",
            ),
            (
                "/shop/?category=personal-care-seo&subcategory=bath-soaps-seo",
                "https://tipsycart.in/shop/?category=personal-care-seo&subcategory=bath-soaps-seo",
            ),
            ("/categories/", "https://tipsycart.in/categories/"),
            ("/about/", "https://tipsycart.in/about/"),
            ("/contact/", "https://tipsycart.in/contact/"),
            ("/faqs/", "https://tipsycart.in/faqs/"),
            ("/help-center/", "https://tipsycart.in/help-center/"),
            (
                f"/product/{self.active_product.id}/",
                f"https://tipsycart.in/product/{self.active_product.id}/",
            ),
            (
                f"/products/{self.active_product.id}/",
                f"https://tipsycart.in/product/{self.active_product.id}/",
            ),
        ]
        for host in ["tipsycart.in", "www.tipsycart.in", "typsy-cart.onrender.com"]:
            for path, expected in routes_and_expected:
                resp = self.client.get(path, HTTP_HOST=host)
                self.assertEqual(resp.status_code, 200, f"{path} failed on host {host}")
                html = resp.content.decode("utf-8")
                self.assertNotIn("typsy-cart.onrender.com", html)
                expected_attr = html_escape(expected, quote=False)
                self.assertIn(f'<link rel="canonical" href="{expected_attr}">', html)
                self.assertIn(f'<meta property="og:url" content="{expected_attr}">', html)

    def test_search_page_has_noindex_follow_meta_tag(self):
        resp = self.client.get("/search/?q=soap", HTTP_HOST="tipsycart.in")
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode("utf-8")
        self.assertIn('<meta name="robots" content="noindex, follow">', html)


class StageBSEOAndGEOTests(TestCase):
    def setUp(self):
        cache.clear()
        self.personal_cat = Category.objects.create(
            name="Personal Care Kanpur",
            slug="personal-care-kanpur",
            is_active=True,
            display_order=1,
        )
        self.beauty_cat = Category.objects.create(
            name="Beauty & Care Kanpur",
            slug="beauty-care-kanpur",
            is_active=True,
            display_order=2,
        )
        self.sub_soaps = Subcategory.objects.create(
            category=self.personal_cat,
            name="Bath Soaps",
            slug="bath-soaps-kanpur",
            is_active=True,
            display_order=1,
        )
        self.sub_serums = Subcategory.objects.create(
            category=self.beauty_cat,
            name="Face Serums",
            slug="face-serums-kanpur",
            is_active=True,
            display_order=1,
        )

        # Create 28 active products across categories to trigger pagination (>24)
        self.products = []
        for idx in range(1, 29):
            cat = self.personal_cat if idx <= 25 else self.beauty_cat
            sub = self.sub_soaps if idx <= 25 else self.sub_serums
            self.products.append(
                Product.objects.create(
                    name=f"Kanpur Essential Item {idx}",
                    brand="TipsyPick" if idx % 2 == 0 else "",
                    category=cat.name,
                    category_ref=cat,
                    subcategory=sub.name,
                    subcategory_ref=sub,
                    price=Decimal(f"{50 + idx}.00"),
                    original_price=Decimal(f"{70 + idx}.00"),
                    unit="piece",
                    stock=10,
                    is_active=True,
                    is_available=True,
                    description="",
                )
            )

        # Variable product with parent stock=0 but active in-stock variant
        self.variable_product = Product.objects.create(
            name="Herbal Face Mist Trio",
            brand="GlowRoot",
            category=self.beauty_cat.name,
            category_ref=self.beauty_cat,
            subcategory=self.sub_serums.name,
            subcategory_ref=self.sub_serums,
            product_type="variable",
            price=Decimal("120.00"),
            original_price=Decimal("150.00"),
            unit="ml",
            stock=0,
            is_active=True,
            is_available=False,
            description="",
        )
        colour = ProductColour.objects.create(
            product=self.variable_product,
            name="Rosewater",
            color_code="#E11D48",
            is_active=True,
        )
        size_sm = ProductSize.objects.create(
            product=self.variable_product,
            name="100ml",
            is_active=True,
        )
        size_lg = ProductSize.objects.create(
            product=self.variable_product,
            name="250ml",
            is_active=True,
        )
        self.var_sm = ProductVariant.objects.create(
            product=self.variable_product,
            colour=colour,
            size=size_sm,
            variant_name="100ml",
            price=Decimal("120.00"),
            original_price=Decimal("150.00"),
            stock=0,
            is_active=True,
        )
        self.var_lg = ProductVariant.objects.create(
            product=self.variable_product,
            colour=colour,
            size=size_lg,
            variant_name="250ml",
            price=Decimal("250.00"),
            original_price=Decimal("300.00"),
            stock=4,
            is_active=True,
        )

    def tearDown(self):
        cache.clear()

    def _extract_json_ld_blocks(self, html):
        matches = re.findall(
            r'<script\s+type="application/ld\+json">\s*(.*?)\s*</script>',
            html,
            flags=re.DOTALL | re.IGNORECASE,
        )
        self.assertGreater(len(matches), 0, "Expected at least one JSON-LD script block")
        parsed = []
        for raw in matches:
            self.assertNotIn("&amp;", raw, f"HTML-escaped &amp; found inside JSON-LD: {raw[:200]}")
            parsed.append(json.loads(raw))
        return parsed

    def _assert_no_unverified_placeholders(self, html):
        forbidden = [
            "91YOURNUMBER",
            "Demo form",
            "80000 00000",
            "8000000000",
            "aadityak09771@gmail.com",
            "onboarding@resend.dev",
            "#app-coming-soon",
            "Get it on Google Play",
            "Download on the App Store",
            "208001",
            "8 AM",
            "24x7 Support",
            "24×7 Support",
            "Free Instant Delivery",
        ]
        for token in forbidden:
            self.assertNotIn(token, html, f"Forbidden unverified placeholder leaked: {token}")

    def _find_schema_node(self, schemas, target_type):
        for s in schemas:
            if s.get("@type") == target_type:
                return s
            for node in s.get("@graph", []):
                if isinstance(node, dict) and node.get("@type") == target_type:
                    return node
        return None

    def test_homepage_and_about_brand_identity_and_schemas(self):
        home_resp = self.client.get("/", HTTP_HOST="tipsycart.in")
        self.assertEqual(home_resp.status_code, 200)
        home_html = home_resp.content.decode("utf-8")
        self._assert_no_unverified_placeholders(home_html)
        self.assertIn("TipsyCart Online Shopping", home_html)
        self.assertIn("in Kanpur, Uttar Pradesh.", home_html)
        self.assertIn("support@tipsycart.in", home_html)
        self.assertIn('/shop/?category=personal-care-kanpur', home_html)
        self.assertIn('/shop/?category=beauty-care-kanpur', home_html)
        home_schemas = self._extract_json_ld_blocks(home_html)
        self.assertIsNotNone(self._find_schema_node(home_schemas, "OnlineStore"))
        self.assertIsNotNone(self._find_schema_node(home_schemas, "WebSite"))

        about_resp = self.client.get("/about/", HTTP_HOST="tipsycart.in")
        self.assertEqual(about_resp.status_code, 200)
        about_html = about_resp.content.decode("utf-8")
        self._assert_no_unverified_placeholders(about_html)
        self.assertIn("Kanpur, Uttar Pradesh, India", about_html)
        self.assertIn("support@tipsycart.in", about_html)
        about_schemas = self._extract_json_ld_blocks(about_html)
        self.assertIsNotNone(self._find_schema_node(about_schemas, "AboutPage"))
        self.assertIsNotNone(self._find_schema_node(about_schemas, "BreadcrumbList"))

    def test_contact_faqs_and_policy_pages_verified_facts_only(self):
        FAQItem.objects.create(
            category="Orders",
            question="Does TipsyCart serve Kanpur, Uttar Pradesh?",
            answer="Yes, TipsyCart is an online e-commerce platform serving customers in Kanpur, Uttar Pradesh, India.",
            display_order=1,
            is_active=True,
        )
        for path in [
            "/contact/",
            "/faqs/",
            "/help-center/",
            "/shipping-delivery/",
            "/returns-refunds/",
            "/privacy-policy/",
            "/terms-conditions/",
        ]:
            resp = self.client.get(path, HTTP_HOST="tipsycart.in")
            self.assertEqual(resp.status_code, 200, f"Failed GET {path}")
            html = resp.content.decode("utf-8")
            self._assert_no_unverified_placeholders(html)
            self.assertIn("support@tipsycart.in", html)

        contact_schemas = self._extract_json_ld_blocks(
            self.client.get("/contact/", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        )
        self.assertIsNotNone(self._find_schema_node(contact_schemas, "ContactPage"))

        faq_html = self.client.get("/faqs/", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        self.assertIn("Does TipsyCart serve Kanpur, Uttar Pradesh?", faq_html)
        faq_schemas = self._extract_json_ld_blocks(faq_html)
        self.assertIsNotNone(self._find_schema_node(faq_schemas, "FAQPage"))
        self.assertIn("Does TipsyCart serve Kanpur, Uttar Pradesh?", json.dumps(faq_schemas))

    def test_shop_ssr_categories_subcategories_pagination_and_noindex_filters(self):
        # Unfiltered shop page 1: 24 SSR product cards + crawlable links + pagination
        resp1 = self.client.get("/shop/", HTTP_HOST="tipsycart.in")
        self.assertEqual(resp1.status_code, 200)
        html1 = resp1.content.decode("utf-8")
        self.assertIn('<meta name="robots" content="index, follow">', html1)
        self.assertEqual(len(re.findall(r'<article\s+class="product-card\b', html1)), 24)
        self.assertIn('href="/product/', html1)
        self.assertIn('href="/shop/?category=personal-care-kanpur"', html1)
        self.assertIn('href="/shop/?category=beauty-care-kanpur"', html1)
        self.assertIn('id="shop-pagination"', html1)
        self.assertIn('?page=2', html1)
        shop_schemas = self._extract_json_ld_blocks(html1)
        self.assertIsNotNone(self._find_schema_node(shop_schemas, "CollectionPage"))
        self.assertIn("ItemList", json.dumps(shop_schemas))

        # Page 2: remaining 5 active products (28 + 1 variable = 29 total -> 5 on page 2)
        resp2 = self.client.get("/shop/?page=2", HTTP_HOST="tipsycart.in")
        self.assertEqual(resp2.status_code, 200)
        html2 = resp2.content.decode("utf-8")
        self.assertEqual(len(re.findall(r'<article\s+class="product-card\b', html2)), 5)
        self.assertIn('<link rel="canonical" href="https://tipsycart.in/shop/?page=2">', html2)
        self.assertIn('<meta name="robots" content="index, follow">', html2)

        # Category & subcategory SSR metadata and unique H1/title/description
        cat_resp = self.client.get("/shop/?category=personal-care-kanpur", HTTP_HOST="tipsycart.in")
        cat_html = cat_resp.content.decode("utf-8")
        self.assertIn('<h1 class="hero-title">Personal Care Kanpur Online in Kanpur</h1>', cat_html)
        self.assertIn(
            'href="/shop/?category=personal-care-kanpur&subcategory=bath-soaps-kanpur"',
            cat_html,
        )
        self.assertIn('<meta name="robots" content="index, follow">', cat_html)

        sub_resp = self.client.get(
            "/shop/?category=personal-care-kanpur&subcategory=bath-soaps-kanpur",
            HTTP_HOST="tipsycart.in",
        )
        sub_html = sub_resp.content.decode("utf-8")
        self.assertIn('<h1 class="hero-title">Bath Soaps Online in Kanpur</h1>', sub_html)
        self.assertIn('<meta name="robots" content="index, follow">', sub_html)

        # Sorting & internal search queries must be noindex, follow
        sort_resp = self.client.get("/shop/?sort=low", HTTP_HOST="tipsycart.in")
        self.assertIn('<meta name="robots" content="noindex, follow">', sort_resp.content.decode("utf-8"))
        q_resp = self.client.get("/shop/?search=Essential", HTTP_HOST="tipsycart.in")
        self.assertIn('<meta name="robots" content="noindex, follow">', q_resp.content.decode("utf-8"))

        # Categories directory page
        cats_resp = self.client.get("/categories/", HTTP_HOST="tipsycart.in")
        self.assertEqual(cats_resp.status_code, 200)
        cats_html = cats_resp.content.decode("utf-8")
        self.assertIn("Beauty &amp; Care Kanpur", cats_html)
        cats_schemas = self._extract_json_ld_blocks(cats_html)
        self.assertIn("Beauty & Care Kanpur", json.dumps(cats_schemas))

    def test_shop_query_count_is_bounded_and_n_plus_1_free(self):
        with CaptureQueriesContext(connection) as ctx1:
            resp1 = self.client.get("/shop/", HTTP_HOST="tipsycart.in")
        self.assertEqual(resp1.status_code, 200)
        count1 = len(ctx1)
        self.assertLessEqual(count1, 23, f"Unexpectedly high query count on /shop/: {count1}")

        # Adding 5 more products must not grow the SQL query count on /shop/
        for i in range(5):
            Product.objects.create(
                name=f"Extra Batch Product {i}",
                category=self.personal_cat.name,
                category_ref=self.personal_cat,
                price=Decimal("45.00"),
                stock=5,
                is_active=True,
                is_available=True,
            )
        with CaptureQueriesContext(connection) as ctx2:
            resp2 = self.client.get("/shop/", HTTP_HOST="tipsycart.in")
        self.assertEqual(resp2.status_code, 200)
        self.assertEqual(len(ctx2), count1, f"Query count grew with product count: {count1} -> {len(ctx2)}")

    def test_product_detail_simple_and_variable_seo_and_json_ld(self):
        simple_prod = self.products[1]  # has brand="TipsyPick", empty description
        s_resp = self.client.get(f"/product/{simple_prod.id}/", HTTP_HOST="tipsycart.in")
        self.assertEqual(s_resp.status_code, 200)
        s_html = s_resp.content.decode("utf-8")
        self.assertIn("TipsyPick", s_html)
        self.assertIn("Kanpur Essential Item 2", s_html)
        s_schemas = self._extract_json_ld_blocks(s_html)
        product_schema = self._find_schema_node(s_schemas, "Product")
        self.assertIsNotNone(product_schema)
        self.assertEqual(product_schema["offers"]["@type"], "Offer")
        self.assertEqual(product_schema["offers"]["availability"], "https://schema.org/InStock")
        self.assertNotIn("aggregateRating", product_schema)

        # Variable product with & category, parent stock=0, and 1 in-stock variant -> ProductGroup + hasVariant
        v_resp = self.client.get(f"/product/{self.variable_product.id}/", HTTP_HOST="tipsycart.in")
        self.assertEqual(v_resp.status_code, 200)
        v_html = v_resp.content.decode("utf-8")
        v_schemas = self._extract_json_ld_blocks(v_html)
        v_prod_schema = self._find_schema_node(v_schemas, "ProductGroup")
        self.assertIsNotNone(v_prod_schema)
        self.assertEqual(v_prod_schema["category"], "Beauty & Care Kanpur")
        self.assertEqual(v_prod_schema["productGroupID"], str(self.variable_product.product_number or self.variable_product.id))
        self.assertEqual(len(v_prod_schema["hasVariant"]), 2)
        variant_by_sku = {vp["sku"]: vp for vp in v_prod_schema["hasVariant"]}
        self.assertEqual(variant_by_sku[self.var_sm.sku]["offers"]["price"], "120.00")
        self.assertEqual(variant_by_sku[self.var_sm.sku]["offers"]["availability"], "https://schema.org/OutOfStock")
        self.assertEqual(variant_by_sku[self.var_lg.sku]["offers"]["price"], "250.00")
        self.assertEqual(variant_by_sku[self.var_lg.sku]["offers"]["availability"], "https://schema.org/InStock")

        # When all variants go out of stock -> all hasVariant offers become OutOfStock
        self.var_lg.stock = 0
        self.var_lg.save()
        v_resp_oos = self.client.get(f"/product/{self.variable_product.id}/", HTTP_HOST="tipsycart.in")
        v_oos_schemas = self._extract_json_ld_blocks(v_resp_oos.content.decode("utf-8"))
        v_oos_schema = self._find_schema_node(v_oos_schemas, "ProductGroup")
        self.assertTrue(
            all(vp["offers"]["availability"] == "https://schema.org/OutOfStock" for vp in v_oos_schema["hasVariant"])
        )

    def test_organization_local_geocircle_return_policy_and_product_merchant_schema(self):
        import json as _json

        # 1. Organization & WebSite schema on Homepage (single OnlineStore & WebSite, no duplicates)
        home_resp = self.client.get("/", HTTP_HOST="tipsycart.in")
        self.assertEqual(home_resp.status_code, 200)
        home_html = home_resp.content.decode("utf-8")
        home_schemas = self._extract_json_ld_blocks(home_html)

        online_stores = []
        websites = []
        for block in home_schemas:
            for node in (block.get("@graph") or [block]):
                if node.get("@type") == "OnlineStore":
                    online_stores.append(node)
                if node.get("@type") == "WebSite":
                    websites.append(node)
        self.assertEqual(len(online_stores), 1)
        self.assertEqual(len(websites), 1)

        org = online_stores[0]
        self.assertEqual(org["@id"], "https://tipsycart.in/#organization")
        self.assertEqual(org["address"]["addressLocality"], "Geeta Nagar, Kanpur")
        self.assertAlmostEqual(org["geo"]["latitude"], 26.483057, places=5)
        self.assertAlmostEqual(org["geo"]["longitude"], 80.288212, places=5)

        geo_circles = [a for a in org["areaServed"] if a.get("@type") == "GeoCircle"]
        self.assertEqual(len(geo_circles), 1)
        self.assertEqual(geo_circles[0]["geoRadius"], "10000")
        self.assertAlmostEqual(geo_circles[0]["geoMidpoint"]["latitude"], 26.483057, places=5)
        self.assertAlmostEqual(geo_circles[0]["geoMidpoint"]["longitude"], 80.288212, places=5)

        ret_policy = org["hasMerchantReturnPolicy"]
        self.assertEqual(ret_policy["@id"], "https://tipsycart.in/#return-policy")
        self.assertEqual(ret_policy["merchantReturnLink"], "https://tipsycart.in/returns-refunds/")
        self.assertEqual(ret_policy["returnPolicyCategory"], "https://schema.org/MerchantReturnUnspecified")
        self.assertNotIn("merchantReturnDays", ret_policy)
        self.assertNotIn("returnFees", ret_policy)

        self.assertEqual(websites[0]["potentialAction"]["target"], "https://tipsycart.in/search/?q={search_term_string}")
        self.assertEqual(self.client.get("/search/?q=Kanpur", HTTP_HOST="tipsycart.in").status_code, 200)

        # 2. Simple Product with MRP > selling price & valid GTIN barcode
        simple_prod = self.products[1]
        simple_prod.original_price = Decimal("150.00")
        simple_prod.price = Decimal("100.00")
        simple_prod.barcode = "8901234567890"
        simple_prod.save()

        s_resp = self.client.get(f"/product/{simple_prod.id}/?colour=Red", HTTP_HOST="tipsycart.in")
        self.assertEqual(s_resp.status_code, 200)
        s_html = s_resp.content.decode("utf-8")
        self.assertIn(f'<link rel="canonical" href="https://tipsycart.in/product/{simple_prod.id}/">', s_html)

        s_schemas = self._extract_json_ld_blocks(s_html)
        p_node = self._find_schema_node(s_schemas, "Product")
        self.assertEqual(p_node["url"], f"https://tipsycart.in/product/{simple_prod.id}/")
        self.assertEqual(p_node["gtin"], "8901234567890")
        self.assertEqual(p_node["offers"]["price"], "100.00")
        self.assertEqual(p_node["offers"]["priceSpecification"]["price"], "150.00")
        self.assertEqual(p_node["offers"]["priceSpecification"]["priceType"], "https://schema.org/StrikethroughPrice")
        self.assertEqual(p_node["offers"]["seller"], {"@id": "https://tipsycart.in/#organization"})
        self.assertEqual(p_node["offers"]["hasMerchantReturnPolicy"], {"@id": "https://tipsycart.in/#return-policy"})
        self.assertNotIn("review", p_node)
        self.assertNotIn("aggregateRating", p_node)

        # 3. Variable Product uses Google ProductGroup + hasVariant + productGroupID + variesBy
        v_resp = self.client.get(f"/product/{self.variable_product.id}/", HTTP_HOST="tipsycart.in")
        v_html = v_resp.content.decode("utf-8")
        v_schemas = self._extract_json_ld_blocks(v_html)
        vp_node = self._find_schema_node(v_schemas, "ProductGroup")
        self.assertIsNotNone(vp_node)
        self.assertEqual(vp_node["productGroupID"], str(self.variable_product.product_number or self.variable_product.id))
        self.assertTrue(vp_node["variesBy"])
        self.assertEqual(len(vp_node["hasVariant"]), 2)
        skus = {vp["sku"]: vp for vp in vp_node["hasVariant"]}
        self.assertIn(self.var_sm.sku, skus)
        self.assertIn(self.var_lg.sku, skus)
        self.assertEqual(skus[self.var_sm.sku]["inProductGroupWithID"], vp_node["productGroupID"])
        self.assertEqual(skus[self.var_sm.sku]["offers"]["availability"], "https://schema.org/OutOfStock")
        self.assertEqual(skus[self.var_lg.sku]["offers"]["availability"], "https://schema.org/InStock")
        self.assertNotIn("gtin", vp_node)

        # Strict Phase 4 check: no shipping schema fields anywhere in JSON-LD
        raw_ld = _json.dumps(s_schemas + v_schemas)
        for forbidden in ("shippingDetails", "OfferShippingDetails", "ShippingService", "shippingRate", "deliveryTime"):
            self.assertNotIn(forbidden, raw_ld)

        # Verify Product / ProductGroup @id, isVariantOf, mainEntityOfPage, and no duplicate @id entities
        self.assertEqual(p_node["@id"], f"https://tipsycart.in/product/{simple_prod.id}/#product")
        self.assertEqual(p_node["mainEntityOfPage"], f"https://tipsycart.in/product/{simple_prod.id}/")
        self.assertEqual(vp_node["@id"], f"https://tipsycart.in/product/{self.variable_product.id}/#product-group")
        self.assertEqual(vp_node["mainEntityOfPage"], f"https://tipsycart.in/product/{self.variable_product.id}/")
        for variant_node in vp_node["hasVariant"]:
            self.assertEqual(variant_node["isVariantOf"], {"@id": vp_node["@id"]})

        seen_ids = []
        for block in v_schemas:
            for node in (block.get("@graph") or [block]):
                if "@id" in node:
                    seen_ids.append(node["@id"])
        self.assertEqual(len(seen_ids), len(set(seen_ids)))

        # Variable product variant multi-image gallery collection (no duplicates)
        from products.models import ProductVariantImage
        ProductVariantImage.objects.create(
            variant=self.var_lg,
            image_url="https://res.cloudinary.com/demo/image/upload/v1/mist-lg-1.jpg",
            is_primary=True,
            display_order=1,
        )
        ProductVariantImage.objects.create(
            variant=self.var_lg,
            image_url="https://res.cloudinary.com/demo/image/upload/v1/mist-lg-2.jpg",
            is_primary=False,
            display_order=2,
        )
        v_multi_schemas = self._extract_json_ld_blocks(
            self.client.get(f"/product/{self.variable_product.id}/", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        )
        vp_multi_node = self._find_schema_node(v_multi_schemas, "ProductGroup")
        lg_variant_node = next(vp for vp in vp_multi_node["hasVariant"] if vp["sku"] == self.var_lg.sku)
        self.assertEqual(
            lg_variant_node["image"],
            [
                "https://res.cloudinary.com/demo/image/upload/f_auto,q_auto/v1/mist-lg-1.jpg",
                "https://res.cloudinary.com/demo/image/upload/f_auto,q_auto/v1/mist-lg-2.jpg",
            ],
        )

        # Zero-price product must not emit invalid "0.00" Offer
        zero_prod = Product.objects.create(
            name="Unpriced Placeholder Item",
            brand="TipsyPick",
            category=self.personal_cat.name,
            category_ref=self.personal_cat,
            price=Decimal("0.00"),
            original_price=Decimal("0.00"),
            stock=0,
            is_active=True,
            is_available=False,
        )
        z_schemas = self._extract_json_ld_blocks(
            self.client.get(f"/product/{zero_prod.id}/", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        )
        z_node = self._find_schema_node(z_schemas, "Product")
        self.assertNotIn("offers", z_node)
        self.assertNotIn("aggregateRating", z_node)
        self.assertNotIn("review", z_node)

    def test_private_delivery_dashboard_template_has_noindex_nofollow(self):
        fake_request = RequestFactory().get("/delivery/dashboard/", HTTP_HOST="tipsycart.in")
        rendered = render_to_string(
            "delivery/dashboard.html",
            {"driver": None, "orders": []},
            request=fake_request,
        )
        self.assertIn('<meta name="robots" content="noindex, nofollow">', rendered)
        for private_login in ["/admin/login/", "/driver/login/", "/accounts/login/"]:
            resp = self.client.get(private_login, HTTP_HOST="tipsycart.in")
            self.assertIn(resp.status_code, (200, 302), f"Unexpected status for {private_login}")


class AuditFixRegressionTests(TestCase):
    def setUp(self):
        self.cat_main = Category.objects.create(
            name="Plastic Audit",
            slug="plastic-audit",
            description='Explore **Tipsy Cart’s** durable containers "available for online order."',
            is_active=True,
            display_order=1,
        )
        self.cat_fresh = Category.objects.create(
            name="Fresh Cuts Audit",
            slug="fresh-cuts-audit",
            description='"Hygienically cleaned items delivered chilled in 15 minutes."',
            is_active=True,
            display_order=2,
        )
        self.cat_empty = Category.objects.create(
            name="Soft Drinks Empty Audit",
            slug="soft-drinks-empty-audit",
            is_active=True,
            display_order=3,
        )

        # Duplicate subcategory slug pair within the same category
        self.sub_rack_a = Subcategory.objects.create(
            category=self.cat_main,
            name="STORAGE RACK AUDIT",
            slug="storage-rack-audit",
            is_active=True,
            display_order=1,
        )
        self.sub_rack_b = Subcategory.objects.create(
            category=self.cat_main,
            name="Storage Racks Audit",
            slug="storage-rack-audit",
            description="Multipurpose plastic storage rack organizer.",
            is_active=True,
            display_order=2,
        )

        # Case-collision pair
        self.sub_util_upper = Subcategory.objects.create(
            category=self.cat_main,
            name="Aristo Utility Basket",
            slug="Utility-basket-audit",
            is_active=True,
            display_order=3,
        )
        self.sub_util_lower = Subcategory.objects.create(
            category=self.cat_main,
            name="Utility Basket Audit",
            slug="utility-basket-audit",
            description="Durable plastic utility baskets for kitchen and home storage.",
            is_active=True,
            display_order=4,
        )

        # Empty subcategory under populated category
        self.sub_empty = Subcategory.objects.create(
            category=self.cat_main,
            name="Empty Sub Audit",
            slug="empty-sub-audit",
            is_active=True,
            display_order=5,
        )

        # Products assigned across BOTH duplicate subcategory rows and utility-basket
        self.p1 = Product.objects.create(
            name="Rack Item A",
            category=self.cat_main.name,
            category_ref=self.cat_main,
            subcategory=self.sub_rack_a.name,
            subcategory_ref=self.sub_rack_a,
            price=Decimal("299.00"),
            stock=5,
            is_active=True,
            is_available=True,
            description="**Description:** Clean stackable rack.",
        )
        self.p2 = Product.objects.create(
            name="Rack Item B",
            category=self.cat_main.name,
            category_ref=self.cat_main,
            subcategory=self.sub_rack_b.name,
            subcategory_ref=self.sub_rack_b,
            price=Decimal("399.00"),
            stock=5,
            is_active=True,
            is_available=True,
            description=": Sleek multi-tier organizer shelf.",
        )
        self.p_util = Product.objects.create(
            name="Utility Basket Product",
            category=self.cat_main.name,
            category_ref=self.cat_main,
            subcategory=self.sub_util_lower.name,
            subcategory_ref=self.sub_util_lower,
            price=Decimal("150.00"),
            stock=4,
            is_active=True,
            is_available=True,
        )
        self.p_fresh = Product.objects.create(
            name="Fresh Cuts Item",
            category=self.cat_fresh.name,
            category_ref=self.cat_fresh,
            price=Decimal("240.00"),
            stock=8,
            is_active=True,
            is_available=True,
            description="Fresh, antibiotic-free cuts chilled at 0–4°C and delivered in 15 minutes.",
        )

    def _parse_locs(self, xml_bytes):
        root = ET.fromstring(xml_bytes)
        ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        return [elem.text for elem in root.findall("sm:url/sm:loc", ns) if elem.text]

    def test_sitemap_deduplicates_subcategories_and_excludes_empty_until_populated(self):
        resp = self.client.get("/sitemap.xml", HTTP_HOST="tipsycart.in")
        self.assertEqual(resp.status_code, 200)
        locs = self._parse_locs(resp.content)

        # No duplicate URLs anywhere in sitemap
        self.assertEqual(len(locs), len(set(locs)), f"Duplicate URLs found in sitemap: {locs}")

        # Populated category & merged duplicate subcategory appear exactly once
        self.assertEqual(
            locs.count("https://tipsycart.in/shop/?category=plastic-audit&subcategory=storage-rack-audit"),
            1,
        )
        # Case collision normalizes to lowercase once
        self.assertEqual(
            locs.count("https://tipsycart.in/shop/?category=plastic-audit&subcategory=utility-basket-audit"),
            1,
        )
        self.assertNotIn(
            "https://tipsycart.in/shop/?category=plastic-audit&subcategory=Utility-basket-audit",
            locs,
        )

        # Empty category & empty subcategory excluded from sitemap
        self.assertNotIn("https://tipsycart.in/shop/?category=soft-drinks-empty-audit", locs)
        self.assertNotIn(
            "https://tipsycart.in/shop/?category=plastic-audit&subcategory=empty-sub-audit",
            locs,
        )

        # Adding a product dynamically brings the empty category back into sitemap & index, follow
        Product.objects.create(
            name="Newly Added Soft Drink",
            category=self.cat_empty.name,
            category_ref=self.cat_empty,
            price=Decimal("40.00"),
            stock=10,
            is_active=True,
            is_available=True,
        )
        locs_after = self._parse_locs(self.client.get("/sitemap.xml", HTTP_HOST="tipsycart.in").content)
        self.assertIn("https://tipsycart.in/shop/?category=soft-drinks-empty-audit", locs_after)
        shop_now_populated = self.client.get(
            "/shop/?category=soft-drinks-empty-audit",
            HTTP_HOST="tipsycart.in",
        ).content.decode("utf-8")
        self.assertIn('<meta name="robots" content="index, follow">', shop_now_populated)

    def test_shop_merges_duplicate_subcategories_normalizes_canonical_and_noindex_empty(self):
        # Visiting duplicate slug returns products from BOTH rows & deduplicated pill nav
        rack_resp = self.client.get(
            "/shop/?category=plastic-audit&subcategory=storage-rack-audit",
            HTTP_HOST="tipsycart.in",
        )
        rack_html = rack_resp.content.decode("utf-8")
        self.assertEqual(rack_resp.status_code, 200)
        self.assertIn('<meta name="robots" content="index, follow">', rack_html)
        self.assertIn("Rack Item A", rack_html)
        self.assertIn("Rack Item B", rack_html)
        sub_nav_m = re.search(r'<nav class="tc-ssr-subcat-nav".*?</nav>', rack_html, re.S)
        self.assertIsNotNone(sub_nav_m)
        self.assertEqual(sub_nav_m.group(0).count("subcategory=storage-rack-audit"), 1)

        # Mixed-case request resolves product & emits lowercase canonical
        util_resp = self.client.get(
            "/shop/?category=plastic-audit&subcategory=Utility-basket-audit",
            HTTP_HOST="tipsycart.in",
        )
        util_html = util_resp.content.decode("utf-8")
        self.assertIn("Utility Basket Product", util_html)
        self.assertIn(
            '<link rel="canonical" href="https://tipsycart.in/shop/?category=plastic-audit&amp;subcategory=utility-basket-audit">',
            util_html,
        )

        # Empty category & empty subcategory get HTTP 200 + noindex, follow
        empty_cat_html = self.client.get(
            "/shop/?category=soft-drinks-empty-audit",
            HTTP_HOST="tipsycart.in",
        ).content.decode("utf-8")
        self.assertIn('<meta name="robots" content="noindex, follow">', empty_cat_html)

        empty_sub_html = self.client.get(
            "/shop/?category=plastic-audit&subcategory=empty-sub-audit",
            HTTP_HOST="tipsycart.in",
        ).content.decode("utf-8")
        self.assertIn('<meta name="robots" content="noindex, follow">', empty_sub_html)

    def test_html_main_landmark_and_render_time_seo_copy_sanitization(self):
        # Exactly one <main> landmark across categories & policy templates
        for path in ["/categories/", "/privacy-policy/", "/shipping-delivery/", "/terms-conditions/"]:
            html = self.client.get(path, HTTP_HOST="tipsycart.in").content.decode("utf-8")
            self.assertEqual(len(re.findall(r"<main\b", html)), 1, f"Nested <main> in {path}")
            self.assertEqual(len(re.findall(r"</main>", html)), 1, f"Extra </main> in {path}")

        # Outdated search fallback removed
        search_html = self.client.get("/search/?q=rack", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        self.assertNotIn("Fast doorstep delivery", search_html)
        self.assertIn('<meta name="robots" content="noindex, follow">', search_html)

        # Markdown, stray punctuation, and unverified time claims sanitized without DB writes
        plastic_html = self.client.get("/shop/?category=plastic-audit", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        self.assertNotIn("**Tipsy", plastic_html)

        fresh_cat_html = self.client.get("/shop/?category=fresh-cuts-audit", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        self.assertNotIn("15 minutes", fresh_cat_html)

        p1_html = self.client.get(f"/product/{self.p1.id}/", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        self.assertNotIn("**Description:**", p1_html)
        self.assertIn("Clean stackable rack.", p1_html)

        p2_html = self.client.get(f"/product/{self.p2.id}/", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        self.assertNotIn(": Sleek multi-tier", p2_html)
        self.assertIn("Sleek multi-tier organizer shelf.", p2_html)

    def test_phase2_subcategory_quality_filter_noindex_and_pagination_canonicals(self):
        # 1. 1-product and 2-product thin subcategories WITHOUT substantive description -> noindex, follow + excluded from sitemap
        thin_1 = Subcategory.objects.create(
            category=self.cat_main,
            name="Thin Stub One",
            slug="thin-stub-one",
            description="",
            is_active=True,
            approval_status="approved",
        )
        thin_2 = Subcategory.objects.create(
            category=self.cat_main,
            name="Thin Stub Two",
            slug="thin-stub-two",
            description="Short",
            is_active=True,
            approval_status="approved",
        )
        # 2-product subcategory WITH substantive unique description -> index, follow + included in sitemap
        rich_2 = Subcategory.objects.create(
            category=self.cat_main,
            name="Rich Quality Two",
            slug="rich-quality-two",
            description="Explore heavy-duty BPA-free kitchen storage boxes designed for Kanpur homes.",
            is_active=True,
            approval_status="approved",
        )
        # 3+ product subcategory even WITHOUT description -> index, follow + included in sitemap
        three_plus = Subcategory.objects.create(
            category=self.cat_main,
            name="Three Plus Sub",
            slug="three-plus-sub",
            description="",
            is_active=True,
            approval_status="approved",
        )

        Product.objects.create(
            name="Thin One Item", category=self.cat_main.name, category_ref=self.cat_main,
            subcategory=thin_1.name, subcategory_ref=thin_1, price=Decimal("50.00"), stock=5,
            is_active=True, approval_status="approved",
        )
        for i in range(2):
            Product.objects.create(
                name=f"Thin Two Item {i}", category=self.cat_main.name, category_ref=self.cat_main,
                subcategory=thin_2.name, subcategory_ref=thin_2, price=Decimal("60.00"), stock=5,
                is_active=True, approval_status="approved",
            )
            Product.objects.create(
                name=f"Rich Two Item {i}", category=self.cat_main.name, category_ref=self.cat_main,
                subcategory=rich_2.name, subcategory_ref=rich_2, price=Decimal("70.00"), stock=5,
                is_active=True, approval_status="approved",
            )
        for i in range(3):
            Product.objects.create(
                name=f"Three Plus Item {i}", category=self.cat_main.name, category_ref=self.cat_main,
                subcategory=three_plus.name, subcategory_ref=three_plus, price=Decimal("80.00"), stock=5,
                is_active=True, approval_status="approved",
            )

        # Sitemap checks
        sm_resp = self.client.get("/sitemap.xml", HTTP_HOST="tipsycart.in")
        self.assertEqual(sm_resp.status_code, 200)
        locs = self._parse_locs(sm_resp.content)
        self.assertIn("https://tipsycart.in/shop/?category=plastic-audit", locs)
        self.assertNotIn("https://tipsycart.in/shop/?category=plastic-audit&subcategory=thin-stub-one", locs)
        self.assertNotIn("https://tipsycart.in/shop/?category=plastic-audit&subcategory=thin-stub-two", locs)
        self.assertIn("https://tipsycart.in/shop/?category=plastic-audit&subcategory=rich-quality-two", locs)
        self.assertIn("https://tipsycart.in/shop/?category=plastic-audit&subcategory=three-plus-sub", locs)
        # Ensure pagination or filter URLs never enter sitemap
        self.assertFalse(any("page=" in u or "max_price=" in u or "sort=" in u for u in locs))

        # Robots directives on subcategory pages
        thin1_html = self.client.get("/shop/?category=plastic-audit&subcategory=thin-stub-one", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        thin2_html = self.client.get("/shop/?category=plastic-audit&subcategory=thin-stub-two", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        rich2_html = self.client.get("/shop/?category=plastic-audit&subcategory=rich-quality-two", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        three_html = self.client.get("/shop/?category=plastic-audit&subcategory=three-plus-sub", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        self.assertIn('<meta name="robots" content="noindex, follow">', thin1_html)
        self.assertIn('<meta name="robots" content="noindex, follow">', thin2_html)
        self.assertIn('<meta name="robots" content="index, follow">', rich2_html)
        self.assertIn('<meta name="robots" content="index, follow">', three_html)

        # 2. All filter/search/sort/non-canonical params -> noindex, follow + clean canonical
        for qs in (
            "?category=plastic-audit&max_price=99",
            "?category=plastic-audit&min_price=20",
            "?category=plastic-audit&sort=low",
            "?category=plastic-audit&search=rack",
            "?category=plastic-audit&brand=TipsyCart",
            "?category=plastic-audit&availability=instock",
        ):
            f_resp = self.client.get(f"/shop/{qs}", HTTP_HOST="tipsycart.in")
            self.assertEqual(f_resp.status_code, 200)
            f_html = f_resp.content.decode("utf-8")
            self.assertIn('<meta name="robots" content="noindex, follow">', f_html, f"Expected noindex for {qs}")
            self.assertIn('<link rel="canonical" href="https://tipsycart.in/shop/?category=plastic-audit">', f_html)

        # 3. Pagination canonicals & out-of-range page protection (create enough products for 2+ pages)
        for i in range(25):
            Product.objects.create(
                name=f"Paged Plastic Item {i}", category=self.cat_main.name, category_ref=self.cat_main,
                price=Decimal("45.00"), stock=5, is_active=True, approval_status="approved",
            )
        p1_html = self.client.get("/shop/?category=plastic-audit&page=1", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        self.assertIn('<meta name="robots" content="index, follow">', p1_html)
        self.assertIn('<link rel="canonical" href="https://tipsycart.in/shop/?category=plastic-audit">', p1_html)

        p2_html = self.client.get("/shop/?category=plastic-audit&page=2", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        self.assertIn('<meta name="robots" content="index, follow">', p2_html)
        self.assertIn('<link rel="canonical" href="https://tipsycart.in/shop/?category=plastic-audit&amp;page=2">', p2_html)

        p_oob_html = self.client.get("/shop/?category=plastic-audit&page=999", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        self.assertIn('<meta name="robots" content="noindex, follow">', p_oob_html)
        self.assertIn('<link rel="canonical" href="https://tipsycart.in/shop/?category=plastic-audit">', p_oob_html)

        pf_html = self.client.get(f"/product/{self.p_fresh.id}/", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        self.assertNotIn("15 minutes", pf_html)
        self.assertNotIn("0–4°C", pf_html)

    def test_apparel_fashion_and_inactive_category_pagination_canonicals(self):
        cat_apparel = Category.objects.create(
            name="Apparel & Fashion",
            slug="apparel-fashion",
            is_active=True,
            approval_status="approved",
        )
        Product.objects.create(
            name="Single Apparel Item",
            category=cat_apparel.name,
            category_ref=cat_apparel,
            price=Decimal("299.00"),
            stock=5,
            is_active=True,
            approval_status="approved",
        )

        # Single-page category scenarios
        for qs, expected_robots in (
            ("?category=apparel-fashion", "index, follow"),
            ("?category=apparel-fashion&page=1", "index, follow"),
            ("?category=apparel-fashion&page=2", "noindex, follow"),
            ("?category=apparel-fashion&page=999", "noindex, follow"),
            ("?category=apparel-fashion&page=abc", "noindex, follow"),
            ("?category=apparel-fashion&page=0", "noindex, follow"),
        ):
            html = self.client.get(f"/shop/{qs}", HTTP_HOST="tipsycart.in").content.decode("utf-8")
            self.assertIn(f'<meta name="robots" content="{expected_robots}">', html, f"Failed robots for {qs}")
            self.assertIn(
                '<link rel="canonical" href="https://tipsycart.in/shop/?category=apparel-fashion">',
                html,
                f"Failed canonical for {qs}",
            )

        # Expand apparel-fashion to multi-page (26 products -> 2 pages)
        for i in range(25):
            Product.objects.create(
                name=f"Paged Apparel Item {i}",
                category=cat_apparel.name,
                category_ref=cat_apparel,
                price=Decimal("399.00"),
                stock=5,
                is_active=True,
                approval_status="approved",
            )

        for qs, expected_robots, expected_canon in (
            ("?category=apparel-fashion", "index, follow", "https://tipsycart.in/shop/?category=apparel-fashion"),
            ("?category=apparel-fashion&page=1", "index, follow", "https://tipsycart.in/shop/?category=apparel-fashion"),
            ("?category=apparel-fashion&page=2", "index, follow", "https://tipsycart.in/shop/?category=apparel-fashion&amp;page=2"),
            ("?category=apparel-fashion&page=999", "noindex, follow", "https://tipsycart.in/shop/?category=apparel-fashion"),
            ("?category=apparel-fashion&page=abc", "noindex, follow", "https://tipsycart.in/shop/?category=apparel-fashion"),
            ("?category=apparel-fashion&page=2&sort=low", "noindex, follow", "https://tipsycart.in/shop/?category=apparel-fashion"),
        ):
            html = self.client.get(f"/shop/{qs}", HTTP_HOST="tipsycart.in").content.decode("utf-8")
            self.assertIn(f'<meta name="robots" content="{expected_robots}">', html, f"Failed robots for {qs}")
            self.assertIn(f'<link rel="canonical" href="{expected_canon}">', html, f"Failed canonical for {qs}")

        # Inactive / unresolved category with >24 legacy products must NEVER emit /shop/?page=2 or index, follow
        cat_apparel.is_active = False
        cat_apparel.save(update_fields=["is_active"])
        inactive_p2 = self.client.get("/shop/?category=apparel-fashion&page=2", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        self.assertIn('<meta name="robots" content="noindex, follow">', inactive_p2)
        self.assertIn('<link rel="canonical" href="https://tipsycart.in/shop/">', inactive_p2)
        self.assertNotIn("https://tipsycart.in/shop/?page=2", inactive_p2)

    def test_safety_excluded_never_recreated_and_new_admin_categories_work_dynamically(self):
        import json as _json
        from sync_initial_data import run_sync

        def _get_breadcrumb(html_text):
            for raw in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html_text, re.S):
                data = _json.loads(raw)
                for node in (data.get("@graph") or [data]):
                    if node.get("@type") == "BreadcrumbList":
                        return node
            return None

        # Ensure Safety is absent and stays absent even if a legacy Safety-tagged product exists and run_sync() runs
        Category.objects.filter(name__iexact="Safety").delete()
        legacy_safety_prod = Product.objects.create(
            name="Legacy Safety Item",
            category="Safety",
            category_ref=None,
            price=Decimal("199.00"),
            stock=5,
            is_active=True,
            approval_status="approved",
        )
        run_sync()
        self.assertFalse(Category.objects.filter(name__iexact="Safety").exists())
        self.assertFalse(Category.objects.filter(slug__iexact="safety").exists())

        sm_locs = self._parse_locs(self.client.get("/sitemap.xml", HTTP_HOST="tipsycart.in").content)
        self.assertFalse(any("safety" in u.lower() for u in sm_locs))

        safety_shop_html = self.client.get("/shop/?category=safety", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        self.assertIn('<meta name="robots" content="noindex, follow">', safety_shop_html)
        self.assertIn('<link rel="canonical" href="https://tipsycart.in/shop/">', safety_shop_html)

        cats_html = self.client.get("/categories/", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        self.assertNotIn("/shop/?category=safety", cats_html)

        prod_html = self.client.get(f"/product/{legacy_safety_prod.id}/", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        bc_node = _get_breadcrumb(prod_html)
        self.assertIsNotNone(bc_node)
        self.assertFalse(any("safety" in str(el.get("item", "")).lower() for el in bc_node["itemListElement"]))

        # Inactive Safety FK must also never appear in BreadcrumbList JSON-LD
        inactive_safety = Category.objects.create(name="Safety", slug="safety", is_active=False, approval_status="approved")
        legacy_safety_prod.category_ref = inactive_safety
        legacy_safety_prod.save(update_fields=["category_ref"])
        prod_inactive_html = self.client.get(f"/product/{legacy_safety_prod.id}/", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        bc_inactive = _get_breadcrumb(prod_inactive_html)
        self.assertFalse(any("safety" in str(el.get("item", "")).lower() for el in bc_inactive["itemListElement"]))

        # TASK 2: Brand-new category & subcategories created dynamically (zero hardcoded support)
        dyn_cat = Category.objects.create(
            name="Organic Honey & Tea",
            slug="organic-honey-tea",
            description="Pure raw honey and loose-leaf herbal teas delivered in Kanpur.",
            is_active=True,
            approval_status="approved",
        )
        sub_eligible_3 = Subcategory.objects.create(
            category=dyn_cat, name="Raw Forest Honey", slug="raw-forest-honey",
            description="", is_active=True, approval_status="approved",
        )
        sub_eligible_desc = Subcategory.objects.create(
            category=dyn_cat, name="Chamomile Herbal Tea", slug="chamomile-herbal-tea",
            description="Soothing whole-flower chamomile tea blends packed fresh for daily wellness.",
            is_active=True, approval_status="approved",
        )
        sub_thin = Subcategory.objects.create(
            category=dyn_cat, name="Sample Tea Bag", slug="sample-tea-bag",
            description="", is_active=True, approval_status="approved",
        )
        sub_empty = Subcategory.objects.create(
            category=dyn_cat, name="Empty Tea Tin", slug="empty-tea-tin",
            description="", is_active=True, approval_status="approved",
        )

        dyn_p1 = Product.objects.create(
            name="Wildflower Honey 500g", category=dyn_cat.name, category_ref=dyn_cat,
            subcategory=sub_eligible_3.name, subcategory_ref=sub_eligible_3,
            price=Decimal("320.00"), stock=10, is_active=True, approval_status="approved",
        )
        for i in range(2):
            Product.objects.create(
                name=f"Forest Honey {i}", category=dyn_cat.name, category_ref=dyn_cat,
                subcategory=sub_eligible_3.name, subcategory_ref=sub_eligible_3,
                price=Decimal("280.00"), stock=8, is_active=True, approval_status="approved",
            )
            Product.objects.create(
                name=f"Chamomile Pack {i}", category=dyn_cat.name, category_ref=dyn_cat,
                subcategory=sub_eligible_desc.name, subcategory_ref=sub_eligible_desc,
                price=Decimal("210.00"), stock=8, is_active=True, approval_status="approved",
            )
        Product.objects.create(
            name="Single Tea Sachet", category=dyn_cat.name, category_ref=dyn_cat,
            subcategory=sub_thin.name, subcategory_ref=sub_thin,
            price=Decimal("25.00"), stock=8, is_active=True, approval_status="approved",
        )

        # Sitemap automatically includes dynamic category & eligible subcategories only
        dyn_locs = self._parse_locs(self.client.get("/sitemap.xml", HTTP_HOST="tipsycart.in").content)
        self.assertIn("https://tipsycart.in/shop/?category=organic-honey-tea", dyn_locs)
        self.assertIn("https://tipsycart.in/shop/?category=organic-honey-tea&subcategory=raw-forest-honey", dyn_locs)
        self.assertIn("https://tipsycart.in/shop/?category=organic-honey-tea&subcategory=chamomile-herbal-tea", dyn_locs)
        self.assertNotIn("https://tipsycart.in/shop/?category=organic-honey-tea&subcategory=sample-tea-bag", dyn_locs)
        self.assertNotIn("https://tipsycart.in/shop/?category=organic-honey-tea&subcategory=empty-tea-tin", dyn_locs)

        # Dynamic category navigation, canonical, robots, and BreadcrumbList JSON-LD
        dyn_cat_html = self.client.get("/shop/?category=organic-honey-tea", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        self.assertIn('<meta name="robots" content="index, follow">', dyn_cat_html)
        self.assertIn('<link rel="canonical" href="https://tipsycart.in/shop/?category=organic-honey-tea">', dyn_cat_html)
        self.assertIn("Organic Honey &amp; Tea Online in Kanpur", dyn_cat_html)

        thin_html = self.client.get("/shop/?category=organic-honey-tea&subcategory=sample-tea-bag", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        self.assertIn('<meta name="robots" content="noindex, follow">', thin_html)
        empty_html = self.client.get("/shop/?category=organic-honey-tea&subcategory=empty-tea-tin", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        self.assertIn('<meta name="robots" content="noindex, follow">', empty_html)

        dyn_prod_html = self.client.get(f"/product/{dyn_p1.id}/", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        dyn_bc = _get_breadcrumb(dyn_prod_html)
        self.assertTrue(any(el.get("item") == "https://tipsycart.in/shop/?category=organic-honey-tea" for el in dyn_bc["itemListElement"]))
        self.assertTrue(any(el.get("item") == "https://tipsycart.in/shop/?category=organic-honey-tea&subcategory=raw-forest-honey" for el in dyn_bc["itemListElement"]))


class ShoppingUXNavigationTests(TestCase):
    def setUp(self):
        self.cat_beauty = Category.objects.create(
            name="Beauty UX",
            slug="beauty-ux",
            is_active=True,
            display_order=1,
        )
        self.cat_tools = Category.objects.create(
            name="Tools UX",
            slug="tools-ux",
            is_active=True,
            display_order=2,
        )
        self.sub_kajal = Subcategory.objects.create(
            category=self.cat_beauty,
            name="Kajal UX",
            slug="kajal-ux",
            is_active=True,
            display_order=1,
        )
        self.sub_lipstick = Subcategory.objects.create(
            category=self.cat_beauty,
            name="Lipstick UX",
            slug="lipstick-ux",
            is_active=True,
            display_order=2,
        )
        self.sub_wrench = Subcategory.objects.create(
            category=self.cat_tools,
            name="Wrenches UX",
            slug="wrenches-ux",
            is_active=True,
            display_order=1,
        )

        self.prod_var = Product.objects.create(
            name="Velvet Lip Crème UX",
            brand="GlowLab",
            category=self.cat_beauty.name,
            category_ref=self.cat_beauty,
            subcategory=self.sub_lipstick.name,
            subcategory_ref=self.sub_lipstick,
            product_type="variable",
            price=Decimal("199.00"),
            original_price=Decimal("249.00"),
            stock=0,
            is_active=True,
            is_available=False,
        )
        c1 = ProductColour.objects.create(
            product=self.prod_var,
            name="Crimson",
            color_code="#DC2626",
            is_active=True,
        )
        s1 = ProductSize.objects.create(product=self.prod_var, name="3.5g", is_active=True)
        self.variant = ProductVariant.objects.create(
            product=self.prod_var,
            colour=c1,
            size=s1,
            variant_name="3.5g",
            price=Decimal("199.00"),
            original_price=Decimal("249.00"),
            stock=6,
            is_active=True,
        )
        self.prod_kajal = Product.objects.create(
            name="Longwear Kajal UX",
            category=self.cat_beauty.name,
            category_ref=self.cat_beauty,
            subcategory=self.sub_kajal.name,
            subcategory_ref=self.sub_kajal,
            price=Decimal("149.00"),
            stock=5,
            is_active=True,
            is_available=True,
        )
        self.prod_wrench = Product.objects.create(
            name="Steel Wrench UX",
            category=self.cat_tools.name,
            category_ref=self.cat_tools,
            subcategory=self.sub_wrench.name,
            subcategory_ref=self.sub_wrench,
            price=Decimal("320.00"),
            stock=3,
            is_active=True,
            is_available=True,
        )

    def test_unfiltered_shop_keeps_main_categories_and_removes_duplicate_bars(self):
        html = self.client.get("/shop/", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        self.assertIn('class="tc-ssr-cat-nav"', html)
        self.assertIn('/shop/?category=beauty-ux', html)
        self.assertIn('/shop/?category=tools-ux', html)
        # Duplicate select dropdown & duplicate JS subcategory bar removed
        self.assertNotIn('id="category-filter"', html)
        self.assertNotIn('id="subcategory-filter-container"', html)

    def test_selected_category_hides_unrelated_categories_and_shows_only_its_subcategories(self):
        cat_html = self.client.get("/shop/?category=beauty-ux", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        self.assertNotIn('class="tc-ssr-cat-nav"', cat_html)
        self.assertNotIn('id="category-filter"', cat_html)
        self.assertNotIn('id="subcategory-filter-container"', cat_html)
        # Unrelated main categories and their subcategories must not appear
        self.assertNotIn('/shop/?category=tools-ux', cat_html)
        self.assertNotIn('Wrenches UX', cat_html)
        self.assertNotIn('Steel Wrench UX', cat_html)
        # Accessible All Categories + Categories links + Beauty UX subcategories & products shown
        self.assertIn('class="tc-back-cat-link"', cat_html)
        self.assertIn('href="/categories/"', cat_html)
        self.assertIn('All Beauty UX', cat_html)
        self.assertIn('/shop/?category=beauty-ux&subcategory=kajal-ux', cat_html)
        self.assertIn('/shop/?category=beauty-ux&subcategory=lipstick-ux', cat_html)
        self.assertIn('Velvet Lip Crème UX', cat_html)
        self.assertIn('Longwear Kajal UX', cat_html)

    def test_selected_subcategory_shows_parent_and_siblings_only(self):
        sub_html = self.client.get(
            "/shop/?category=beauty-ux&subcategory=kajal-ux",
            HTTP_HOST="tipsycart.in",
        ).content.decode("utf-8")
        self.assertNotIn('class="tc-ssr-cat-nav"', sub_html)
        self.assertNotIn('/shop/?category=tools-ux', sub_html)
        self.assertIn('All Beauty UX', sub_html)
        self.assertIn('Lipstick UX', sub_html)
        self.assertIn('Longwear Kajal UX', sub_html)
        self.assertNotIn('Velvet Lip Crème UX', sub_html)

    def test_navbar_retains_categories_and_core_links(self):
        for path in ["/", "/shop/?category=beauty-ux"]:
            html = self.client.get(path, HTTP_HOST="tipsycart.in").content.decode("utf-8")
            # Desktop Main navigation links removed; logo, search, location, cart, and mobile bottom nav preserved
            self.assertNotIn('aria-label="Main navigation"', html)
            self.assertIn('class="site-logo"', html)
            self.assertIn('id="nav-location-btn"', html)
            self.assertIn('id="navbar-search-input"', html)
            self.assertIn('id="nav-cart-btn"', html)
            self.assertIn('/accounts/login/', html)
            self.assertIn('class="tc-mobile-bottom-nav"', html)

    def test_ssr_product_cards_include_full_cart_variant_swatch_attributes(self):
        html = self.client.get("/shop/?category=beauty-ux", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        self.assertIn('data-ssr-ready="true"', html)
        self.assertIn(f'data-card-product-id="{self.prod_var.id}"', html)
        self.assertIn(f'data-selected-variant-id="{self.variant.id}"', html)
        self.assertIn('data-selected-price="199"', html)
        self.assertIn(f'data-variant-id="{self.variant.id}"', html)
        self.assertIn('data-price="199"', html)
        self.assertIn('class="tc-card-swatch-dot"', html)
        self.assertIn('data-colour-name="Crimson"', html)
        self.assertIn('class="tc-card-slider"', html)
        self.assertIn('data-images=', html)

    def test_toolbar_get_sort_search_preserves_category_and_disables_eager_api_fetch(self):
        html = self.client.get(
            "/shop/?category=beauty-ux&sort=low&search=Lip",
            HTTP_HOST="tipsycart.in",
        ).content.decode("utf-8")
        self.assertIn('<meta name="robots" content="noindex, follow">', html)
        self.assertIn('<input type="hidden" name="category" value="beauty-ux">', html)
        self.assertIn('value="low" selected', html)
        self.assertIn('value="Lip"', html)
        self.assertIn('href="/shop/?category=beauty-ux" class="tc-clear-search-link"', html)
        self.assertIn('Velvet Lip Crème UX', html)
        self.assertNotIn('Longwear Kajal UX', html)

        from django.conf import settings
        shop_js_path = settings.BASE_DIR / "Homepage" / "static" / "home" / "js" / "shop.js"
        js_src = shop_js_path.read_text(encoding="utf-8")
        self.assertIn("const isSSRPage = productGrid.dataset.ssrReady === \"true\"", js_src)
        self.assertIn("if (isSSRPage) {", js_src)
        self.assertNotIn("window.history.replaceState", js_src)


class HomepageUIRedesignTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        from django.core.cache import cache

        cache.clear()
        self.cat_with_logo_fallback = Category.objects.create(
            name="Boutique Finds UI",
            slug="boutique-finds-ui",
            is_active=True,
            show_on_homepage=True,
            display_order=1,
            homepage_display_order=1,
        )
        self.deal_prod = Product.objects.create(
            name="Deal Serum UI",
            category=self.cat_with_logo_fallback.name,
            category_ref=self.cat_with_logo_fallback,
            price=Decimal("299.00"),
            original_price=Decimal("399.00"),
            discount_enabled=True,
            unit="30 ml",
            stock=10,
            is_active=True,
            is_available=True,
            is_deal_of_the_day=True,
        )
        self.regular_prod = Product.objects.create(
            name="Regular Cleanser UI",
            category=self.cat_with_logo_fallback.name,
            category_ref=self.cat_with_logo_fallback,
            price=Decimal("180.00"),
            original_price=Decimal("180.00"),
            discount_enabled=False,
            unit="100 ml",
            stock=8,
            is_active=True,
            is_available=True,
            is_featured=True,
        )
        User = get_user_model()
        self.staff_user = User.objects.create_user(
            username="staff_ui_test",
            email="staff_ui@tipsycart.in",
            password="StrongPass!123",
            first_name="Asha",
            is_staff=True,
        )

    def test_announcement_bar_and_promotional_about_removed_from_homepage_while_preserving_footer_and_pages(self):
        home_html = self.client.get("/", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        shop_html = self.client.get("/shop/", HTTP_HOST="tipsycart.in").content.decode("utf-8")

        # Top pink announcement bars removed for public users
        self.assertNotIn("tc-top-announcement", home_html)
        self.assertNotIn('class="announcement-bar"', home_html)
        self.assertNotIn('class="announcement-bar"', shop_html)

        # Large homepage About block removed; dedicated /about/ & /contact/ remain intact
        self.assertNotIn('id="about-tipsycart"', home_html)
        self.assertNotIn("tc-section-why", home_html)
        self.assertNotIn("About TipsyCart — Online Shopping in Kanpur", home_html)

        # Useful Kanpur & support contact details remain accessible in footer and dedicated pages
        self.assertIn("support@tipsycart.in", home_html)
        self.assertIn("Serving Kanpur, UP", home_html)
        self.assertIn('href="/categories/"', home_html)

        self.assertEqual(self.client.get("/about/", HTTP_HOST="tipsycart.in").status_code, 200)
        self.assertEqual(self.client.get("/contact/", HTTP_HOST="tipsycart.in").status_code, 200)

    def test_category_carousel_controls_accessibility_and_svg_fallback_without_logo(self):
        home_html = self.client.get("/", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        self.assertIn('class="tc-category-rail"', home_html)
        self.assertIn('id="tc-cat-prev"', home_html)
        self.assertIn('id="tc-cat-next"', home_html)
        self.assertIn('id="tc-deals-prev"', home_html)
        self.assertIn('id="tc-deals-next"', home_html)
        self.assertIn('href="/categories/"', home_html)
        self.assertIn("View All Categories", home_html)

        cat_section_m = re.search(
            r'<section class="tc-section-category".*?</section>',
            home_html,
            re.S,
        )
        self.assertIsNotNone(cat_section_m)
        cat_section_html = cat_section_m.group(0)
        self.assertIn('class="tc-cat-fallback-icon"', cat_section_html)
        self.assertNotIn("tipsycart-logo.png", cat_section_html)
        self.assertNotIn("tc-cat-toggle-more", cat_section_html)

        # Mobile 4-column category grid CSS + complete mobile homepage redesign keeps desktop rail intact on >=1024px
        from django.conf import settings
        css_src = (settings.BASE_DIR / "Homepage" / "static" / "home" / "css" / "homepage_redesign.css").read_text(encoding="utf-8")
        common_css_src = (settings.BASE_DIR / "Homepage" / "static" / "home" / "css" / "common.css").read_text(encoding="utf-8")
        self.assertIn("grid-template-columns: repeat(6, minmax(0, 1fr));", css_src)
        self.assertIn("grid-template-columns: repeat(4, minmax(0, 1fr));", css_src)
        self.assertIn(".tc-section-category .tc-rail-controls", css_src)
        self.assertIn("object-fit: contain;", css_src)
        self.assertIn("homepage_redesign.css?v=3.0", home_html)
        self.assertIn("homepage_redesign.js?v=2.6", home_html)
        self.assertIn("common.css?v=6.6", home_html)
        self.assertIn("All Categories", home_html)
        self.assertIn('class="tc-mobile-bottom-nav"', home_html)
        self.assertIn('id="mobile-bottom-cart-btn"', home_html)
        self.assertIn('id="mobile-bottom-cart-badge"', home_html)
        self.assertIn(".tc-mobile-bottom-nav", common_css_src)

    def test_homepage_product_cards_render_cleanly_in_deals_and_explore_and_auth_navbar_preserved(self):
        home_html = self.client.get("/", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        self.assertIn("Deal Serum UI", home_html)
        self.assertIn("25% OFF", home_html)
        self.assertIn("Regular Cleanser UI", home_html)
        self.assertIn('class="tc-card-add-btn"', home_html)
        # Explore rails share class without duplicate id="tc-explore-rail" and render category banners on Desktop+Mobile
        self.assertNotIn('id="tc-explore-rail"', home_html)
        self.assertNotIn('class="tc-tab-chips-wrap"', home_html)
        self.assertIn('class="tc-explore-row-cat"', home_html)
        self.assertIn('class="tc-rail-btn tc-explore-row-prev"', home_html)
        self.assertIn('class="tc-rail-btn tc-explore-row-next"', home_html)
        self.assertIn('class="tc-explore-row-view-all"', home_html)

        from django.conf import settings
        js_src = (settings.BASE_DIR / "Homepage" / "static" / "home" / "js" / "homepage_redesign.js").read_text(encoding="utf-8")
        css_src = (settings.BASE_DIR / "Homepage" / "static" / "home" / "css" / "homepage_redesign.css").read_text(encoding="utf-8")
        self.assertIn("grid-template-columns: 268px minmax(0, 1fr);", css_src)
        self.assertIn("prefers-reduced-motion", js_src)
        self.assertIn("prefers-reduced-motion", css_src)
        self.assertIn("focusin", js_src)
        self.assertIn("createRailScroller", js_src)
        self.assertIn("targetScrollLeft", js_src)

        self.client.force_login(self.staff_user)
        auth_html = self.client.get("/", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        self.assertIn('href="/admin/"', auth_html)
        self.assertIn('My Orders', auth_html)
        self.assertIn('id="nav-cart-btn"', auth_html)
        self.assertIn('Asha', auth_html)
        self.assertIn('/accounts/logout/', auth_html)


class HomepageOffersAndDayWiseTests(TestCase):
    def setUp(self):
        cache.clear()
        self.cat, _ = Category.objects.get_or_create(
            slug="groceries-offers-test",
            defaults={
                "name": "Groceries Offers Test",
                "is_active": True,
                "show_on_homepage": True,
                "display_order": 1,
                "homepage_display_order": 1,
            },
        )
        self.deal_prod = Product.objects.create(
            name="Monday Special Atta",
            category=self.cat.name,
            category_ref=self.cat,
            price=Decimal("180.00"),
            original_price=Decimal("220.00"),
            discount_enabled=True,
            is_deal_of_the_day=True,
            stock=25,
            is_active=True,
            is_available=True,
        )
        self.first50 = Coupon.objects.create(
            code="FIRST50",
            discount_type="fixed",
            discount_value=Decimal("50.00"),
            min_order_amount=Decimal("299.00"),
            first_order_only=True,
            per_user_limit=1,
            exclude_discounted_items=True,
            is_active=True,
        )
        User = get_user_model()
        self.new_user = User.objects.create_user(
            username="freshuser_hp",
            email="freshuser_hp@tipsycart.in",
            password="StrongPass!123",
        )
        self.returning_user = User.objects.create_user(
            username="olduser_hp",
            email="olduser_hp@tipsycart.in",
            password="StrongPass!123",
        )
        from orders.models import Order
        Order.objects.create(
            user=self.returning_user,
            full_name="Returning Shopper",
            phone="9876543210",
            address="Civil Lines",
            city="Kanpur",
            state="Uttar Pradesh",
            pincode="208001",
            total_amount=Decimal("250.00"),
            status="Delivered",
            payment_method="COD",
        )

    def test_offers_section_daywise_schedule_and_eligibility_visibility(self):
        from datetime import timedelta
        from django.utils import timezone
        from Homepage.models import DayWiseOffer, StoreSetting

        now = timezone.now()
        today_wd = timezone.localtime(now).weekday()

        active_today = DayWiseOffer.objects.create(
            day_of_week=today_wd,
            title="Fresh Today Deal",
            subtitle="Groceries & Essentials",
            category=self.cat,
            is_active=True,
        )
        active_today.featured_products.add(self.deal_prod)

        expired_offer = DayWiseOffer.objects.create(
            day_of_week=(today_wd + 1) % 7,
            title="Expired Offer Card",
            subtitle="Should Stay Hidden",
            end_datetime=now - timedelta(hours=2),
            is_active=True,
        )

        # Warm homepage cache as anonymous user -> shows FIRST50 + active day offer, hides expired offer
        anon_html = self.client.get("/", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        self.assertIn('id="offers-deals"', anon_html)
        self.assertIn("FIRST50", anon_html)
        self.assertIn("₹50 OFF", anon_html)
        self.assertIn("Fresh Today Deal", anon_html)
        self.assertNotIn(expired_offer.title, anon_html)
        # Product price and inventory remain untouched
        self.deal_prod.refresh_from_db()
        self.assertEqual(self.deal_prod.price, Decimal("180.00"))
        self.assertEqual(self.deal_prod.stock, 25)

        # Returning logged-in customer must NOT see FIRST50 welcome card even with warm cache
        self.client.force_login(self.returning_user)
        ret_html = self.client.get("/", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        self.assertIn("Fresh Today Deal", ret_html)
        self.assertNotIn('data-coupon-code="FIRST50"', ret_html)

        # Eligible logged-in new customer DOES see FIRST50
        self.client.force_login(self.new_user)
        new_html = self.client.get("/", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        self.assertIn('data-coupon-code="FIRST50"', new_html)

        # Expired fixed_datetime Today's Deals hides active deals section
        setting = StoreSetting.get_settings()
        setting.deals_timer_mode = "fixed_datetime"
        setting.deals_end_datetime = now - timedelta(minutes=10)
        setting.save()
        expired_deals_html = self.client.get("/", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        self.assertNotIn('id="todays-deals"', expired_deals_html)

    def test_admin_pages_for_coupons_daywise_offers_and_products_accessible(self):
        User = get_user_model()
        staff = User.objects.create_user(
            username="admin_smoke",
            email="admin_smoke@tipsycart.in",
            password="StrongPass!123",
            is_staff=True,
            is_superuser=True,
        )
        self.client.force_login(staff)
        for admin_path in (
            "/admin/orders/coupon/",
            "/admin/orders/couponredemption/",
            "/admin/Homepage/daywiseoffer/",
            "/admin/products/product/add/",
        ):
            res = self.client.get(admin_path, HTTP_HOST="tipsycart.in")
            self.assertEqual(res.status_code, 200, f"Admin route {admin_path} failed with {res.status_code}")

    def test_daywise_offer_future_start_bounds_cache_ttl_and_first50_requires_valid_config(self):
        from datetime import timedelta
        from django.utils import timezone
        from Homepage.models import DayWiseOffer

        now = timezone.now()
        today_wd = timezone.localtime(now).weekday()

        # Schedule a DayWiseOffer starting in 90 seconds
        DayWiseOffer.objects.create(
            day_of_week=today_wd,
            title="Scheduled Launch Offer",
            subtitle="Activates at exact start_datetime",
            category=self.cat,
            start_datetime=now + timedelta(seconds=90),
            is_active=True,
        )

        # 1. Future start_datetime must NOT render yet, and cache TTL must be bounded <= 90s (not 1800s)
        with patch("Homepage.views.cache.set") as mock_cache_set:
            html_before = self.client.get("/", HTTP_HOST="tipsycart.in").content.decode("utf-8")
            self.assertNotIn("Scheduled Launch Offer", html_before)
            self.assertTrue(mock_cache_set.called)
            used_timeout = mock_cache_set.call_args.kwargs.get("timeout")
            self.assertIsNotNone(used_timeout)
            self.assertLessEqual(used_timeout, 95)

        # 2. Once start_datetime arrives (mocking timezone.now +95s), offer activates immediately
        cache.clear()
        future_now = now + timedelta(seconds=95)
        with patch("Homepage.views.timezone.now", return_value=future_now):
            html_after = self.client.get("/", HTTP_HOST="tipsycart.in").content.decode("utf-8")
            self.assertIn("Scheduled Launch Offer", html_after)

        # 3. Misconfigured FIRST50 (e.g. first_order_only=False) must NOT display welcome card
        self.first50.first_order_only = False
        self.first50.save()
        misconfig_html = self.client.get("/", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        self.assertNotIn('data-coupon-code="FIRST50"', misconfig_html)

        # 4. Restoring first_order_only=True with exclude_discounted_items=False also hides FIRST50 welcome card
        self.first50.first_order_only = True
        self.first50.exclude_discounted_items = False
        self.first50.save()
        unprotected_html = self.client.get("/", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        self.assertNotIn('data-coupon-code="FIRST50"', unprotected_html)


class ContactUsEmailIntegrationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = Client(SERVER_NAME="127.0.0.1")

    def tearDown(self):
        cache.clear()

    @override_settings(
        SUPPRESS_TEST_EMAILS=False,
        RESEND_API_KEY="re_mock_only_test_key",
        DEFAULT_FROM_EMAIL="TipsyCart <noreply@tipsycart.in>",
        SUPPORT_EMAIL="support@tipsycart.in",
        CONTACT_RECIPIENT_EMAIL="support@tipsycart.in",
    )
    @patch("accounts.services.email_service.resend.Emails.send")
    def test_contact_post_sends_escaped_and_plaintext_email_to_support(self, mock_resend_send):
        mock_resend_send.return_value = {"id": "contact-email-001"}

        resp = self.client.post(
            "/contact/",
            data=json.dumps({
                "name": "Meera <script>alert(1)</script> Kapoor",
                "email": "meera@example.com",
                "subject": "order",
                "message": "Need help tracking order #1042 with <b>HTML</b> content.",
                "website": "",
            }),
            content_type="application/json",
            HTTP_HOST="tipsycart.in",
        )
        self.assertEqual(resp.status_code, 200)
        payload = resp.json()
        self.assertTrue(payload["success"])
        self.assertIn("support@tipsycart.in", payload["message"])

        self.assertTrue(mock_resend_send.called)
        sent_params = mock_resend_send.call_args[0][0]
        self.assertEqual(sent_params["from"], "TipsyCart <noreply@tipsycart.in>")
        self.assertEqual(sent_params["to"], ["support@tipsycart.in"])
        self.assertEqual(sent_params["reply_to"], ["meera@example.com"])
        self.assertNotIn("<script>alert(1)</script>", sent_params["html"])
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", sent_params["html"])
        self.assertIn("&lt;b&gt;HTML&lt;/b&gt;", sent_params["html"])
        self.assertIn("Need help tracking order #1042", sent_params["text"])

    def test_contact_csrf_protection_blocks_missing_token(self):
        csrf_client = Client(enforce_csrf_checks=True)
        resp = csrf_client.post(
            "/contact/",
            data={
                "name": "Rohan Gupta",
                "email": "rohan@example.com",
                "subject": "product",
                "message": "Checking product availability for Kanpur delivery.",
            },
            HTTP_HOST="tipsycart.in",
        )
        self.assertEqual(resp.status_code, 403)

    @patch("accounts.services.email_service.resend.Emails.send")
    def test_contact_validation_honeypot_and_rate_limit(self, mock_resend_send):
        # 1. Honeypot triggers rejection without touching Resend
        hp_resp = self.client.post(
            "/contact/",
            data=json.dumps({
                "name": "Spam Bot",
                "email": "bot@example.com",
                "subject": "other",
                "message": "Buy cheap backlinks right now on our website.",
                "website": "https://spam.invalid",
            }),
            content_type="application/json",
            HTTP_HOST="tipsycart.in",
        )
        self.assertEqual(hp_resp.status_code, 400)
        mock_resend_send.assert_not_called()

        # 2. Invalid email & short message rejected cleanly
        bad_email = self.client.post(
            "/contact/",
            data=json.dumps({
                "name": "Ananya",
                "email": "not-an-email",
                "subject": "order",
                "message": "Checking my recent Kanpur delivery order status.",
            }),
            content_type="application/json",
            HTTP_HOST="tipsycart.in",
        )
        self.assertEqual(bad_email.status_code, 400)

        short_msg = self.client.post(
            "/contact/",
            data=json.dumps({
                "name": "Ananya",
                "email": "ananya@example.com",
                "subject": "order",
                "message": "Too short",
            }),
            content_type="application/json",
            HTTP_HOST="tipsycart.in",
        )
        self.assertEqual(short_msg.status_code, 400)

        # 3. Rate limiting: 5 allowed submissions, 6th returns 429
        valid_body = json.dumps({
            "name": "Ananya Verma",
            "email": "ananya@example.com",
            "subject": "delivery",
            "message": "Please share an update about my order delivery schedule.",
        })
        for _ in range(5):
            ok_resp = self.client.post("/contact/", data=valid_body, content_type="application/json", HTTP_HOST="tipsycart.in")
            self.assertEqual(ok_resp.status_code, 200)

        blocked_resp = self.client.post("/contact/", data=valid_body, content_type="application/json", HTTP_HOST="tipsycart.in")
        self.assertEqual(blocked_resp.status_code, 429)
        self.assertFalse(blocked_resp.json()["success"])
        mock_resend_send.assert_not_called()

    @override_settings(
        SUPPRESS_TEST_EMAILS=False,
        RESEND_API_KEY="re_secret_should_never_leak",
    )
    @patch("accounts.services.email_service.resend.Emails.send", side_effect=RuntimeError("RAW_RESEND_INTERNAL_ERROR re_secret_should_never_leak"))
    def test_contact_resend_failure_never_exposes_raw_error_or_key(self, mock_resend_send):
        resp = self.client.post(
            "/contact/",
            data=json.dumps({
                "name": "Kavita Singh",
                "email": "kavita@example.com",
                "subject": "other",
                "message": "Testing safe error handling when email provider fails.",
            }),
            content_type="application/json",
            HTTP_HOST="tipsycart.in",
        )
        self.assertEqual(resp.status_code, 503)
        data = resp.json()
        self.assertFalse(data["success"])
        self.assertNotIn("RAW_RESEND_INTERNAL_ERROR", data["error"])
        self.assertNotIn("re_secret_should_never_leak", data["error"])
        self.assertNotIn("aadityak09771@gmail.com", data["error"])
        self.assertIn("support@tipsycart.in", data["error"])


class PromoBannerCardTests(TestCase):
    def test_default_promo_cards_render_on_homepage_and_under_99_shop_filter_works(self):
        from Homepage.models import PromoBannerCard
        from Homepage.signals import purge_homepage_cache

        purge_homepage_cache()
        self.assertEqual(PromoBannerCard.objects.filter(is_active=True).count(), 2)

        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Under ₹99 Store")
        self.assertContains(resp, "New Arrivals")
        self.assertContains(resp, "/shop/?max_price=99")
        self.assertContains(resp, "/shop/?sort=newest")

        cat = Category.objects.create(name="Snacks", slug="snacks", is_active=True, approval_status="approved")
        Product.objects.create(
            name="Budget Biscuits",
            category=cat.name,
            category_ref=cat,
            price=Decimal("45.00"),
            original_price=Decimal("50.00"),
            stock=10,
            is_active=True,
            approval_status="approved",
        )
        Product.objects.create(
            name="Premium Gift Hamper",
            category=cat.name,
            category_ref=cat,
            price=Decimal("499.00"),
            original_price=Decimal("550.00"),
            stock=10,
            is_active=True,
            approval_status="approved",
        )

        shop_resp = self.client.get("/shop/?max_price=99")
        self.assertEqual(shop_resp.status_code, 200)
        self.assertContains(shop_resp, "Budget Biscuits")
        self.assertNotContains(shop_resp, "Premium Gift Hamper")

    def test_admin_can_customize_or_hide_promo_cards(self):
        from Homepage.models import PromoBannerCard
        from Homepage.signals import purge_homepage_cache

        cat = Category.objects.create(name="Festive Specials", slug="festive-specials", is_active=True, approval_status="approved")
        PromoBannerCard.objects.all().delete()
        PromoBannerCard.objects.create(
            badge_text="Diwali",
            title="Festive Mithai Box",
            subtitle="Handpicked sweets & gift hampers",
            button_text="Shop Festive →",
            link_type="category",
            category=cat,
            image_url="https://res.cloudinary.com/demo/image/upload/festive.jpg",
            theme="mint",
            display_order=1,
            is_active=True,
        )
        purge_homepage_cache()
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Festive Mithai Box")
        self.assertContains(resp, "/shop/?category=festive-specials")
        self.assertContains(resp, "tc-promo-theme-mint")

        PromoBannerCard.objects.update(is_active=False)
        purge_homepage_cache()
        hidden_resp = self.client.get("/")
        self.assertNotContains(hidden_resp, "Festive Mithai Box")


class HomepageHeroCarouselAndCategoryLayoutTests(TestCase):
    def setUp(self):
        from django.core.cache import cache

        cache.clear()
        self.cat = Category.objects.create(
            name="Fresh Produce Redesign",
            slug="fresh-produce-redesign",
            description="Farm fresh fruits and vegetables",
            image_url="https://res.cloudinary.com/demo/image/upload/produce.jpg",
            is_active=True,
            approval_status="approved",
            show_on_homepage=True,
            display_order=1,
            homepage_display_order=1,
        )
        self.sub = Subcategory.objects.create(
            category=self.cat,
            name="Seasonal Fruits",
            slug="seasonal-fruits-redesign",
            image_url="https://res.cloudinary.com/demo/image/upload/fruits.jpg",
            is_active=True,
            approval_status="approved",
            display_order=1,
        )
        Product.objects.create(
            name="Red Apples Pack",
            category=self.cat.name,
            category_ref=self.cat,
            subcategory=self.sub.name,
            subcategory_ref=self.sub,
            price=Decimal("120.00"),
            stock=15,
            is_active=True,
            approval_status="approved",
        )

    def test_responsive_hero_section_and_admin_hero_promo_cards(self):
        from django.conf import settings
        from django.contrib.auth import get_user_model
        from django.core.cache import cache
        from Homepage.models import HeroBanner, HeroFeatureItem, HeroPromoCard
        from Homepage.signals import purge_homepage_cache

        HeroBanner.objects.all().delete()
        HeroFeatureItem.objects.all().delete()
        HeroPromoCard.objects.all().delete()

        # Even if an old HeroBanner exists in DB, the new No-Banner layout omits the large banner completely
        HeroBanner.objects.create(
            badge_text="KANPUR'S ONLINE STORE",
            title="Everything You Need in One Place",
            subtitle="Groceries, fresh produce and essentials delivered in Kanpur.",
            button_text="Explore All Categories",
            button_link="/categories/",
            mobile_title="Freshness Delivered Fast",
            mobile_image_url="/static/home/images/home-hero-mobile.png",
            is_active=True,
            show_on_desktop=True,
            show_on_mobile=True,
        )
        f1 = HeroFeatureItem.objects.create(
            title="10 km Delivery",
            subtitle="in Kanpur",
            icon_key="truck",
            display_order=1,
            is_active=True,
            show_on_desktop=True,
            show_on_mobile=True,
        )
        f2 = HeroFeatureItem.objects.create(
            title="Best Offers",
            subtitle="Everyday",
            icon_key="tag",
            target_url="/shop/?sort=discount",
            display_order=2,
            is_active=True,
            show_on_desktop=True,
            show_on_mobile=True,
        )
        c1 = HeroPromoCard.objects.create(
            badge_text="Fresh & Healthy",
            badge_tone="green",
            theme="mint",
            title="Hero Produce Card",
            short_description="Farm-fresh produce everyday",
            category=self.cat,
            # Intentionally leave image_url blank to prove Category.image_url is NEVER reused!
            image_url="",
            display_order=1,
            is_active=True,
            show_on_desktop=True,
            show_on_mobile=True,
        )
        c2 = HeroPromoCard.objects.create(
            badge_text="Mobile Special",
            badge_tone="pink",
            theme="pink",
            title="Mobile Only Stacked Card",
            short_description="Stacked horizontal card on mobile",
            image_url="https://res.cloudinary.com/demo/image/upload/hero_custom.jpg",
            display_order=2,
            is_active=True,
            show_on_desktop=False,
            show_on_mobile=True,
        )
        purge_homepage_cache()
        cache.clear()

        html = self.client.get("/", HTTP_HOST="tipsycart.in").content.decode("utf-8")

        # Desktop preserves original left hero copy + right 4-card carousel with arrows and NO pagination dots
        self.assertIn('class="tc-hero-desktop-shell"', html)
        self.assertIn("Everything You Need", html)
        self.assertIn("Explore All Categories", html)
        self.assertIn('id="tc-hero-cat-rail"', html)
        self.assertIn('id="tc-hero-prev"', html)
        self.assertIn('id="tc-hero-next"', html)
        self.assertNotIn("tc-hero-dots", html)
        self.assertNotIn('class="tc-feature-strip tc-feature-strip--desktop"', html)

        # Independent hero image rule: c1 has category with produce.jpg, hero card stage must NOT reuse produce.jpg
        desktop_stage_m = re.search(r'<div class="tc-hero-cards-stage">.*?</div>\s*</div>', html, re.S)
        self.assertIsNotNone(desktop_stage_m)
        self.assertIn("Hero Produce Card", desktop_stage_m.group(0))
        self.assertNotIn("Mobile Only Stacked Card", desktop_stage_m.group(0))
        self.assertNotIn("https://res.cloudinary.com/demo/image/upload/produce.jpg", desktop_stage_m.group(0))

        # Mobile uses No-Banner layout: compact 4-col Feature Strip + stacked horizontal promo cards below
        self.assertNotIn('class="tc-hero-mobile-banner"', html)
        self.assertNotIn("Freshness Delivered Fast", html)
        self.assertIn('class="tc-feature-strip tc-feature-strip--mobile"', html)
        self.assertIn("10 km Delivery", html)
        self.assertIn("Best Offers", html)
        self.assertIn('class="tc-mobile-promo-section"', html)
        self.assertIn("Mobile Only Stacked Card", html)
        self.assertIn("hero_custom.jpg", html)
        self.assertIn('class="tc-m-promo-arrow"', html)

        css_src = (
            settings.BASE_DIR / "Homepage" / "static" / "home" / "css" / "homepage_redesign.css"
        ).read_text(encoding="utf-8")
        self.assertIn("grid-auto-columns: calc((100% - 36px) / 4);", css_src)
        self.assertIn("flex-direction: column;", css_src)
        self.assertIn("flex-direction: row;", css_src)

        # Admin drag-and-drop reorder endpoints require staff permission & persist order
        User = get_user_model()
        staff = User.objects.create_user(
            username="hero_admin_tester",
            email="hero_admin@tipsycart.in",
            password="StrongPass!123",
            is_staff=True,
            is_superuser=True,
        )
        self.client.force_login(staff)
        reorder_resp = self.client.post(
            "/admin/Homepage/heropromocard/reorder/",
            data=json.dumps({"ordered_ids": [c2.id, c1.id]}),
            content_type="application/json",
            HTTP_HOST="tipsycart.in",
        )
        self.assertEqual(reorder_resp.status_code, 200)
        self.assertTrue(reorder_resp.json()["ok"])
        c1.refresh_from_db()
        c2.refresh_from_db()
        self.assertEqual(c2.display_order, 1)
        self.assertEqual(c1.display_order, 2)

        feat_reorder_resp = self.client.post(
            "/admin/Homepage/herofeatureitem/reorder/",
            data=json.dumps({"ordered_ids": [f2.id, f1.id]}),
            content_type="application/json",
            HTTP_HOST="tipsycart.in",
        )
        self.assertEqual(feat_reorder_resp.status_code, 200)
        self.assertTrue(feat_reorder_resp.json()["ok"])
        f1.refresh_from_db()
        f2.refresh_from_db()
        self.assertEqual(f2.display_order, 1)
        self.assertEqual(f1.display_order, 2)

    def test_shop_category_page_removes_hero_banner_and_renders_image_subcat_slider(self):
        from django.conf import settings

        cat_html = self.client.get(
            "/shop/?category=fresh-produce-redesign",
            HTTP_HOST="tipsycart.in",
        ).content.decode("utf-8")
        self.assertNotIn('id="shop-hero"', cat_html)
        self.assertNotIn('class="shop-benefits"', cat_html)
        self.assertIn('aria-label="Breadcrumb"', cat_html)
        self.assertIn('class="tc-subcat-slider-wrap"', cat_html)
        self.assertIn('id="tc-subcat-slider"', cat_html)
        self.assertIn('id="tc-subcat-prev"', cat_html)
        self.assertIn('id="tc-subcat-next"', cat_html)
        self.assertIn("All Fresh Produce Redesign", cat_html)
        self.assertIn("Seasonal Fruits", cat_html)
        self.assertIn("Red Apples Pack", cat_html)

        shop_css_src = (
            settings.BASE_DIR / "Homepage" / "static" / "home" / "css" / "shop.css"
        ).read_text(encoding="utf-8")
        self.assertIn("grid-template-columns: repeat(5, minmax(0, 1fr));", shop_css_src)
        self.assertIn("grid-template-columns: repeat(4, minmax(0, 1fr));", shop_css_src)
        self.assertIn("grid-template-columns: repeat(2, minmax(0, 1fr));", shop_css_src)


class HeroMediaUploadTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        from products.models import Category

        User = get_user_model()
        self.staff = User.objects.create_user(
            username="hero_upload_admin",
            email="hero_upload@tipsycart.in",
            password="StrongPass!123",
            is_staff=True,
            is_superuser=True,
        )
        self.cat = Category.objects.create(
            name="Fresh Produce Upload Test",
            slug="fresh-produce-upload-test",
            is_active=True,
            approval_status="approved",
            show_on_homepage=True,
        )

    @staticmethod
    def _make_test_image(filename="test.png", fmt="PNG", color=(220, 38, 127), size=(800, 600)):
        import io
        from PIL import Image
        from django.core.files.uploadedfile import SimpleUploadedFile

        buf = io.BytesIO()
        Image.new("RGB", size, color=color).save(buf, format=fmt)
        fmt_upper = fmt.upper()
        if fmt_upper in ("JPEG", "JPG"):
            ctype = "image/jpeg"
        elif fmt_upper == "WEBP":
            ctype = "image/webp"
        else:
            ctype = "image/png"
        return SimpleUploadedFile(filename, buf.getvalue(), content_type=ctype)

    def test_admin_jpg_and_png_upload_preview_and_carousel_render(self):
        import tempfile
        from django.core.cache import cache
        from django.test import override_settings
        from Homepage.models import HeroFeatureItem, HeroPromoCard
        from Homepage.signals import purge_homepage_cache

        with tempfile.TemporaryDirectory() as tmp_media:
            with override_settings(
                MEDIA_ROOT=tmp_media,
                MEDIA_URL="/media/",
                CLOUDINARY_STORAGE_ENABLED=False,
                STORAGES={
                    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
                    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
                },
            ):
                self.client.force_login(self.staff)

                # 1. Upload JPG on HeroPromoCard via Admin add form
                jpg_file = self._make_test_image("hero_card_sample.jpg", fmt="JPEG")
                add_card_resp = self.client.post(
                    "/admin/Homepage/heropromocard/add/",
                    data={
                        "badge_text": "Fresh & Healthy",
                        "badge_tone": "green",
                        "theme": "mint",
                        "title": "Uploaded JPG Hero Card",
                        "short_description": "Fresh uploaded produce",
                        "category": str(self.cat.pk),
                        "cta_text": "→",
                        "target_url": "",
                        "image": jpg_file,
                        "image_url": "",
                        "mobile_image_url": "",
                        "is_active": "on",
                        "show_on_desktop": "on",
                        "show_on_mobile": "on",
                        "display_order": "1",
                    },
                    HTTP_HOST="tipsycart.in",
                )
                self.assertEqual(add_card_resp.status_code, 302)
                card = HeroPromoCard.objects.get(title="Uploaded JPG Hero Card")
                self.assertTrue(card.image.name.startswith("hero_cards/"))
                self.assertIn("/media/hero_cards/", card.get_hero_image_url())

                # Verify Admin preview displays uploaded image
                card_change_html = self.client.get(
                    f"/admin/Homepage/heropromocard/{card.pk}/change/",
                    HTTP_HOST="tipsycart.in",
                ).content.decode("utf-8")
                self.assertIn(card.get_hero_image_url(), card_change_html)

                # 2. Upload PNG on HeroFeatureItem via Admin add form
                png_file = self._make_test_image("feature_icon_sample.png", fmt="PNG")
                add_feat_resp = self.client.post(
                    "/admin/Homepage/herofeatureitem/add/",
                    data={
                        "title": "PNG Upload Feature",
                        "subtitle": "Tested cleanly",
                        "icon_key": "truck",
                        "target_url": "",
                        "image": png_file,
                        "image_url": "",
                        "is_active": "on",
                        "show_on_desktop": "on",
                        "show_on_mobile": "on",
                        "display_order": "1",
                    },
                    HTTP_HOST="tipsycart.in",
                )
                self.assertEqual(add_feat_resp.status_code, 302)
                feat = HeroFeatureItem.objects.get(title="PNG Upload Feature")
                self.assertTrue(feat.image.name.startswith("hero_features/"))
                self.assertIn("/media/hero_features/", feat.get_image_url())

                feat_change_html = self.client.get(
                    f"/admin/Homepage/herofeatureitem/{feat.pk}/change/",
                    HTTP_HOST="tipsycart.in",
                ).content.decode("utf-8")
                self.assertIn(feat.get_image_url(), feat_change_html)

                # 3. Verify uploaded images render on homepage Hero Carousel & Mobile Strip
                purge_homepage_cache()
                cache.clear()
                home_html = self.client.get("/", HTTP_HOST="tipsycart.in").content.decode("utf-8")
                self.assertIn(card.get_hero_image_url(), home_html)
                self.assertIn(feat.get_image_url(), home_html)

                # 4. Edit existing card without re-uploading preserves uploaded image & settings
                edit_resp = self.client.post(
                    f"/admin/Homepage/heropromocard/{card.pk}/change/",
                    data={
                        "badge_text": "Updated Offer Badge",
                        "badge_tone": "pink",
                        "theme": "pink",
                        "title": "Uploaded JPG Hero Card",
                        "short_description": "Edited copy keeps image",
                        "category": str(self.cat.pk),
                        "cta_text": "→",
                        "target_url": "",
                        "image_url": "",
                        "mobile_image_url": "",
                        "is_active": "on",
                        "show_on_desktop": "on",
                        "show_on_mobile": "on",
                        "display_order": "1",
                    },
                    HTTP_HOST="tipsycart.in",
                )
                self.assertEqual(edit_resp.status_code, 302)
                card.refresh_from_db()
                self.assertEqual(card.badge_text, "Updated Offer Badge")
                self.assertTrue(card.image.name.startswith("hero_cards/"))

    def test_resilient_storage_recovers_from_cloudinary_not_allowed_quota_error(self):
        import tempfile
        from unittest import mock
        import cloudinary.exceptions
        from cloudinary_storage.storage import MediaCloudinaryStorage
        from django.core.cache import cache
        from django.test import override_settings
        from config.storage import ResilientMediaStorage
        from Homepage.models import HeroPromoCard
        from Homepage.signals import purge_homepage_cache

        with tempfile.TemporaryDirectory() as tmp_media:
            with override_settings(
                MEDIA_ROOT=tmp_media,
                MEDIA_URL="/media/",
                CLOUDINARY_STORAGE_ENABLED=True,
                CLOUDINARY_CLOUD_NAME="demo",
                CLOUDINARY_API_KEY="key",
                CLOUDINARY_API_SECRET="secret",
            ):
                card = HeroPromoCard.objects.create(
                    badge_text="Up to 40% OFF",
                    title="Beauty & Offers Card",
                    short_description="Before upload",
                    display_order=1,
                    is_active=True,
                    show_on_desktop=True,
                    show_on_mobile=True,
                )

                img_field = HeroPromoCard._meta.get_field("image")
                mobile_field = HeroPromoCard._meta.get_field("mobile_image")
                old_img_storage = img_field.storage
                old_mob_storage = mobile_field.storage
                resilient = ResilientMediaStorage()
                img_field.storage = resilient
                mobile_field.storage = resilient

                try:
                    self.client.force_login(self.staff)
                    png_file = self._make_test_image("quota_fallback.png", fmt="PNG")
                    with mock.patch.object(
                        MediaCloudinaryStorage,
                        "_save",
                        side_effect=cloudinary.exceptions.NotAllowed(
                            "Uploading is restricted for this account because it has exceeded its Free plan's monthly credit allowance"
                        ),
                    ), mock.patch(
                        "cloudinary.CloudinaryResource.url",
                        new_callable=mock.PropertyMock,
                        return_value="https://res.cloudinary.com/demo/image/upload/media/hero_cards/existing.png",
                    ):
                        resp = self.client.post(
                            f"/admin/Homepage/heropromocard/{card.pk}/change/",
                            data={
                                "badge_text": "Up to 40% OFF",
                                "badge_tone": "pink",
                                "theme": "pink",
                                "title": "Beauty & Offers Card",
                                "short_description": "Saved even when Cloudinary quota hit",
                                "category": str(self.cat.pk),
                                "cta_text": "→",
                                "target_url": "",
                                "image": png_file,
                                "image_url": "",
                                "mobile_image_url": "",
                                "is_active": "on",
                                "show_on_desktop": "on",
                                "show_on_mobile": "on",
                                "display_order": "1",
                            },
                            HTTP_HOST="tipsycart.in",
                        )
                        self.assertEqual(resp.status_code, 302)
                        card.refresh_from_db()
                        self.assertTrue(resilient.is_local_file(card.image.name))
                        self.assertTrue(card.get_hero_image_url().startswith("/media/hero_cards/"))

                        # Existing Cloudinary paths not stored locally keep resolving via Cloudinary
                        self.assertFalse(resilient.is_local_file("hero_cards/existing"))
                        self.assertIn("res.cloudinary.com", resilient.url("hero_cards/existing"))

                        purge_homepage_cache()
                        cache.clear()
                        home_html = self.client.get("/", HTTP_HOST="tipsycart.in").content.decode("utf-8")
                        self.assertIn(card.get_hero_image_url(), home_html)
                finally:
                    img_field.storage = old_img_storage
                    mobile_field.storage = old_mob_storage

    def test_resilient_storage_saves_to_cloudinary_when_available(self):
        import tempfile
        from unittest import mock
        from cloudinary_storage.storage import MediaCloudinaryStorage
        from django.core.cache import cache
        from django.test import override_settings
        from config.storage import ResilientMediaStorage
        from Homepage.models import HeroPromoCard
        from Homepage.signals import purge_homepage_cache

        with tempfile.TemporaryDirectory() as tmp_media:
            with override_settings(
                MEDIA_ROOT=tmp_media,
                MEDIA_URL="/media/",
                CLOUDINARY_STORAGE_ENABLED=True,
                CLOUDINARY_CLOUD_NAME="demo",
                CLOUDINARY_API_KEY="key",
                CLOUDINARY_API_SECRET="secret",
            ):
                card = HeroPromoCard.objects.create(
                    badge_text="Cloudinary Active",
                    title="Cloud Hero Card",
                    short_description="Uploaded to Cloudinary",
                    display_order=1,
                    is_active=True,
                    show_on_desktop=True,
                    show_on_mobile=True,
                )
                img_field = HeroPromoCard._meta.get_field("image")
                mobile_field = HeroPromoCard._meta.get_field("mobile_image")
                old_img_storage = img_field.storage
                old_mob_storage = mobile_field.storage
                resilient = ResilientMediaStorage()
                img_field.storage = resilient
                mobile_field.storage = resilient

                try:
                    self.client.force_login(self.staff)
                    jpg_file = self._make_test_image("cloud_upload.jpg", fmt="JPEG")
                    with mock.patch.object(
                        MediaCloudinaryStorage,
                        "_save",
                        return_value="media/hero_cards/cloud_upload",
                    ), mock.patch(
                        "cloudinary.CloudinaryResource.url",
                        new_callable=mock.PropertyMock,
                        return_value="https://res.cloudinary.com/demo/image/upload/media/hero_cards/cloud_upload.jpg",
                    ):
                        resp = self.client.post(
                            f"/admin/Homepage/heropromocard/{card.pk}/change/",
                            data={
                                "badge_text": "Cloudinary Active",
                                "badge_tone": "pink",
                                "theme": "pink",
                                "title": "Cloud Hero Card",
                                "short_description": "Uploaded to Cloudinary",
                                "category": str(self.cat.pk),
                                "cta_text": "→",
                                "target_url": "",
                                "image": jpg_file,
                                "image_url": "",
                                "mobile_image_url": "",
                                "is_active": "on",
                                "show_on_desktop": "on",
                                "show_on_mobile": "on",
                                "display_order": "1",
                            },
                            HTTP_HOST="tipsycart.in",
                        )
                        self.assertEqual(resp.status_code, 302)
                        card.refresh_from_db()
                        self.assertEqual(card.image.name, "media/hero_cards/cloud_upload")
                        self.assertFalse(resilient.is_local_file(card.image.name))
                        self.assertEqual(
                            card.get_hero_image_url(),
                            "https://res.cloudinary.com/demo/image/upload/media/hero_cards/cloud_upload.jpg",
                        )

                        purge_homepage_cache()
                        cache.clear()
                        home_html = self.client.get("/", HTTP_HOST="tipsycart.in").content.decode("utf-8")
                        self.assertIn(
                            "https://res.cloudinary.com/demo/image/upload/media/hero_cards/cloud_upload.jpg",
                            home_html,
                        )
                finally:
                    img_field.storage = old_img_storage
                    mobile_field.storage = old_mob_storage

    def test_corrupt_uploaded_image_shows_validation_error_not_500(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        self.client.force_login(self.staff)
        bad_file = SimpleUploadedFile("broken.png", b"not-a-valid-png-payload", content_type="image/png")
        resp = self.client.post(
            "/admin/Homepage/herofeatureitem/add/",
            data={
                "title": "Broken Image Feature",
                "subtitle": "Should fail validation",
                "icon_key": "truck",
                "target_url": "",
                "image": bad_file,
                "image_url": "",
                "is_active": "on",
                "show_on_desktop": "on",
                "show_on_mobile": "on",
                "display_order": "1",
            },
            HTTP_HOST="tipsycart.in",
        )
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode("utf-8")
        self.assertIn("errornote", html)

    def test_hero_card_rejects_low_resolution_image_and_css_preserves_full_composition(self):
        import tempfile
        from django.conf import settings
        from django.test import override_settings

        self.client.force_login(self.staff)
        # Tiny 100x80 image must be rejected cleanly with validation error, not HTTP 500
        low_res = self._make_test_image("tiny_blurry.webp", fmt="WEBP", size=(100, 80))
        resp = self.client.post(
            "/admin/Homepage/heropromocard/add/",
            data={
                "badge_text": "Fresh",
                "badge_tone": "green",
                "theme": "mint",
                "title": "Low Res Test Card",
                "short_description": "Should fail min resolution",
                "category": str(self.cat.pk),
                "cta_text": "→",
                "target_url": "",
                "image": low_res,
                "image_url": "",
                "mobile_image_url": "",
                "is_active": "on",
                "show_on_desktop": "on",
                "show_on_mobile": "on",
                "display_order": "1",
            },
            HTTP_HOST="tipsycart.in",
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn("resolution", resp.content.decode("utf-8"))

        # Valid high-resolution WebP image must succeed cleanly
        with tempfile.TemporaryDirectory() as tmp_media:
            with override_settings(
                MEDIA_ROOT=tmp_media,
                MEDIA_URL="/media/",
                CLOUDINARY_STORAGE_ENABLED=False,
                STORAGES={
                    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
                    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
                },
            ):
                hi_webp = self._make_test_image("crisp_card.webp", fmt="WEBP", size=(1200, 900))
                ok_resp = self.client.post(
                    "/admin/Homepage/heropromocard/add/",
                    data={
                        "badge_text": "Crisp WebP",
                        "badge_tone": "green",
                        "theme": "mint",
                        "title": "Crisp WebP Hero Card",
                        "short_description": "Full 4:3 composition preserved",
                        "category": str(self.cat.pk),
                        "cta_text": "→",
                        "target_url": "",
                        "image": hi_webp,
                        "image_url": "",
                        "mobile_image_url": "",
                        "is_active": "on",
                        "show_on_desktop": "on",
                        "show_on_mobile": "on",
                        "display_order": "2",
                    },
                    HTTP_HOST="tipsycart.in",
                )
                self.assertEqual(ok_resp.status_code, 302)

        css_src = (
            settings.BASE_DIR / "Homepage" / "static" / "home" / "css" / "homepage_redesign.css"
        ).read_text(encoding="utf-8")
        self.assertIn("aspect-ratio: 4 / 3;", css_src)
        self.assertIn("object-fit: contain;", css_src)
        self.assertIn("object-position: center center;", css_src)
        self.assertNotIn(".tc-hero-cat-card:hover .tc-hero-cat-img", css_src)


class HomepageAPITests(TestCase):
    def setUp(self):
        from Homepage.models import (
            DayWiseOffer,
            HeroBanner,
            HeroFeatureItem,
            HeroPromoCard,
            PromoBannerCard,
            StoreSetting,
        )

        # Isolate API tests from migration-seeded storefront defaults inside this TestCase transaction.
        DayWiseOffer.objects.all().delete()
        HeroPromoCard.objects.all().delete()
        HeroFeatureItem.objects.all().delete()
        HeroBanner.objects.all().delete()
        PromoBannerCard.objects.all().delete()
        StoreSetting.objects.all().delete()
        Coupon.objects.all().delete()
        Product.objects.all().delete()
        Subcategory.objects.all().delete()
        Category.objects.all().delete()
        cache.clear()

    def tearDown(self):
        cache.clear()

    def test_homepage_api_empty_state_and_read_only(self):
        from Homepage.models import StoreSetting

        # Public GET works with empty database and does not auto-seed or create StoreSetting
        resp = self.client.get("/api/homepage/")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()

        self.assertEqual(data["hero_banner"], {"desktop": None, "mobile": None})
        self.assertEqual(data["hero_promo_cards"], {"desktop": [], "mobile": []})
        self.assertEqual(data["hero_feature_items"], {"desktop": [], "mobile": []})
        self.assertEqual(data["daywise_offers"], [])
        self.assertEqual(data["promo_banner_cards"], [])
        self.assertIsNone(data["store_setting"])
        self.assertIsNone(data["first_order_offer"])
        self.assertEqual(data["todays_deals"]["is_expired"], False)
        self.assertEqual(data["todays_deals"]["items"], [])

        self.assertFalse(StoreSetting.objects.exists())
        self.assertFalse(Product.objects.exists())
        self.assertFalse(Category.objects.exists())

        # Endpoint is strictly read-only
        post_resp = self.client.post("/api/homepage/", data={}, content_type="application/json")
        self.assertEqual(post_resp.status_code, 405)

    def test_homepage_api_populated_structure_and_deals_expiry(self):
        from datetime import timedelta
        from Homepage.models import (
            DayWiseOffer,
            HeroBanner,
            HeroFeatureItem,
            HeroPromoCard,
            PromoBannerCard,
            StoreSetting,
        )

        now = timezone.now()
        today_weekday = timezone.localtime(now).weekday()

        cat = Category.objects.create(
            name="Fresh Produce API",
            slug="fresh-produce-api",
            is_active=True,
            approval_status="approved",
        )
        deal_prod = Product.objects.create(
            name="API Deal Mango",
            category=cat.name,
            category_ref=cat,
            price=Decimal("120.00"),
            original_price=Decimal("150.00"),
            discount_enabled=True,
            discount_type="percentage",
            discount_value=Decimal("20.00"),
            is_deal_of_the_day=True,
            stock=15,
            is_active=True,
            is_available=True,
            approval_status="approved",
            image_url="https://cdn.example.com/mango.jpg",
        )
        store_setting = StoreSetting.objects.create(
            store_name="TipsyCart",
            delivery_fee=Decimal("25.00"),
            free_delivery_threshold=Decimal("89.00"),
            deals_title="Flash Deals",
            deals_timer_mode="fixed_datetime",
            deals_end_datetime=now + timedelta(hours=2),
        )
        HeroBanner.objects.create(
            badge_text="KANPUR STORE",
            title="Desktop Banner Title",
            title_highlight="Banner",
            subtitle="Fresh essentials",
            button_text="Shop Now",
            button_link="/categories/",
            image_url="https://cdn.example.com/hero-desktop.png",
            mobile_title="Mobile Banner Title",
            mobile_image_url="https://cdn.example.com/hero-mobile.png",
            show_on_desktop=True,
            show_on_mobile=True,
            is_active=True,
        )
        HeroPromoCard.objects.create(
            title="Fresh & Healthy",
            short_description="Farm produce",
            badge_text="Up to 30% OFF",
            badge_tone="green",
            theme="mint",
            category=cat,
            image_url="https://cdn.example.com/promo-desktop.webp",
            mobile_image_url="https://cdn.example.com/promo-mobile.webp",
            show_on_desktop=True,
            show_on_mobile=True,
            is_active=True,
        )
        HeroFeatureItem.objects.create(
            title="10 km Delivery",
            subtitle="in Kanpur",
            icon_key="truck",
            image_url="https://cdn.example.com/feature-truck.png",
            target_url="/shipping-delivery/",
            show_on_desktop=True,
            show_on_mobile=True,
            is_active=True,
        )
        DayWiseOffer.objects.create(
            day_of_week=today_weekday,
            title="Today Special",
            subtitle="Handpicked deals",
            badge_text="TODAY",
            category=cat,
            image_url="https://cdn.example.com/daywise.jpg",
            is_active=True,
        )
        PromoBannerCard.objects.create(
            title="Under ₹99 Store",
            subtitle="Daily picks",
            badge_text="BUDGET",
            link_type="under_99",
            image_url="https://cdn.example.com/spot.jpg",
            theme="lavender",
            is_active=True,
        )
        Coupon.objects.create(
            code="FIRST50",
            discount_type="fixed",
            discount_value=Decimal("50.00"),
            min_order_amount=Decimal("299.00"),
            first_order_only=True,
            per_user_limit=1,
            exclude_discounted_items=True,
            is_active=True,
        )

        resp = self.client.get("/api/homepage/")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()

        self.assertEqual(data["hero_banner"]["desktop"]["title"], "Desktop Banner Title")
        self.assertEqual(data["hero_banner"]["desktop"]["image_url"], "https://cdn.example.com/hero-desktop.png")
        self.assertEqual(data["hero_banner"]["mobile"]["title"], "Mobile Banner Title")
        self.assertEqual(data["hero_banner"]["mobile"]["image_url"], "https://cdn.example.com/hero-mobile.png")

        self.assertEqual(len(data["hero_promo_cards"]["desktop"]), 1)
        self.assertEqual(data["hero_promo_cards"]["desktop"][0]["image_url"], "https://cdn.example.com/promo-desktop.webp")
        self.assertEqual(data["hero_promo_cards"]["mobile"][0]["mobile_image_url"], "https://cdn.example.com/promo-mobile.webp")

        self.assertEqual(len(data["hero_feature_items"]["desktop"]), 1)
        self.assertEqual(data["hero_feature_items"]["mobile"][0]["image_url"], "https://cdn.example.com/feature-truck.png")

        self.assertEqual(len(data["daywise_offers"]), 1)
        self.assertTrue(data["daywise_offers"][0]["is_today"])
        self.assertEqual(data["daywise_offers"][0]["image_url"], "https://cdn.example.com/daywise.jpg")

        self.assertEqual(len(data["promo_banner_cards"]), 1)
        self.assertEqual(data["promo_banner_cards"][0]["target_url"], "/shop/?max_price=99")

        self.assertEqual(data["store_setting"]["store_name"], "TipsyCart")
        self.assertEqual(data["store_setting"]["delivery_fee"], "25.00")
        self.assertEqual(data["store_setting"]["free_delivery_threshold"], "89.00")
        self.assertFalse(data["store_setting"]["is_deals_expired"])

        self.assertIsNotNone(data["first_order_offer"])
        self.assertEqual(data["first_order_offer"]["code"], "FIRST50")

        self.assertEqual(data["todays_deals"]["title"], "Flash Deals")
        self.assertEqual(data["todays_deals"]["timer_mode"], "fixed_datetime")
        self.assertIsNotNone(data["todays_deals"]["end_datetime"])
        self.assertFalse(data["todays_deals"]["is_expired"])
        self.assertEqual(data["todays_deals"]["items"][0]["id"], deal_prod.id)
        self.assertEqual(data["todays_deals"]["items"][0]["image_url"], "https://cdn.example.com/mango.jpg")

        # Expired fixed_datetime clears active Today's Deals and reports is_expired=True
        store_setting.deals_end_datetime = now - timedelta(minutes=5)
        store_setting.save(update_fields=["deals_end_datetime"])

        exp_resp = self.client.get("/api/homepage/")
        self.assertEqual(exp_resp.status_code, 200)
        exp_data = exp_resp.json()
        self.assertTrue(exp_data["store_setting"]["is_deals_expired"])
        self.assertTrue(exp_data["todays_deals"]["is_expired"])
        self.assertEqual(exp_data["todays_deals"]["items"], [])


class MobileFaqAndContactApiTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_faqs_api_returns_fallback_and_active_db_faqs(self):
        res_fallback = self.client.get("/api/faqs/")
        self.assertEqual(res_fallback.status_code, 200)
        fallback_data = res_fallback.json()
        self.assertTrue(fallback_data["success"])
        self.assertGreaterEqual(len(fallback_data["faqs"]), 3)
        self.assertIn("email", fallback_data["support"])

        FAQItem.objects.create(
            question="Do you deliver same day in Kanpur?",
            answer="Yes, local Kanpur deliveries arrive same day.",
            display_order=1,
            is_active=True,
        )
        FAQItem.objects.create(
            question="Inactive hidden question",
            answer="Should not appear.",
            display_order=2,
            is_active=False,
        )
        res_db = self.client.get("/api/faqs/")
        self.assertEqual(res_db.status_code, 200)
        db_data = res_db.json()
        self.assertEqual(len(db_data["faqs"]), 1)
        self.assertEqual(db_data["faqs"][0]["question"], "Do you deliver same day in Kanpur?")

    @patch("Homepage.mobile_api_views.send_contact_support_email", return_value=(True, "Message sent to support."))
    def test_mobile_contact_api_validates_and_sends(self, mock_send):
        bad_res = self.client.post(
            "/api/contact/",
            data=json.dumps({"name": "A", "email": "bad", "subject": "order", "message": "short"}),
            content_type="application/json",
        )
        self.assertEqual(bad_res.status_code, 400)
        mock_send.assert_not_called()

        ok_res = self.client.post(
            "/api/contact/",
            data=json.dumps({
                "name": "Priya Sharma",
                "email": "priya@example.com",
                "subject": "order",
                "message": "Please share the dispatch status for my order #102.",
            }),
            content_type="application/json",
        )
        self.assertEqual(ok_res.status_code, 200)
        self.assertTrue(ok_res.json()["success"])
        mock_send.assert_called_once()


class MobileTrackOrderAndNewsletterApiTests(TestCase):
    def setUp(self):
        cache.clear()
        User = get_user_model()
        self.user = User.objects.create_user(
            username="trackowner",
            email="trackowner@tipsycart.in",
            password="StrongPass!123",
        )
        self.other = User.objects.create_user(
            username="trackstranger",
            email="stranger@tipsycart.in",
            password="StrongPass!123",
        )
        self.staff_user = User.objects.create_user(
            username="trackstaff",
            email="staff@tipsycart.in",
            password="StrongPass!123",
            is_staff=True,
        )
        from rest_framework.authtoken.models import Token
        self.owner_token = Token.objects.create(user=self.user)
        self.other_token = Token.objects.create(user=self.other)
        self.staff_token = Token.objects.create(user=self.staff_user)
        self.order = Order.objects.create(
            user=self.user,
            full_name="Meera Kanpur",
            phone="9876543210",
            address="42 Swaroop Nagar, Kanpur",
            city="Kanpur",
            state="Uttar Pradesh",
            pincode="208002",
            total_amount=Decimal("299.00"),
            payment_method="COD",
            status="Confirmed",
            delivery_latitude=Decimal("26.472500"),
            delivery_longitude=Decimal("80.313000"),
        )

    def test_track_order_api_privacy_and_owner_access(self):
        # Unauthenticated guests must be rejected (no guest order lookup or enumeration)
        self.assertEqual(self.client.get("/api/track-order/?order_id=abc").status_code, 401)
        self.assertEqual(self.client.get("/api/track-order/?order_id=999999").status_code, 401)
        anon_res = self.client.get(f"/api/track-order/?order_id=%23{self.order.id}")
        self.assertEqual(anon_res.status_code, 401)
        self.assertNotIn("Meera Kanpur", anon_res.content.decode("utf-8"))
        self.assertNotIn("42 Swaroop Nagar", anon_res.content.decode("utf-8"))

        # Customer B must never access Customer A's order or distinguish it from a nonexistent ID
        other_client = Client(HTTP_AUTHORIZATION=f"Token {self.other_token.key}")
        self.assertEqual(other_client.get("/api/track-order/?order_id=abc").status_code, 400)
        other_missing_res = other_client.get("/api/track-order/?order_id=999999")
        other_order_res = other_client.get(f"/api/track-order/?order_id={self.order.id}")
        self.assertEqual(other_missing_res.status_code, 404)
        self.assertEqual(other_order_res.status_code, 404)
        other_body = other_order_res.content.decode("utf-8")
        self.assertNotIn("Meera Kanpur", other_body)
        self.assertNotIn("42 Swaroop Nagar", other_body)
        self.assertNotIn("9876543210", other_body)
        self.assertNotIn("299.00", other_body)

        # Customer A (owner) can track their own order with full live_tracking dict
        owner_client = Client(HTTP_AUTHORIZATION=f"Token {self.owner_token.key}")
        owner_res = owner_client.get(f"/api/track-order/?order_id={self.order.id}")
        self.assertEqual(owner_res.status_code, 200)
        owner_json = owner_res.json()
        self.assertFalse(owner_json["privacy_protected"])
        self.assertTrue(owner_json["can_view_live_tracking"])
        self.assertEqual(owner_json["customer_label"], "Meera Kanpur")
        self.assertIsInstance(owner_json["live_tracking"], dict)
        self.assertEqual(owner_json["live_tracking"]["order_id"], self.order.id)
        self.assertIn("steps", owner_json["step_info"])

        # Staff/Admin retains authorized tracking access
        staff_client = Client(HTTP_AUTHORIZATION=f"Token {self.staff_token.key}")
        staff_res = staff_client.get(f"/api/track-order/?order_id={self.order.id}")
        self.assertEqual(staff_res.status_code, 200)
        self.assertEqual(staff_res.json()["order_id"], self.order.id)

        # SSR /track-order/ also blocks guests and Customer B while allowing Customer A & staff
        guest_ssr = self.client.get(f"/track-order/?order_id={self.order.id}").content.decode("utf-8")
        self.assertNotIn("Meera Kanpur", guest_ssr)
        self.assertNotIn("42 Swaroop Nagar", guest_ssr)
        self.assertIn("Please sign in to track your order", guest_ssr)

        stranger_ssr_client = Client()
        stranger_ssr_client.force_login(self.other)
        stranger_ssr = stranger_ssr_client.get(f"/track-order/?order_id={self.order.id}").content.decode("utf-8")
        self.assertNotIn("Meera Kanpur", stranger_ssr)
        self.assertNotIn("42 Swaroop Nagar", stranger_ssr)
        self.assertNotIn("299.00", stranger_ssr)
        self.assertIn("No order found with ID", stranger_ssr)

        owner_ssr_client = Client()
        owner_ssr_client.force_login(self.user)
        owner_ssr = owner_ssr_client.get(f"/track-order/?order_id={self.order.id}").content.decode("utf-8")
        self.assertIn("Meera Kanpur", owner_ssr)
        self.assertIn("tc-live-tracking-root", owner_ssr)

        # /orders/api/track/<id>/ must enforce identical guest 401 & anti-enumeration 404
        self.assertEqual(self.client.get(f"/orders/api/track/{self.order.id}/").status_code, 401)
        self.assertEqual(other_client.get(f"/orders/api/track/{self.order.id}/").status_code, 404)
        self.assertEqual(other_client.get("/orders/api/track/999999/").status_code, 404)
        self.assertEqual(owner_client.get(f"/orders/api/track/{self.order.id}/").status_code, 200)
        self.assertEqual(staff_client.get(f"/orders/api/track/{self.order.id}/").status_code, 200)

    def test_categories_page_includes_approved_drilldown_json(self):
        from products.models import Category, Subcategory

        approved_cat = Category.objects.create(
            name="Approved Veg",
            slug="approved-veg",
            is_active=True,
            approval_status="approved",
        )
        approved_sub = Subcategory.objects.create(
            category=approved_cat,
            name="Leafy Greens",
            slug="leafy-greens",
            is_active=True,
            approval_status="approved",
        )
        pending_sub = Subcategory.objects.create(
            category=approved_cat,
            name="Pending Subcat",
            slug="pending-subcat",
            is_active=True,
            approval_status="pending",
        )

        html = self.client.get("/categories/", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        self.assertIn("tc-categories-drilldown-json", html)
        self.assertIn(approved_sub.name, html)
        self.assertNotIn(pending_sub.name, html)

    def test_homepage_api_exposes_admin_mobile_welcome_card_and_section_controls(self):
        from Homepage.models import HeroBanner, StoreSetting

        HeroBanner.objects.create(
            title="Desktop Only Website Hero",
            subtitle="Desktop website subtitle",
            show_on_desktop=True,
            show_on_mobile=True,
            is_active=True,
        )
        setting = StoreSetting.get_settings()
        setting.mobile_welcome_title = "Custom Admin Welcome"
        setting.mobile_welcome_subtitle = "Delivered in 30 mins"
        setting.mobile_welcome_cta_text = "Browse Now"
        setting.mobile_welcome_cta_link = "/categories/"
        setting.show_mobile_todays_deals = False
        setting.save()

        resp = self.client.get("/api/homepage/")
        self.assertEqual(resp.status_code, 200)
        payload = resp.json()
        self.assertEqual(payload["mobile_welcome_card"]["title"], "Custom Admin Welcome")
        self.assertEqual(payload["mobile_welcome_card"]["subtitle"], "Delivered in 30 mins")
        self.assertEqual(payload["mobile_welcome_card"]["cta_text"], "Browse Now")
        self.assertNotEqual(payload["mobile_welcome_card"]["title"], "Desktop Only Website Hero")
        self.assertFalse(payload["mobile_sections"]["visibility"]["todays_deals"])
        self.assertIn("explore_categories", payload["mobile_sections"]["order"])

    def test_newsletter_subscribe_api_validates_and_persists(self):
        from Homepage.models import NewsletterSubscriber

        bad_res = self.client.post(
            "/api/newsletter/subscribe/",
            data=json.dumps({"email": "not-an-email"}),
            content_type="application/json",
        )
        self.assertEqual(bad_res.status_code, 400)

        ok_res = self.client.post(
            "/api/newsletter/subscribe/",
            data=json.dumps({"email": "Reader@TipsyCart.in"}),
            content_type="application/json",
        )
        self.assertEqual(ok_res.status_code, 200)
        ok_data = ok_res.json()
        self.assertTrue(ok_data["success"])
        self.assertFalse(ok_data["already_subscribed"])
        self.assertTrue(NewsletterSubscriber.objects.filter(email="reader@tipsycart.in").exists())

        dup_res = self.client.post(
            "/api/newsletter/subscribe/",
            data=json.dumps({"email": "reader@tipsycart.in"}),
            content_type="application/json",
        )
        self.assertEqual(dup_res.status_code, 200)
        self.assertTrue(dup_res.json()["already_subscribed"])


class Phase11QuantitySyncBrandingAndSharingTests(TestCase):
    def setUp(self):
        cache.clear()
        User = get_user_model()
        self.admin_user = User.objects.create_superuser("p11_admin", "p11_admin@tipsycart.in", "AdminPass!2026P11")
        self.cat = Category.objects.create(
            name="Phase11 Essentials",
            slug="phase11-essentials",
            is_active=True,
            approval_status="approved",
        )
        self.simple_prod = Product.objects.create(
            name="Phase11 Sync Honey 500g",
            brand="Kanpur Farms",
            category=self.cat.name,
            category_ref=self.cat,
            product_type="simple",
            price=Decimal("240.00"),
            original_price=Decimal("300.00"),
            stock=15,
            is_available=True,
            is_active=True,
            approval_status="approved",
        )
        self.var_prod = Product.objects.create(
            name="Phase11 Variable Atta",
            brand="Kanpur Farms",
            category=self.cat.name,
            category_ref=self.cat,
            product_type="variable",
            price=Decimal("180.00"),
            original_price=Decimal("200.00"),
            stock=10,
            is_available=True,
            is_active=True,
            approval_status="approved",
        )
        self.size_5kg = ProductSize.objects.create(product=self.var_prod, name="5 kg", display_order=1)
        self.var_5kg = ProductVariant.objects.create(
            product=self.var_prod,
            size=self.size_5kg,
            variant_name="5 kg Pack",
            sku="ATTA-5KG-P11",
            price=Decimal("180.00"),
            original_price=Decimal("200.00"),
            stock=10,
            is_active=True,
        )

    def tearDown(self):
        cache.clear()

    def _login_admin(self, client):
        client.force_login(self.admin_user)
        sess = client.session
        sess["admin_mfa_verified_uid"] = self.admin_user.pk
        sess.save()

    def test_admin_quick_update_inventory_and_variant_save_sync_with_detail_and_apis(self):
        admin_client = Client()
        self._login_admin(admin_client)
        pub_client = Client()

        # 1. Quick update simple product stock to 7
        qu_simple = admin_client.post(
            f"/admin/products/product/{self.simple_prod.id}/quick-update/",
            data=json.dumps({
                "original_price": "300.00",
                "selling_price": "240.00",
                "use_selling_price": True,
                "discount_value": "20.00",
                "discount_type": "percentage",
                "stock": "7",
                "variant_id": None,
            }),
            content_type="application/json",
            HTTP_HOST="tipsycart.in",
        )
        self.assertEqual(qu_simple.status_code, 200)
        self.assertEqual(qu_simple.json()["stock"], 7)

        # Admin changelist, product detail page, stock API, and public products JSON all report 7
        changelist = admin_client.get("/admin/products/product/", {"q": self.simple_prod.name}, HTTP_HOST="tipsycart.in")
        self.assertContains(changelist, "LOW: 7 left")

        detail_resp = pub_client.get(f"/product/{self.simple_prod.id}/", HTTP_HOST="tipsycart.in")
        self.assertEqual(detail_resp.status_code, 200)
        self.assertIn("no-store", detail_resp.get("Cache-Control", ""))
        self.assertContains(detail_resp, "7 available")

        stock_api = pub_client.get(f"/api/product/{self.simple_prod.id}/stock/", HTTP_HOST="tipsycart.in")
        self.assertEqual(stock_api.status_code, 200)
        self.assertEqual(stock_api.json()["stock"], 7)
        self.assertTrue(stock_api.json()["is_available"])

        products_api = pub_client.get("/orders/api/products/", HTTP_HOST="tipsycart.in")
        self.assertEqual(products_api.status_code, 200)
        matched = next(p for p in products_api.json()["products"] if p["id"] == self.simple_prod.id)
        self.assertEqual(matched["stock"], 7)

        # 2. Variable product inventory_view update syncs single variant & detail page
        inv_post = admin_client.post(
            "/admin/inventory/",
            {"action": "update_stock", "product_id": str(self.var_prod.id), "new_stock": "4"},
            HTTP_HOST="tipsycart.in",
        )
        self.assertEqual(inv_post.status_code, 302)
        self.var_prod.refresh_from_db()
        self.var_5kg.refresh_from_db()
        self.assertEqual(self.var_prod.stock, 4)
        self.assertEqual(self.var_5kg.stock, 4)

        var_stock_api = pub_client.get(f"/api/product/{self.var_prod.id}/stock/", HTTP_HOST="tipsycart.in")
        self.assertEqual(var_stock_api.status_code, 200)
        self.assertEqual(var_stock_api.json()["total_stock"], 4)
        self.assertEqual(var_stock_api.json()["variants"][0]["stock"], 4)

    def test_google_branding_favicon_manifest_robots_and_whatsapp_share(self):
        import io as _io
        from django.conf import settings as _settings
        from PIL import Image as _Image

        # Favicon & manifest routes
        fav_resp = self.client.get("/favicon.ico", HTTP_HOST="tipsycart.in")
        self.assertEqual(fav_resp.status_code, 200)
        self.assertIn(fav_resp["Content-Type"], ("image/x-icon", "image/png"))
        with _Image.open(_io.BytesIO(fav_resp.content)) as fav_img:
            self.assertEqual(fav_img.width, fav_img.height)
            ico_sizes = fav_img.info.get("sizes") or set()
            self.assertIn((48, 48), ico_sizes)
            self.assertIn((96, 96), ico_sizes)

        # Derived static square PNG icon files match exact declared sizes
        expected_pngs = {
            "favicon-48x48.png": (48, 48),
            "favicon-96x96.png": (96, 96),
            "favicon-192x192.png": (192, 192),
            "apple-touch-icon.png": (180, 180),
            "tipsycart-logo.png": (512, 512),
        }
        for fname, dims in expected_pngs.items():
            fpath = _settings.BASE_DIR / "Homepage" / "static" / "home" / "images" / fname
            self.assertTrue(fpath.exists(), f"Missing branding icon asset: {fname}")
            with _Image.open(fpath) as icon_img:
                self.assertEqual(icon_img.size, dims)
                self.assertEqual(icon_img.width, icon_img.height)

        manifest_resp = self.client.get("/site.webmanifest", HTTP_HOST="tipsycart.in")
        self.assertEqual(manifest_resp.status_code, 200)
        self.assertIn("application/manifest+json", manifest_resp["Content-Type"])
        manifest_data = json.loads(manifest_resp.content.decode("utf-8"))
        self.assertEqual(manifest_data["name"], "TipsyCart")
        self.assertEqual(manifest_data["short_name"], "TipsyCart")
        self.assertEqual(manifest_data["theme_color"], "#0f2544")
        self.assertEqual(manifest_data["icons"][0]["src"], "https://tipsycart.in/static/home/images/favicon-192x192.png")
        self.assertEqual(manifest_data["icons"][1]["src"], "https://tipsycart.in/static/home/images/tipsycart-logo.png")

        # Robots permits crawling branding assets
        robots_body = self.client.get("/robots.txt", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        self.assertIn("Allow: /static/", robots_body)
        self.assertIn("Allow: /favicon.ico", robots_body)
        self.assertIn("Allow: /site.webmanifest", robots_body)

        # Homepage metadata, branding links, schema logo, and share button
        home_html = self.client.get("/", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        self.assertIn('rel="icon" href="/favicon.ico" sizes="any"', home_html)
        self.assertIn('rel="shortcut icon" href="/favicon.ico"', home_html)
        self.assertIn('sizes="48x48" href="/static/home/images/favicon-48x48.png"', home_html)
        self.assertIn('sizes="96x96" href="/static/home/images/favicon-96x96.png"', home_html)
        self.assertIn('sizes="192x192" href="/static/home/images/favicon-192x192.png"', home_html)
        self.assertIn('sizes="512x512" href="/static/home/images/tipsycart-logo.png"', home_html)
        self.assertIn('rel="apple-touch-icon" sizes="180x180" href="/static/home/images/apple-touch-icon.png"', home_html)
        self.assertIn('rel="manifest" href="/site.webmanifest"', home_html)
        self.assertIn('property="og:site_name" content="TipsyCart"', home_html)
        self.assertIn('property="og:image" content="https://tipsycart.in/static/home/images/tipsycart-logo.png"', home_html)
        self.assertIn('property="og:image:width" content="512"', home_html)
        self.assertIn('property="og:image:height" content="512"', home_html)
        self.assertIn('name="twitter:image" content="https://tipsycart.in/static/home/images/tipsycart-logo.png"', home_html)
        self.assertIn('"image": "https://tipsycart.in/static/home/images/tipsycart-logo.png"', home_html)
        self.assertIn('id="tc-footer-share-btn"', home_html)
        self.assertIn('data-tc-share-btn', home_html)

        # Validate JSON-LD Organization.logo & WebSite schema + zero duplicate #organization on contact/about
        ld_matches = re.findall(r'<script\s+type="application/ld\+json">\s*(.*?)\s*</script>', home_html, re.S | re.I)
        blocks = [json.loads(raw) for raw in ld_matches]
        graph_nodes = [n for b in blocks for n in (b.get("@graph") or [b]) if isinstance(n, dict)]
        org_nodes = [n for n in graph_nodes if n.get("@id") == "https://tipsycart.in/#organization"]
        site_nodes = [n for n in graph_nodes if n.get("@type") == "WebSite"]
        self.assertEqual(len(org_nodes), 1)
        self.assertEqual(len(site_nodes), 1)
        self.assertEqual(org_nodes[0]["name"], "TipsyCart")
        self.assertEqual(org_nodes[0]["logo"]["@type"], "ImageObject")
        self.assertEqual(org_nodes[0]["logo"]["url"], "https://tipsycart.in/static/home/images/tipsycart-logo.png")
        self.assertEqual(org_nodes[0]["logo"]["width"], 512)
        self.assertEqual(org_nodes[0]["logo"]["height"], 512)
        self.assertEqual(site_nodes[0]["name"], "TipsyCart")

        contact_html = self.client.get("/contact/", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        c_blocks = [json.loads(raw) for raw in re.findall(r'<script\s+type="application/ld\+json">\s*(.*?)\s*</script>', contact_html, re.S | re.I)]
        c_org_defs = [n for b in c_blocks for n in (b.get("@graph") or [b]) if isinstance(n, dict) and n.get("@id") == "https://tipsycart.in/#organization"]
        self.assertEqual(len(c_org_defs), 1)

        # Product detail page has product-specific OG/Twitter tags & Share button (no 512x512 store logo dims leaked)
        det_html = self.client.get(f"/product/{self.simple_prod.id}/", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        self.assertIn('id="tc-product-share-btn"', det_html)
        self.assertIn(f'data-share-url="https://tipsycart.in/product/{self.simple_prod.id}/"', det_html)
        self.assertIn('property="og:type" content="product"', det_html)
        self.assertNotIn('property="og:image:width" content="512"', det_html)
        self.assertIn('name="twitter:url"', det_html)


class PolicyPagesAndFooterIntegrationTests(TestCase):
    POLICY_PATHS = [
        "/privacy-policy/",
        "/terms-and-conditions/",
        "/return-refund-policy/",
        "/shipping-delivery-policy/",
        "/contact-us/",
    ]
    LEGACY_PATHS = [
        "/terms-conditions/",
        "/returns-refunds/",
        "/shipping-delivery/",
        "/contact/",
    ]

    def test_all_five_policy_urls_and_legacy_aliases_return_200_without_login(self):
        self.client.logout()
        for path in self.POLICY_PATHS + self.LEGACY_PATHS:
            resp = self.client.get(path, HTTP_HOST="tipsycart.in")
            self.assertEqual(resp.status_code, 200, f"Public route failed: {path}")
            html = resp.content.decode("utf-8")
            self.assertIn("<title>", html)
            self.assertIn('name="description"', html)
            self.assertIn(
                f'<link rel="canonical" href="https://tipsycart.in{path}">',
                html,
            )
            self.assertIn("support@tipsycart.in", html)
            self.assertIn("#0f2544", html)
            self.assertIn("#f97316", html)

    def test_website_footer_contains_all_five_policy_links_and_robots_allows_them(self):
        home_html = self.client.get("/", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        footer_match = re.search(r'<footer class="site-footer">.*?</footer>', home_html, re.S)
        self.assertIsNotNone(footer_match)
        footer_html = footer_match.group(0)

        for path in self.POLICY_PATHS:
            self.assertIn(f'href="{path}"', footer_html, f"Footer missing link {path}")
            link_resp = self.client.get(path, HTTP_HOST="tipsycart.in")
            self.assertEqual(link_resp.status_code, 200)

        robots_txt = self.client.get("/robots.txt", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        for path in self.POLICY_PATHS:
            self.assertIn(f"Allow: {path}", robots_txt)

    def test_trailing_slash_append_slash_and_contact_us_post_form_action(self):
        html = self.client.get("/contact-us/", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        self.assertIn('action="/contact-us/"', html)
        no_slash_resp = self.client.get("/privacy-policy", HTTP_HOST="tipsycart.in")
        self.assertEqual(no_slash_resp.status_code, 301)
        self.assertTrue(no_slash_resp["Location"].endswith("/privacy-policy/"))

