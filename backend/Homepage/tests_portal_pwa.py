import io
import json
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from PIL import Image

from delivery.models import DeliveryPartner
from staff_portal.models import StaffProfile
from vendors.models import Shop, VendorProfile

User = get_user_model()


class PrivatePortalPWATests(TestCase):
    """Verify isolated private Vendor, Driver, and Picker PWAs and security isolation."""

    def setUp(self):
        self.password = "PortalPass!234"

        self.customer_user = User.objects.create_user(
            username="pwa_customer",
            email="customer_pwa@tipsycart.in",
            password=self.password,
        )

        self.shop = Shop.objects.create(
            name="PWA Test Shop",
            city="Kanpur",
            pincode="208001",
            is_active=True,
        )
        self.vendor_user = User.objects.create_user(
            username="pwa_vendor",
            email="vendor_pwa@tipsycart.in",
            password=self.password,
        )
        self.vendor = VendorProfile.objects.create(
            user=self.vendor_user,
            shop=self.shop,
            full_name="PWA Vendor Owner",
            phone="9876500001",
            email="vendor_pwa@tipsycart.in",
            status="active",
        )

        self.driver_user = User.objects.create_user(
            username="pwa_driver",
            email="driver_pwa@tipsycart.in",
            password=self.password,
        )
        self.driver = DeliveryPartner.objects.create(
            user=self.driver_user,
            full_name="PWA Driver",
            phone="9876500002",
            email="driver_pwa@tipsycart.in",
            is_active=True,
        )

        self.picker_user = User.objects.create_user(
            username="pwa_picker",
            email="picker_pwa@tipsycart.in",
            password=self.password,
        )
        self.picker = StaffProfile.objects.create(
            user=self.picker_user,
            full_name="PWA Picker",
            email="picker_pwa@tipsycart.in",
            role="inventory_manager",
            can_view_products=True,
            can_manage_inventory=True,
            can_pack_orders=True,
            is_active=True,
        )

        self.catalog_staff_user = User.objects.create_user(
            username="pwa_catalog_staff",
            email="catalog_pwa@tipsycart.in",
            password=self.password,
        )
        self.catalog_staff = StaffProfile.objects.create(
            user=self.catalog_staff_user,
            full_name="PWA Catalog Staff",
            email="catalog_pwa@tipsycart.in",
            role="product_manager",
            can_view_products=True,
            can_add_products=True,
            can_pack_orders=False,
            is_active=True,
        )

    def test_manifests_are_distinct_scoped_and_no_store_noindex(self):
        cases = [
            ("/vendor/manifest.webmanifest", "/vendor/", "/vendor/dashboard/", "TipsyCart Vendor"),
            ("/delivery/manifest.webmanifest", "/delivery/", "/delivery/dashboard/", "TipsyCart Driver"),
            ("/staff/picker.webmanifest", "/staff/", "/staff/packing/", "TipsyCart Picker"),
        ]
        seen_ids = set()
        seen_scopes = set()
        for url, scope, start_url, name in cases:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200, url)
            self.assertIn("application/manifest+json", resp["Content-Type"])
            self.assertIn("noindex", resp.get("X-Robots-Tag", ""))
            self.assertIn("no-store", resp.get("Cache-Control", ""))

            data = json.loads(resp.content.decode("utf-8"))
            self.assertEqual(data["name"], name)
            self.assertEqual(data["scope"], scope)
            self.assertEqual(data["start_url"], start_url)
            self.assertEqual(data["display"], "standalone")
            seen_ids.add(data["id"])
            seen_scopes.add(data["scope"])

            icon_sizes = {(ic["sizes"], ic["purpose"]) for ic in data["icons"]}
            self.assertIn(("192x192", "any"), icon_sizes)
            self.assertIn(("512x512", "any"), icon_sizes)
            self.assertIn(("512x512", "maskable"), icon_sizes)

        self.assertEqual(len(seen_ids), 3)
        self.assertEqual(len(seen_scopes), 3)

    def test_service_workers_strict_scope_no_cache_and_never_cache_private_html_or_apis(self):
        sw_cases = [
            ("/vendor/sw.js", "/vendor/"),
            ("/delivery/sw.js", "/delivery/"),
            ("/staff/sw.js", "/staff/"),
        ]
        for sw_url, expected_scope in sw_cases:
            resp = self.client.get(sw_url)
            self.assertEqual(resp.status_code, 200, sw_url)
            self.assertIn("application/javascript", resp["Content-Type"])
            self.assertEqual(resp.get("Service-Worker-Allowed"), expected_scope)
            self.assertIn("no-store", resp.get("Cache-Control", ""))
            self.assertIn("noindex", resp.get("X-Robots-Tag", ""))

            body = resp.content.decode("utf-8")
            self.assertIn(f'PORTAL_SCOPE = "{expected_scope}"', body)
            self.assertIn("self.skipWaiting()", body)
            self.assertIn("self.clients.claim()", body)
            self.assertIn("CLEAR_PORTAL_CACHE", body)
            self.assertIn('url.pathname.includes("/api/")', body)
            self.assertIn('url.pathname.includes("/login")', body)
            self.assertNotIn("/vendor/dashboard/", body)
            self.assertNotIn("/delivery/dashboard/", body)
            self.assertNotIn("/staff/packing/", body)

    def test_portal_icons_render_distinct_valid_png_images(self):
        for prefix in ("/vendor/icons", "/delivery/icons", "/staff/icons"):
            for suffix, expected_size in (
                ("icon-192.png", 192),
                ("icon-512.png", 512),
                ("icon-maskable-512.png", 512),
                ("apple-touch-icon.png", 180),
            ):
                resp = self.client.get(f"{prefix}/{suffix}")
                self.assertEqual(resp.status_code, 200, f"{prefix}/{suffix}")
                self.assertEqual(resp["Content-Type"], "image/png")
                self.assertIn("noindex", resp.get("X-Robots-Tag", ""))
                with Image.open(io.BytesIO(resp.content)) as img:
                    self.assertEqual(img.size, (expected_size, expected_size))

    def test_customer_pwa_and_storefront_never_expose_private_portals(self):
        cust_manifest = self.client.get("/site.webmanifest")
        self.assertEqual(cust_manifest.status_code, 200)
        mdata = json.loads(cust_manifest.content.decode("utf-8"))
        self.assertEqual(mdata["start_url"], "/")

        home_resp = self.client.get("/", HTTP_HOST="tipsycart.in")
        self.assertEqual(home_resp.status_code, 200)
        html = home_resp.content.decode("utf-8")
        self.assertIn('href="/site.webmanifest"', html)
        self.assertNotIn("/vendor/manifest.webmanifest", html)
        self.assertNotIn("/delivery/manifest.webmanifest", html)
        self.assertNotIn("/staff/picker.webmanifest", html)
        self.assertNotIn("tc-pwa-install-btn", html)
        self.assertNotIn("portal_pwa.js", html)

    def test_unauthenticated_and_wrong_role_cannot_access_or_install_private_portals(self):
        protected = [
            ("/vendor/dashboard/", "/vendor/login/"),
            ("/delivery/dashboard/", "/delivery/login/"),
            ("/staff/packing/", "/staff/login/"),
        ]
        for url, login_prefix in protected:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 302)
            self.assertTrue(resp["Location"].startswith(login_prefix))

        for login_url in ("/vendor/login/", "/delivery/login/", "/staff/login/"):
            login_resp = self.client.get(login_url)
            self.assertEqual(login_resp.status_code, 200)
            html = login_resp.content.decode("utf-8")
            self.assertIn("noindex", html)
            self.assertNotIn('rel="manifest"', html)
            self.assertNotIn("tc-pwa-install-btn", html)
            self.assertNotIn("portal_pwa.js", html)

        # Customer must not receive 200 or PWA prompt on any private portal
        self.client.force_login(self.customer_user)
        self.assertEqual(self.client.get("/vendor/dashboard/").status_code, 403)
        self.assertEqual(self.client.get("/delivery/dashboard/").status_code, 302)
        self.assertEqual(self.client.get("/staff/packing/").status_code, 403)

        # Staff without can_pack_orders must not access /staff/packing/ or install Picker PWA
        staff_client = Client()
        staff_client.force_login(self.catalog_staff_user)
        self.assertEqual(staff_client.get("/staff/packing/").status_code, 403)
        dash_resp = staff_client.get("/staff/dashboard/")
        self.assertEqual(dash_resp.status_code, 200)
        dash_html = dash_resp.content.decode("utf-8")
        self.assertNotIn("/staff/picker.webmanifest", dash_html)
        self.assertNotIn("tc-pwa-install-btn", dash_html)

    def test_authorized_users_receive_own_private_pwa_only(self):
        v_client = Client()
        v_client.force_login(self.vendor_user)
        v_html = v_client.get("/vendor/dashboard/").content.decode("utf-8")
        self.assertIn("/vendor/manifest.webmanifest", v_html)
        self.assertIn('data-scope="/vendor/"', v_html)
        self.assertIn('id="tc-pwa-install-btn"', v_html)
        self.assertNotIn("/delivery/manifest.webmanifest", v_html)
        self.assertNotIn("/staff/picker.webmanifest", v_html)

        d_client = Client()
        d_client.force_login(self.driver_user)
        d_html = d_client.get("/delivery/dashboard/").content.decode("utf-8")
        self.assertIn("/delivery/manifest.webmanifest", d_html)
        self.assertIn('data-scope="/delivery/"', d_html)
        self.assertIn('id="tc-pwa-install-btn"', d_html)
        self.assertNotIn("/vendor/manifest.webmanifest", d_html)
        self.assertNotIn("/staff/picker.webmanifest", d_html)

        # Preserved /driver/dashboard/ alias still works, without registering out-of-scope /delivery/sw.js
        alias_resp = d_client.get("/driver/dashboard/")
        self.assertEqual(alias_resp.status_code, 200)
        self.assertNotIn("/delivery/sw.js", alias_resp.content.decode("utf-8"))

        p_client = Client()
        p_client.force_login(self.picker_user)
        p_html = p_client.get("/staff/packing/").content.decode("utf-8")
        self.assertIn("/staff/picker.webmanifest", p_html)
        self.assertIn('data-scope="/staff/"', p_html)
        self.assertIn('id="tc-pwa-install-btn"', p_html)
        self.assertNotIn("/vendor/manifest.webmanifest", p_html)
        self.assertNotIn("/delivery/manifest.webmanifest", p_html)

    @patch.dict("os.environ", {"RENDER_GIT_COMMIT": "abcdef1234567890"}, clear=False)
    def test_release_commit_updates_manifest_icons_and_sw_cache_version(self):
        manifest_resp = self.client.get("/vendor/manifest.webmanifest")
        manifest_data = json.loads(manifest_resp.content.decode("utf-8"))
        self.assertIn("v=abcdef123456", manifest_data["icons"][0]["src"])

        sw_resp = self.client.get("/vendor/sw.js")
        self.assertIn('CACHE_NAME = "tipsycart-vendor-pwa-vabcdef123456"', sw_resp.content.decode("utf-8"))
