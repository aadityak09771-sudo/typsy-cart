from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from Homepage.models import StoreSetting
from Homepage.seo_utils import build_global_schema
from accounts.models import CustomerAddress
from accounts.serviceability import (
    KANPUR_RESTRICTION_MESSAGE,
    VERIFIED_KANPUR_LOCALITIES,
    calculate_distance_and_serviceability,
    get_store_metadata,
)
from delivery.dispatch_service import get_store_pickup_context
from delivery.models import DeliveryAssignment, DeliveryPartner
from delivery.tracking_service import get_store_summary
from orders.models import Order, OrderItem
from products.models import Category, Product
from staff_portal.models import StaffProfile
from vendors.models import Shop, VendorProfile

User = get_user_model()


class LocationConfigAndServiceabilityTests(TestCase):
    def setUp(self):
        self.client = Client(SERVER_NAME="127.0.0.1")

    def test_store_metadata_overrides_legacy_placeholder_with_208025(self):
        StoreSetting.objects.all().delete()
        StoreSetting.objects.create(
            store_name="TipsyCart Store",
            store_address="Kanpur, Uttar Pradesh, India - 208001",
            contact_email="support@tipsycart.in",
        )

        meta = get_store_metadata()
        self.assertEqual(meta["pincode"], "208025")
        self.assertIn("Geeta Nagar", meta["address"])
        self.assertIn("Chhapeda Pulia", meta["address"])
        self.assertAlmostEqual(meta["latitude"], 26.483057, places=5)
        self.assertAlmostEqual(meta["longitude"], 80.288212, places=5)

        summary = get_store_summary()
        self.assertEqual(summary["pincode"], "208025")
        self.assertIn("Geeta Nagar", summary["address"])

        pickup = get_store_pickup_context()
        self.assertEqual(pickup["store_pincode"], "208025")
        self.assertIn("208025", pickup["store_address"])

        schema = build_global_schema("https://tipsycart.in")
        org = schema["@graph"][0]
        self.assertEqual(org["address"]["postalCode"], "208025")
        self.assertIn("Geeta Nagar", org["address"]["streetAddress"])

    def test_location_config_api_canonical_kanpur_localities_and_radius(self):
        res = self.client.get("/api/location/config/")
        self.assertEqual(res.status_code, 200)
        payload = res.json()
        self.assertTrue(payload["success"])
        self.assertEqual(payload["store"]["pincode"], "208025")
        self.assertEqual(payload["delivery_radius_km"], 10.0)

        by_id = {item["id"]: item for item in payload["localities"]}
        expected_pins = {
            "geeta-nagar": "208025",
            "swaroop-nagar": "208002",
            "arya-nagar": "208002",
            "civil-lines": "208001",
            "kalyanpur": "208017",
            "govind-nagar": "208006",
            "kidwai-nagar": "208011",
        }
        for loc_id, expected_pin in expected_pins.items():
            self.assertIn(loc_id, by_id)
            self.assertEqual(by_id[loc_id]["pincode"], expected_pin)
            check = calculate_distance_and_serviceability(
                by_id[loc_id]["latitude"],
                by_id[loc_id]["longitude"],
            )
            self.assertTrue(check["serviceable"], f"{loc_id} should be inside 10 km")
            self.assertLessEqual(check["straight_line_distance_km"], 10.0)

        # Verify distinct localities do not share an erroneous uniform 208012 fallback
        distinct_pins = {item["pincode"] for item in VERIFIED_KANPUR_LOCALITIES}
        self.assertGreaterEqual(len(distinct_pins), 8)

    def test_distance_check_distinguishes_straight_line_vs_road_estimate_and_boundaries(self):
        res_ok = self.client.post(
            "/api/location/check/",
            {"latitude": "26.469900", "longitude": "80.349000"},
            content_type="application/json",
        )
        self.assertEqual(res_ok.status_code, 200)
        ok_data = res_ok.json()
        self.assertTrue(ok_data["serviceable"])
        self.assertEqual(ok_data["distance_type"], "straight_line_haversine")
        self.assertTrue(ok_data["road_distance_is_estimate"])
        self.assertIsNotNone(ok_data["straight_line_distance_km"])
        self.assertGreater(ok_data["estimated_road_distance_km"], ok_data["straight_line_distance_km"])

        # Outside 10 km (~13 km north)
        res_far = self.client.post(
            "/api/location/check/",
            {"latitude": "26.600000", "longitude": "80.288212"},
            content_type="application/json",
        )
        self.assertEqual(res_far.status_code, 400)
        far_data = res_far.json()
        self.assertFalse(far_data["serviceable"])
        self.assertEqual(far_data["error"], KANPUR_RESTRICTION_MESSAGE)
        self.assertGreater(far_data["straight_line_distance_km"], 10.0)

        # Invalid GPS must fail without fabricating coordinates
        res_bad = self.client.post(
            "/api/location/check/",
            {"latitude": "not-a-coord", "longitude": "80.288212"},
            content_type="application/json",
        )
        self.assertEqual(res_bad.status_code, 400)
        self.assertFalse(res_bad.json()["serviceable"])

    @patch("requests.get")
    def test_reverse_geocode_does_not_fabricate_pin_when_missing(self, mock_get):
        class FakeResp:
            ok = True

            def json(self):
                return {
                    "display_name": "Geeta Nagar, Kanpur, Uttar Pradesh, India",
                    "address": {
                        "neighbourhood": "Geeta Nagar",
                        "city": "Kanpur",
                        "state": "Uttar Pradesh",
                    },
                }

        mock_get.return_value = FakeResp()
        res = self.client.get("/api/location/reverse-geocode/?lat=26.483057&lng=80.288212&fresh=1")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertTrue(data["available"])
        self.assertEqual(data["address"]["locality"], "Geeta Nagar")
        self.assertEqual(data["address"]["pincode"], "")
        self.assertIn("store_distance", data)
        self.assertTrue(data["store_distance"]["serviceable"])


class UnifiedLocationOrderAndPortalsTests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            username="unified_cust",
            email="unified_cust@tipsycart.in",
            password="StrongPass!123",
        )
        self.shop = Shop.objects.create(
            name="Geeta Fresh Mart",
            city="Kanpur",
            pincode="208025",
        )
        self.vendor_user = User.objects.create_user(
            username="unified_vendor",
            email="unified_vendor@tipsycart.in",
            password="StrongPass!123",
        )
        self.vendor = VendorProfile.objects.create(
            user=self.vendor_user,
            shop=self.shop,
            full_name="Ramesh Vendor",
            phone="9876500001",
            email="unified_vendor@tipsycart.in",
            status="active",
        )
        self.picker_user = User.objects.create_user(
            username="unified_picker",
            email="unified_picker@tipsycart.in",
            password="StrongPass!123",
        )
        self.picker = StaffProfile.objects.create(
            user=self.picker_user,
            full_name="Suresh Picker",
            email="unified_picker@tipsycart.in",
            role="inventory_manager",
            can_pack_orders=True,
            is_active=True,
        )
        self.driver_user = User.objects.create_user(
            username="unified_driver",
            email="unified_driver@tipsycart.in",
            password="StrongPass!123",
        )
        self.driver = DeliveryPartner.objects.create(
            user=self.driver_user,
            full_name="Vikram Rider",
            phone="9876500002",
            email="unified_driver@tipsycart.in",
            availability_status="available",
            is_active=True,
        )
        self.other_driver_user = User.objects.create_user(
            username="other_driver",
            email="other_driver@tipsycart.in",
            password="StrongPass!123",
        )
        self.other_driver = DeliveryPartner.objects.create(
            user=self.other_driver_user,
            full_name="Other Rider",
            phone="9876500003",
            email="other_driver@tipsycart.in",
            availability_status="available",
            is_active=True,
        )

        self.category = Category.objects.create(
            name="Unified Groceries",
            slug="unified-groceries-test",
            is_active=True,
            approval_status="approved",
        )
        self.product = Product.objects.create(
            name="Assorted Snacks Pack",
            category=self.category.name,
            category_ref=self.category,
            vendor=self.vendor,
            price=Decimal("120.00"),
            stock=10,
            is_active=True,
            is_available=True,
            approval_status="approved",
        )

    def test_saved_address_sync_order_snapshot_immutability_and_portal_visibility(self):
        # 1. Website creates saved address; Mobile Token API sees the exact same record
        web_cust = Client(SERVER_NAME="127.0.0.1")
        web_cust.force_login(self.customer)
        create_res = web_cust.post(
            "/api/customer/addresses/",
            {
                "label": "House",
                "full_name": "Ananya Gupta",
                "phone": "9988776655",
                "house_flat_number": "117/426/14",
                "floor_number": "2nd Floor",
                "building_street": "O Block, Geeta Nagar",
                "area_locality": "Near Chhapeda Pulia",
                "landmark": "Near J K Temple Gate",
                "delivery_instructions": "Ring doorbell once",
                "address_line": "117/426/14, Floor 2nd Floor, O Block, Geeta Nagar, Near Chhapeda Pulia",
                "city": "Kanpur",
                "state": "Uttar Pradesh",
                "pincode": "208025",
                "latitude": "26.483057",
                "longitude": "80.288212",
                "is_default": True,
            },
            content_type="application/json",
        )
        self.assertEqual(create_res.status_code, 201)
        addr_id = create_res.json()["address"]["id"]

        token = Token.objects.create(user=self.customer)
        app_api = APIClient()
        app_api.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        app_list = app_api.get("/api/customer/addresses/")
        self.assertEqual(app_list.status_code, 200)
        self.assertEqual(app_list.json()["addresses"][0]["id"], addr_id)
        self.assertEqual(app_list.json()["addresses"][0]["pincode"], "208025")

        # 2. Mobile API places order using the synced address + landmark + coordinates
        order_res = app_api.post(
            reverse("orders:mobile_place_order"),
            {
                "items": [{"product_id": self.product.id, "quantity": 1}],
                "full_name": "Ananya Gupta",
                "phone": "9988776655",
                "address_label": "House",
                "house_flat_number": "117/426/14",
                "floor_number": "2nd Floor",
                "building_street": "O Block, Geeta Nagar",
                "area_locality": "Near Chhapeda Pulia",
                "landmark": "Near J K Temple Gate",
                "delivery_instructions": "Ring doorbell once",
                "city": "Kanpur",
                "state": "Uttar Pradesh",
                "pincode": "208025",
                "delivery_latitude": "26.483057",
                "delivery_longitude": "80.288212",
                "delivery_address_id": addr_id,
                "payment_method": "COD",
            },
            format="json",
        )
        self.assertEqual(order_res.status_code, 201)
        order_id = order_res.json()["order_id"]

        # 3. Customer mutates/deletes saved address & changes session location afterwards
        CustomerAddress.objects.filter(pk=addr_id).update(
            pincode="208001",
            address_line="Totally Changed Street",
            latitude=Decimal("26.469900"),
        )
        CustomerAddress.objects.filter(pk=addr_id).delete()
        web_cust.post(
            "/api/location/select/",
            {
                "address_line": "Civil Lines",
                "city": "Kanpur",
                "state": "Uttar Pradesh",
                "pincode": "208001",
                "latitude": "26.469900",
                "longitude": "80.349000",
            },
            content_type="application/json",
        )

        # Verify historical Order snapshot stayed 100% immutable
        order = Order.objects.get(pk=order_id)
        self.assertEqual(order.pincode, "208025")
        self.assertIn("Near J K Temple Gate", order.address)
        self.assertEqual(str(order.delivery_latitude), "26.483057")
        self.assertEqual(str(order.delivery_longitude), "80.288212")
        self.assertEqual(order.delivery_instructions, "Ring doorbell once")

        # 4. Vendor portal sees only city/PIN + shop items, NEVER street address/phone/coords
        web_vendor = Client(SERVER_NAME="127.0.0.1")
        web_vendor.force_login(self.vendor_user)
        v_res = web_vendor.get(reverse("vendors:orders"))
        self.assertEqual(v_res.status_code, 200)
        self.assertContains(v_res, f"#{order.id}")
        self.assertContains(v_res, "208025")
        self.assertContains(v_res, "Ananya")
        self.assertNotContains(v_res, "9988776655")
        self.assertNotContains(v_res, "117/426/14")
        self.assertNotContains(v_res, "26.483057")

        # 5. Picker portal works for authorized picker and blocks customers
        web_picker = Client(SERVER_NAME="127.0.0.1")
        web_picker.force_login(self.picker_user)
        p_res = web_picker.get(reverse("staff_portal:packing_queue"))
        self.assertEqual(p_res.status_code, 200)
        self.assertContains(p_res, f"#{order.id}")
        self.assertContains(p_res, "Assorted Snacks Pack")

        cust_deny = web_cust.get(reverse("staff_portal:packing_queue"))
        self.assertNotEqual(cust_deny.status_code, 200)

        # 6. Driver portal: pre-pickup locks customer PII; post-pickup reveals full address, landmark, coords & Maps links
        assignment = DeliveryAssignment.objects.create(
            order=order,
            partner=self.driver,
            status="Assigned",
        )
        web_driver = Client(SERVER_NAME="127.0.0.1")
        web_driver.force_login(self.driver_user)
        pre_res = web_driver.get(reverse("delivery:order_detail", args=[order.id]))
        self.assertEqual(pre_res.status_code, 200)
        self.assertNotContains(pre_res, "117/426/14")
        self.assertNotContains(pre_res, "9988776655")

        assignment.status = "Picked Up"
        assignment.save(update_fields=["status"])
        post_res = web_driver.get(reverse("delivery:order_detail", args=[order.id]))
        self.assertEqual(post_res.status_code, 200)
        self.assertContains(post_res, "117/426/14")
        self.assertContains(post_res, "O Block, Geeta Nagar")
        self.assertContains(post_res, "Near J K Temple Gate")
        self.assertContains(post_res, "208025")
        self.assertContains(post_res, "26.483057")
        self.assertContains(post_res, "80.288212")
        self.assertContains(post_res, "Ring doorbell once")
        self.assertIn("26.483057,80.288212", order.get_google_maps_search_url())
        self.assertIn("26.483057,80.288212", order.get_google_maps_directions_url())

        # Unassigned driver isolation preserved
        web_other_driver = Client(SERVER_NAME="127.0.0.1")
        web_other_driver.force_login(self.other_driver_user)
        iso_res = web_other_driver.get(reverse("delivery:order_detail", args=[order.id]))
        self.assertNotEqual(iso_res.status_code, 200)

    def test_add_to_cart_toast_non_blocking_markup_and_js(self):
        c = Client(SERVER_NAME="127.0.0.1")
        home_res = c.get("/")
        self.assertEqual(home_res.status_code, 200)
        self.assertContains(home_res, 'id="cart-floating-toast"')
        self.assertContains(home_res, 'id="cart-toast-view-btn"')

        common_js = Path(settings.BASE_DIR, "Homepage", "static", "home", "js", "common.js").read_text(
            encoding="utf-8"
        )
        add_fn_block = common_js.split("window.addToCartGlobal =", 1)[1].split("window.updateGlobalCart =", 1)[0]
        self.assertIn("showCartToast", add_fn_block)
        self.assertNotIn("openCartDrawer()", add_fn_block)
