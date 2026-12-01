from decimal import Decimal
import xml.etree.ElementTree as ET
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone

from products.models import Category, Subcategory, Product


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
                self.assertIn(f'<link rel="canonical" href="{expected}">', html)
                self.assertIn(f'<meta property="og:url" content="{expected}">', html)

    def test_search_page_has_noindex_follow_meta_tag(self):
        resp = self.client.get("/search/?q=soap", HTTP_HOST="tipsycart.in")
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode("utf-8")
        self.assertIn('<meta name="robots" content="noindex, follow">', html)
