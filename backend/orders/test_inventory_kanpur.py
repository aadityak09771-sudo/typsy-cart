import json
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import close_old_connections
from django.test import Client, TestCase, TransactionTestCase, override_settings

from accounts.models import CustomerAddress
from accounts.serviceability import KANPUR_RESTRICTION_MESSAGE
from orders.models import Cart, CartItem, Order
from products.models import Category, Product

User = get_user_model()


class SmartInventoryAndKanpurDeliveryTests(TestCase):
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
        res_add = self.client.post(
            "/orders/cart/add/",
            data=json.dumps({"product_id": self.prod_0.id, "quantity": 1}),
            content_type="application/json",
        )
        self.assertEqual(res_add.status_code, 400)
        self.assertIn("out of stock", res_add.json()["error"].lower())

        # Direct mobile/API order bypass attempt on stock 0
        from rest_framework.authtoken.models import Token

        token, _ = Token.objects.get_or_create(user=self.user)
        res_direct_0 = self.client.post(
            "/orders/checkout/mobile-order/",
            data=json.dumps({
                "full_name": "Test Buyer",
                "phone": "9876543210",
                "address": "42 Swaroop Nagar",
                "city": "Kanpur",
                "state": "Uttar Pradesh",
                "pincode": "208002",
                "payment_method": "COD",
                "items": [{"product_id": self.prod_0.id, "quantity": 1}],
            }),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Token {token.key}",
        )
        self.assertEqual(res_direct_0.status_code, 400)

        # Insufficient stock order rejected without leaking exact stock number
        res_insuff = self.client.post(
            "/orders/checkout/mobile-order/",
            data=json.dumps({
                "full_name": "Test Buyer",
                "phone": "9876543210",
                "address": "42 Swaroop Nagar",
                "city": "Kanpur",
                "state": "Uttar Pradesh",
                "pincode": "208002",
                "payment_method": "COD",
                "items": [{"product_id": self.prod_1.id, "quantity": 5}],
            }),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Token {token.key}",
        )
        self.assertEqual(res_insuff.status_code, 400)
        self.assertNotIn("Only 1", res_insuff.json()["error"])

    @override_settings(
        APPROVED_KANPUR_PINCODES=("208001", "208002"),
        KANPUR_DELIVERY_RESTRICTION_ACTIVE=True,
    )
    def test_kanpur_only_location_and_checkout_restriction(self):
        # 1. Approved Kanpur PIN -> Eligible
        ok_loc = self.client.post(
            "/api/location/select/",
            data=json.dumps({"city": "Kanpur", "pincode": "208001"}),
            content_type="application/json",
        )
        self.assertEqual(ok_loc.status_code, 200)
        self.assertTrue(ok_loc.json()["serviceable"])

        # Returning visitor sees saved session location
        home_html = self.client.get("/", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        self.assertIn("Kanpur 208001", home_html)

        # 2. Non-approved PIN even with Kanpur GPS coordinates -> Blocked
        bad_loc = self.client.post(
            "/api/location/select/",
            data=json.dumps({
                "city": "Delhi",
                "pincode": "110001",
                "latitude": "26.4499",
                "longitude": "80.3319",
            }),
            content_type="application/json",
        )
        self.assertEqual(bad_loc.status_code, 400)
        self.assertFalse(bad_loc.json()["serviceable"])
        self.assertEqual(bad_loc.json()["error"], KANPUR_RESTRICTION_MESSAGE)

        # 3. Saved address outside Kanpur -> Blocked
        bad_addr = self.client.post(
            "/api/customer/addresses/",
            data=json.dumps({
                "full_name": "Outside Buyer",
                "phone": "9876543210",
                "address_line": "MG Road",
                "city": "Lucknow",
                "state": "Uttar Pradesh",
                "pincode": "226001",
            }),
            content_type="application/json",
        )
        self.assertEqual(bad_addr.status_code, 400)
        self.assertEqual(bad_addr.json()["error"], KANPUR_RESTRICTION_MESSAGE)

        # 4. Direct checkout & guest checkout API cannot bypass PIN restriction
        cart = Cart.objects.create(user=self.user)
        CartItem.objects.create(cart=cart, product=self.prod_10, quantity=1)
        bad_checkout = self.client.post(
            "/orders/checkout/place-order/",
            data=json.dumps({
                "full_name": "Outside Buyer",
                "phone": "9876543210",
                "address": "101 Connaught Place",
                "city": "New Delhi",
                "state": "Delhi",
                "pincode": "110001",
                "payment_method": "COD",
            }),
            content_type="application/json",
        )
        self.assertEqual(bad_checkout.status_code, 400)
        self.assertEqual(bad_checkout.json()["error"], KANPUR_RESTRICTION_MESSAGE)
        self.prod_10.refresh_from_db()
        self.assertEqual(self.prod_10.stock, 10)

        bad_guest = self.client.post(
            "/orders/checkout/guest-order/",
            data=json.dumps({
                "full_name": "Guest Buyer",
                "phone": "9876543210",
                "address": "101 Connaught Place",
                "city": "New Delhi",
                "state": "Delhi",
                "pincode": "110001",
                "payment_method": "COD",
                "items": [{"product_id": self.prod_10.id, "quantity": 1}],
            }),
            content_type="application/json",
        )
        self.assertEqual(bad_guest.status_code, 400)
        self.assertEqual(bad_guest.json()["error"], KANPUR_RESTRICTION_MESSAGE)

        # 5. Approved Kanpur checkout succeeds and deducts stock
        ok_checkout = self.client.post(
            "/orders/checkout/place-order/",
            data=json.dumps({
                "full_name": "Kanpur Buyer",
                "phone": "9876543210",
                "address": "42 Swaroop Nagar",
                "city": "Kanpur",
                "state": "Uttar Pradesh",
                "pincode": "208002",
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
        APPROVED_KANPUR_PINCODES=("208001",),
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
                    "address": "10 Civil Lines",
                    "city": "Kanpur",
                    "state": "Uttar Pradesh",
                    "pincode": "208001",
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

        # Follow-up order on depleted stock must cleanly return 400
        follow_up = Client().post(
            "/orders/checkout/mobile-order/",
            data=json.dumps({
                "full_name": self.user2.username,
                "phone": "9876543210",
                "address": "10 Civil Lines",
                "city": "Kanpur",
                "state": "Uttar Pradesh",
                "pincode": "208001",
                "payment_method": "COD",
                "items": [{"product_id": self.product.id, "quantity": 1}],
            }),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Token {t2.key}",
        )
        self.assertEqual(follow_up.status_code, 400)
