import json
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import close_old_connections
from django.test import Client, TestCase, TransactionTestCase, override_settings

from accounts.serviceability import (
    KANPUR_RESTRICTION_MESSAGE,
    MISSING_COORDINATES_MESSAGE,
    validate_delivery_coordinates,
)
from orders.models import Cart, CartItem, Order
from products.models import Category, Product

User = get_user_model()

STORE_LAT = "26.483057"
STORE_LNG = "80.288212"


class SmartInventoryAndKanpurGeofencingTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="kanpur_buyer",
            email="buyer@tipsycart.in",
            password="StrongPassword123!",
        )
        self.category, _ = Category.objects.get_or_create(
            slug="groceries",
            defaults={
                "name": "Groceries",
                "is_active": True,
                "approval_status": "approved",
            },
        )
        self.prod_10 = Product.objects.create(
            name="Kanpur Wheat Flour",
            category="Groceries",
            price=Decimal("120.00"),
            stock=10,
            is_active=True,
            is_available=True,
            approval_status="approved",
        )
        self.prod_1 = Product.objects.create(
            name="Kanpur Mustard Oil",
            category="Groceries",
            price=Decimal("180.00"),
            stock=1,
            is_active=True,
            is_available=True,
            approval_status="approved",
        )
        self.prod_0 = Product.objects.create(
            name="Out Of Stock Sugar",
            category="Groceries",
            price=Decimal("50.00"),
            stock=0,
            is_active=True,
            is_available=False,
            approval_status="approved",
        )
        self.client.force_login(self.user)

    def test_stock_badges_and_no_exact_quantity_exposed(self):
        for prod in (self.prod_10, self.prod_1):
            res = self.client.get(f"/product/{prod.id}/", HTTP_HOST="tipsycart.in")
            html = res.content.decode("utf-8")
            self.assertEqual(res.status_code, 200)
            self.assertIn("IN STOCK", html)
            self.assertNotIn("units available", html)

        res0 = self.client.get(f"/product/{self.prod_0.id}/", HTTP_HOST="tipsycart.in")
        html0 = res0.content.decode("utf-8")
        self.assertEqual(res0.status_code, 200)
        self.assertIn("OUT OF STOCK", html0)
        self.assertIn("disabled", html0)

        shop_html = self.client.get("/shop/", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        self.assertIn("IN STOCK", shop_html)
        self.assertIn("OUT OF STOCK", shop_html)

        search_html = self.client.get("/search/?q=Kanpur", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        self.assertIn("IN STOCK", search_html)

    def test_add_to_cart_and_direct_order_blocked_for_zero_or_insufficient_stock(self):
        from rest_framework.authtoken.models import Token

        res_add = self.client.post(
            "/orders/cart/add/",
            data=json.dumps({"product_id": self.prod_0.id, "quantity": 1}),
            content_type="application/json",
        )
        self.assertEqual(res_add.status_code, 400)
        self.assertIn("out of stock", res_add.json()["error"].lower())

        token, _ = Token.objects.get_or_create(user=self.user)
        res_direct_0 = self.client.post(
            "/orders/checkout/mobile-order/",
            data=json.dumps({
                "full_name": "Test Buyer",
                "phone": "9876543210",
                "address": "Geeta Nagar",
                "city": "Kanpur",
                "state": "Uttar Pradesh",
                "pincode": "208025",
                "delivery_latitude": STORE_LAT,
                "delivery_longitude": STORE_LNG,
                "payment_method": "COD",
                "items": [{"product_id": self.prod_0.id, "quantity": 1}],
            }),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Token {token.key}",
        )
        self.assertEqual(res_direct_0.status_code, 400)

        res_insuff = self.client.post(
            "/orders/checkout/mobile-order/",
            data=json.dumps({
                "full_name": "Test Buyer",
                "phone": "9876543210",
                "address": "Geeta Nagar",
                "city": "Kanpur",
                "state": "Uttar Pradesh",
                "pincode": "208025",
                "delivery_latitude": STORE_LAT,
                "delivery_longitude": STORE_LNG,
                "payment_method": "COD",
                "items": [{"product_id": self.prod_1.id, "quantity": 5}],
            }),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Token {token.key}",
        )
        self.assertEqual(res_insuff.status_code, 400)
        self.assertNotIn("Only 1", res_insuff.json()["error"])

    @override_settings(
        STORE_LATITUDE=STORE_LAT,
        STORE_LONGITUDE=STORE_LNG,
        DELIVERY_RADIUS_KM=10.0,
        KANPUR_DELIVERY_RESTRICTION_ACTIVE=True,
    )
    def test_haversine_10km_boundaries(self):
        # 0 KM (store coordinates) -> allowed
        ok0, err0, dist0 = validate_delivery_coordinates(26.483057, 80.288212)
        self.assertTrue(ok0, err0)
        self.assertEqual(dist0, 0.0)

        # ~5 KM -> allowed
        ok5, err5, dist5 = validate_delivery_coordinates(26.528023, 80.288212)
        self.assertTrue(ok5, err5)
        self.assertLessEqual(dist5, 10.0)

        # ~9.99 KM -> allowed
        ok999, err999, dist999 = validate_delivery_coordinates(26.572899, 80.288212)
        self.assertTrue(ok999, err999)
        self.assertAlmostEqual(dist999, 9.99, delta=0.02)

        # 10.00 KM (exact boundary) -> allowed
        ok10, err10, dist10 = validate_delivery_coordinates(26.572989, 80.288212)
        self.assertTrue(ok10, err10)
        self.assertLessEqual(dist10, 10.0)

        # 10.01+ KM -> blocked
        ok_over, err_over, dist_over = validate_delivery_coordinates(26.573150, 80.288212)
        self.assertFalse(ok_over)
        self.assertEqual(err_over, KANPUR_RESTRICTION_MESSAGE)
        self.assertGreater(dist_over, 10.0)

        # Missing or invalid coordinates -> blocked
        ok_missing, err_missing, _ = validate_delivery_coordinates(None, None)
        self.assertFalse(ok_missing)
        self.assertEqual(err_missing, MISSING_COORDINATES_MESSAGE)

        ok_invalid, _, _ = validate_delivery_coordinates("999", "80.28")
        self.assertFalse(ok_invalid)

    @override_settings(
        STORE_LATITUDE=STORE_LAT,
        STORE_LONGITUDE=STORE_LNG,
        DELIVERY_RADIUS_KM=10.0,
        KANPUR_DELIVERY_RESTRICTION_ACTIVE=True,
    )
    def test_geofencing_across_location_address_and_all_checkout_apis(self):
        # 1. Valid coordinates within 10 KM -> eligible
        ok_loc = self.client.post(
            "/api/location/select/",
            data=json.dumps({
                "city": "Kanpur",
                "pincode": "208025",
                "latitude": "26.528023",
                "longitude": "80.288212",
            }),
            content_type="application/json",
        )
        self.assertEqual(ok_loc.status_code, 200)
        self.assertTrue(ok_loc.json()["serviceable"])

        # 2. Outside 10 KM GPS (Lucknow) -> blocked
        bad_loc = self.client.post(
            "/api/location/select/",
            data=json.dumps({
                "city": "Lucknow",
                "pincode": "226001",
                "latitude": "26.846700",
                "longitude": "80.946200",
            }),
            content_type="application/json",
        )
        self.assertEqual(bad_loc.status_code, 400)
        self.assertFalse(bad_loc.json()["serviceable"])
        self.assertEqual(bad_loc.json()["error"], KANPUR_RESTRICTION_MESSAGE)

        # 3. Missing coordinates on location or address save -> blocked
        missing_loc = self.client.post(
            "/api/location/select/",
            data=json.dumps({"city": "Kanpur", "pincode": "208001"}),
            content_type="application/json",
        )
        self.assertEqual(missing_loc.status_code, 400)

        bad_addr = self.client.post(
            "/api/customer/addresses/",
            data=json.dumps({
                "full_name": "Outside Buyer",
                "phone": "9876543210",
                "address_line": "Gomti Nagar",
                "city": "Lucknow",
                "state": "Uttar Pradesh",
                "pincode": "226010",
                "latitude": "26.846700",
                "longitude": "80.946200",
            }),
            content_type="application/json",
        )
        self.assertEqual(bad_addr.status_code, 400)
        self.assertEqual(bad_addr.json()["error"], KANPUR_RESTRICTION_MESSAGE)

        # 4. Direct checkout & guest checkout APIs blocked outside 10 KM or missing coords
        cart = Cart.objects.create(user=self.user)
        CartItem.objects.create(cart=cart, product=self.prod_10, quantity=1)
        bad_checkout = self.client.post(
            "/orders/checkout/place-order/",
            data=json.dumps({
                "full_name": "Outside Buyer",
                "phone": "9876543210",
                "address": "Highway Outside 10km",
                "city": "Kanpur",
                "state": "Uttar Pradesh",
                "pincode": "208001",
                "delivery_latitude": "26.580000",
                "delivery_longitude": "80.288212",
                "payment_method": "COD",
            }),
            content_type="application/json",
        )
        self.assertEqual(bad_checkout.status_code, 400)
        self.assertEqual(bad_checkout.json()["error"], KANPUR_RESTRICTION_MESSAGE)

        missing_coords_checkout = self.client.post(
            "/orders/checkout/place-order/",
            data=json.dumps({
                "full_name": "No Coords Buyer",
                "phone": "9876543210",
                "address": "42 Swaroop Nagar",
                "city": "Kanpur",
                "state": "Uttar Pradesh",
                "pincode": "208002",
                "payment_method": "COD",
            }),
            content_type="application/json",
        )
        self.assertEqual(missing_coords_checkout.status_code, 400)

        bad_guest = self.client.post(
            "/orders/checkout/guest-order/",
            data=json.dumps({
                "full_name": "Guest Outside",
                "phone": "9876543210",
                "address": "Gomti Nagar",
                "city": "Lucknow",
                "state": "Uttar Pradesh",
                "pincode": "226010",
                "delivery_latitude": "26.846700",
                "delivery_longitude": "80.946200",
                "payment_method": "COD",
                "items": [{"product_id": self.prod_10.id, "quantity": 1}],
            }),
            content_type="application/json",
        )
        self.assertEqual(bad_guest.status_code, 400)
        self.assertEqual(bad_guest.json()["error"], KANPUR_RESTRICTION_MESSAGE)

        # Razorpay / non-COD payment blocked as well
        non_cod = self.client.post(
            "/orders/checkout/place-order/",
            data=json.dumps({
                "full_name": "Kanpur Buyer",
                "phone": "9876543210",
                "address": "Geeta Nagar",
                "city": "Kanpur",
                "state": "Uttar Pradesh",
                "pincode": "208025",
                "delivery_latitude": STORE_LAT,
                "delivery_longitude": STORE_LNG,
                "payment_method": "RAZORPAY",
            }),
            content_type="application/json",
        )
        self.assertEqual(non_cod.status_code, 400)

        # 5. Approved within-10km COD checkout succeeds and deducts stock
        ok_checkout = self.client.post(
            "/orders/checkout/place-order/",
            data=json.dumps({
                "full_name": "Kanpur Buyer",
                "phone": "9876543210",
                "address": "Geeta Nagar",
                "city": "Kanpur",
                "state": "Uttar Pradesh",
                "pincode": "208025",
                "delivery_latitude": STORE_LAT,
                "delivery_longitude": STORE_LNG,
                "payment_method": "COD",
            }),
            content_type="application/json",
        )
        self.assertEqual(ok_checkout.status_code, 201)
        self.assertTrue(ok_checkout.json()["success"])
        self.prod_10.refresh_from_db()
        self.assertEqual(self.prod_10.stock, 9)

        # 6. Cancellation restores stock cleanly once
        order_id = ok_checkout.json()["order_id"]
        cancel_res = self.client.post(f"/orders/cancel/{order_id}/")
        self.assertEqual(cancel_res.status_code, 302)
        self.prod_10.refresh_from_db()
        self.assertEqual(self.prod_10.stock, 10)


class ConcurrentStockOversellTests(TransactionTestCase):
    def setUp(self):
        self.user1 = User.objects.create_user(username="race1", email="race1@tipsycart.in", password="Password123!")
        self.user2 = User.objects.create_user(username="race2", email="race2@tipsycart.in", password="Password123!")
        self.category, _ = Category.objects.get_or_create(
            slug="daily-essentials",
            defaults={
                "name": "Daily Essentials",
                "is_active": True,
                "approval_status": "approved",
            },
        )
        self.product = Product.objects.create(
            name="Last Unit Milk",
            category="Daily Essentials",
            price=Decimal("60.00"),
            stock=1,
            is_active=True,
            is_available=True,
            approval_status="approved",
        )

    @override_settings(
        STORE_LATITUDE=STORE_LAT,
        STORE_LONGITUDE=STORE_LNG,
        DELIVERY_RADIUS_KM=10.0,
        KANPUR_DELIVERY_RESTRICTION_ACTIVE=True,
    )
    def test_simultaneous_orders_cannot_oversell(self):
        from rest_framework.authtoken.models import Token

        t1, _ = Token.objects.get_or_create(user=self.user1)
        t2, _ = Token.objects.get_or_create(user=self.user2)

        def place_order(pair):
            user_obj, tok = pair
            close_old_connections()
            c = Client()
            res = c.post(
                "/orders/checkout/mobile-order/",
                data=json.dumps({
                    "full_name": user_obj.username,
                    "phone": "9876543210",
                    "address": "Geeta Nagar",
                    "city": "Kanpur",
                    "state": "Uttar Pradesh",
                    "pincode": "208025",
                    "delivery_latitude": STORE_LAT,
                    "delivery_longitude": STORE_LNG,
                    "payment_method": "COD",
                    "items": [{"product_id": self.product.id, "quantity": 1}],
                }),
                content_type="application/json",
                HTTP_AUTHORIZATION=f"Token {tok.key}",
            )
            close_old_connections()
            return res.status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(place_order, [(self.user1, t1), (self.user2, t2)]))

        self.assertEqual(results.count(201), 1)
        self.assertTrue(all(code in (201, 400, 500) for code in results))
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 0)
        self.assertEqual(Order.objects.count(), 1)

        follow_up = Client().post(
            "/orders/checkout/mobile-order/",
            data=json.dumps({
                "full_name": self.user2.username,
                "phone": "9876543210",
                "address": "Geeta Nagar",
                "city": "Kanpur",
                "state": "Uttar Pradesh",
                "pincode": "208025",
                "delivery_latitude": STORE_LAT,
                "delivery_longitude": STORE_LNG,
                "payment_method": "COD",
                "items": [{"product_id": self.product.id, "quantity": 1}],
            }),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Token {t2.key}",
        )
        self.assertEqual(follow_up.status_code, 400)
