import json
import threading
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import IntegrityError, close_old_connections
from django.test import Client, TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.authtoken.models import Token

from delivery.models import DeliveryAssignment, DeliveryPartner
from orders.models import Cart, CartItem, Coupon, CouponRedemption, Order
from products.models import Category, Product

User = get_user_model()


class FirstOrderCouponSecurityTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username="newbuyer",
            email="newbuyer@tipsycart.in",
            password="StrongPass!123",
        )
        self.other_user = User.objects.create_user(
            username="secondbuyer",
            email="secondbuyer@tipsycart.in",
            password="StrongPass!123",
        )
        self.partner_user = User.objects.create_user(
            username="driver_coupon_test",
            email="driver_coupon@tipsycart.in",
            password="StrongPass!123",
        )
        self.partner = DeliveryPartner.objects.create(
            user=self.partner_user,
            full_name="Driver Test",
            phone="9999988888",
            vehicle_type="bike",
            is_active=True,
        )

        self.cat, _ = Category.objects.get_or_create(
            slug="groceries-coupon-test",
            defaults={"name": "Groceries Coupon Test", "is_active": True},
        )
        self.regular_100 = Product.objects.create(
            name="Regular Atta 2kg",
            category=self.cat.name,
            category_ref=self.cat,
            price=Decimal("100.00"),
            original_price=Decimal("100.00"),
            discount_enabled=False,
            stock=50,
            is_active=True,
            is_available=True,
        )
        self.regular_298_99 = Product.objects.create(
            name="Regular Basket Pack",
            category=self.cat.name,
            category_ref=self.cat,
            price=Decimal("298.99"),
            original_price=Decimal("298.99"),
            discount_enabled=False,
            stock=50,
            is_active=True,
            is_available=True,
        )
        self.regular_299 = Product.objects.create(
            name="Regular Grocery Box",
            category=self.cat.name,
            category_ref=self.cat,
            price=Decimal("299.00"),
            original_price=Decimal("299.00"),
            discount_enabled=False,
            stock=50,
            is_active=True,
            is_available=True,
        )
        self.regular_399 = Product.objects.create(
            name="Family Grocery Box",
            category=self.cat.name,
            category_ref=self.cat,
            price=Decimal("399.00"),
            original_price=Decimal("399.00"),
            discount_enabled=False,
            stock=50,
            is_active=True,
            is_available=True,
        )
        self.regular_500 = Product.objects.create(
            name="Mega Grocery Box",
            category=self.cat.name,
            category_ref=self.cat,
            price=Decimal("500.00"),
            original_price=Decimal("500.00"),
            discount_enabled=False,
            stock=50,
            is_active=True,
            is_available=True,
        )
        self.deal_item = Product.objects.create(
            name="Today Deal Oil 1L",
            category=self.cat.name,
            category_ref=self.cat,
            price=Decimal("150.00"),
            original_price=Decimal("200.00"),
            discount_enabled=True,
            is_deal_of_the_day=True,
            stock=50,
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
        self.save10 = Coupon.objects.create(
            code="SAVE10",
            discount_type="percentage",
            discount_value=Decimal("10.00"),
            min_order_amount=Decimal("100.00"),
            max_discount_amount=Decimal("50.00"),
            is_active=True,
        )

        self.delivery_payload = {
            "full_name": "Ananya Verma",
            "phone": "9876543210",
            "address": "123 Mall Road, Swaroop Nagar",
            "city": "Kanpur",
            "state": "Uttar Pradesh",
            "pincode": "208001",
            "payment_method": "COD",
        }

    def _set_cart(self, user, items):
        cart, _ = Cart.objects.get_or_create(user=user)
        cart.items.all().delete()
        for prod, qty in items:
            CartItem.objects.create(cart=cart, product=prod, quantity=qty)
        return cart

    def _post_json(self, client, url, payload):
        return client.post(url, data=json.dumps(payload), content_type="application/json")

    def test_first50_below_minimum_298_99_rejected_without_redeeming(self):
        self.client.force_login(self.user)
        self._set_cart(self.user, [(self.regular_298_99, 1)])

        apply_res = self._post_json(self.client, "/orders/api/apply-coupon/", {"code": "FIRST50"})
        self.assertEqual(apply_res.status_code, 400)
        self.assertIn("299", apply_res.json()["error"])

        place_res = self._post_json(
            self.client,
            "/orders/checkout/place-order/",
            {**self.delivery_payload, "coupon_code": "FIRST50"},
        )
        self.assertEqual(place_res.status_code, 400)
        self.assertEqual(Order.objects.filter(user=self.user).count(), 0)
        self.assertEqual(CouponRedemption.objects.count(), 0)
        self.first50.refresh_from_db()
        self.assertEqual(self.first50.times_used, 0)

    def test_first50_exact_299_and_399_and_500_subtotals(self):
        # ₹299 subtotal -> ₹50 off -> ₹249.00
        self.client.force_login(self.user)
        self._set_cart(self.user, [(self.regular_299, 1)])
        apply_res = self._post_json(self.client, "/orders/api/apply-coupon/", {"code": "first50"})
        self.assertEqual(apply_res.status_code, 200)
        self.assertEqual(apply_res.json()["discount_amount"], "50.00")
        self.assertEqual(apply_res.json()["new_total"], "249.00")
        # Applying to cart must NOT redeem
        self.assertEqual(CouponRedemption.objects.count(), 0)
        self.first50.refresh_from_db()
        self.assertEqual(self.first50.times_used, 0)

        order_res = self._post_json(
            self.client,
            "/orders/checkout/place-order/",
            {**self.delivery_payload, "coupon_code": "FIRST50"},
        )
        self.assertEqual(order_res.status_code, 201)
        data = order_res.json()
        self.assertEqual(data["discount_amount"], "50.00")
        self.assertEqual(data["total_amount"], "249.00")
        self.assertEqual(data["payment_method"], "COD")

        # ₹399 subtotal on eligible second account -> ₹349.00
        client2 = Client()
        client2.force_login(self.other_user)
        self._set_cart(self.other_user, [(self.regular_399, 1)])
        res_399 = self._post_json(
            client2,
            "/orders/checkout/place-order/",
            {**self.delivery_payload, "coupon_code": "FIRST50"},
        )
        self.assertEqual(res_399.status_code, 201)
        self.assertEqual(res_399.json()["total_amount"], "349.00")

        # ₹500 subtotal preview on a fresh account -> ₹450.00
        user3 = User.objects.create_user(username="u500", email="u500@tipsycart.in", password="StrongPass!123")
        client3 = Client()
        client3.force_login(user3)
        self._set_cart(user3, [(self.regular_500, 1)])
        res_500 = self._post_json(client3, "/orders/api/apply-coupon/", {"code": "FIRST50"})
        self.assertEqual(res_500.status_code, 200)
        self.assertEqual(res_500.json()["new_total"], "450.00")

    def test_returning_customer_and_pending_order_rejected_for_first50(self):
        # Prior Delivered order without coupon disqualifies user from FIRST50
        Order.objects.create(
            user=self.user,
            full_name="Old Order",
            phone="9876543210",
            address="Civil Lines",
            city="Kanpur",
            state="Uttar Pradesh",
            pincode="208001",
            total_amount=Decimal("200.00"),
            status="Delivered",
            payment_method="COD",
        )
        self.client.force_login(self.user)
        self._set_cart(self.user, [(self.regular_399, 1)])
        res = self._post_json(
            self.client,
            "/orders/checkout/place-order/",
            {**self.delivery_payload, "coupon_code": "FIRST50"},
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("first order", res.json()["error"].lower())

        # Prior Pending order on other_user also reserves/blocks FIRST50
        Order.objects.create(
            user=self.other_user,
            full_name="Pending Buyer",
            phone="9876543211",
            address="Kakadeo",
            city="Kanpur",
            state="Uttar Pradesh",
            pincode="208025",
            total_amount=Decimal("150.00"),
            status="Pending",
            payment_method="COD",
        )
        client2 = Client()
        client2.force_login(self.other_user)
        self._set_cart(self.other_user, [(self.regular_399, 1)])
        res2 = self._post_json(client2, "/orders/api/apply-coupon/", {"code": "FIRST50"})
        self.assertEqual(res2.status_code, 400)

    def test_repeat_redemption_blocked_across_web_and_mobile_and_db_constraint(self):
        self.client.force_login(self.user)
        self._set_cart(self.user, [(self.regular_299, 1)])
        first_res = self._post_json(
            self.client,
            "/orders/checkout/place-order/",
            {**self.delivery_payload, "coupon_code": "FIRST50"},
        )
        self.assertEqual(first_res.status_code, 201)

        # Second web attempt
        self._set_cart(self.user, [(self.regular_399, 1)])
        second_res = self._post_json(
            self.client,
            "/orders/checkout/place-order/",
            {**self.delivery_payload, "coupon_code": "FIRST50"},
        )
        self.assertEqual(second_res.status_code, 400)

        # Second attempt via mobile API token
        token = Token.objects.create(user=self.user)
        api_client = Client(HTTP_AUTHORIZATION=f"Token {token.key}")
        mob_res = self._post_json(
            api_client,
            "/orders/checkout/mobile-order/",
            {
                **self.delivery_payload,
                "items": [{"product_id": self.regular_399.id, "quantity": 1}],
                "coupon_code": "FIRST50",
            },
        )
        self.assertEqual(mob_res.status_code, 400)

        # Direct DB unique constraint rejects second active CouponRedemption for same (coupon, user)
        dummy_order = Order.objects.create(
            user=self.user,
            **{k: v for k, v in self.delivery_payload.items() if k != "payment_method"},
            total_amount=Decimal("399.00"),
            payment_method="COD",
            status="Pending",
        )
        with self.assertRaises(IntegrityError):
            CouponRedemption.objects.create(
                coupon=self.first50,
                user=self.user,
                order=dummy_order,
                status="reserved",
                is_active=True,
                enforce_single_per_user=True,
                discount_amount=Decimal("50.00"),
            )

    def test_cancelled_and_delivery_failed_orders_release_first50_redemption(self):
        # 1. Place order with FIRST50, then cancel -> eligibility released
        self.client.force_login(self.user)
        self._set_cart(self.user, [(self.regular_299, 1)])
        res1 = self._post_json(
            self.client,
            "/orders/checkout/place-order/",
            {**self.delivery_payload, "coupon_code": "FIRST50"},
        )
        self.assertEqual(res1.status_code, 201)
        order1_id = res1.json()["order_id"]

        cancel_res = self.client.post(f"/orders/cancel/{order1_id}/")
        self.assertEqual(cancel_res.status_code, 302)
        redemption1 = CouponRedemption.objects.get(order_id=order1_id)
        self.assertFalse(redemption1.is_active)
        self.assertEqual(redemption1.status, "released")
        self.first50.refresh_from_db()
        self.assertEqual(self.first50.times_used, 0)

        # 2. Retry with FIRST50 -> accepted; then Delivery Failed -> released again
        self._set_cart(self.user, [(self.regular_299, 1)])
        res2 = self._post_json(
            self.client,
            "/orders/checkout/place-order/",
            {**self.delivery_payload, "coupon_code": "FIRST50"},
        )
        self.assertEqual(res2.status_code, 201)
        order2 = Order.objects.get(pk=res2.json()["order_id"])
        DeliveryAssignment.objects.create(order=order2, partner=self.partner, status="Out for Delivery")

        driver_client = Client()
        driver_client.force_login(self.partner_user)
        fail_res = driver_client.post(
            reverse("delivery:fail_delivery", args=[order2.delivery_assignment.id]),
            {"failure_reason": "Customer unreachable"},
        )
        self.assertEqual(fail_res.status_code, 302)
        redemption2 = CouponRedemption.objects.get(order=order2)
        self.assertFalse(redemption2.is_active)
        self.assertEqual(redemption2.status, "released")
        self.first50.refresh_from_db()
        self.assertEqual(self.first50.times_used, 0)

        # 3. Retry third time -> succeeds and marks Delivered -> permanently redeemed
        self._set_cart(self.user, [(self.regular_399, 1)])
        res3 = self._post_json(
            self.client,
            "/orders/checkout/place-order/",
            {**self.delivery_payload, "coupon_code": "FIRST50"},
        )
        self.assertEqual(res3.status_code, 201)
        order3 = Order.objects.get(pk=res3.json()["order_id"])
        DeliveryAssignment.objects.create(order=order3, partner=self.partner, status="Out for Delivery")
        driver_client.post(reverse("delivery:deliver_order", args=[order3.delivery_assignment.id]))

        redemption3 = CouponRedemption.objects.get(order=order3)
        self.assertTrue(redemption3.is_active)
        self.assertEqual(redemption3.status, "redeemed")

    def test_excludes_discounted_and_todays_deal_items_and_rejects_forged_totals_and_stacking(self):
        self.client.force_login(self.user)

        # Forged client cart_total=500 while real cart only has ₹100 item -> rejected
        self._set_cart(self.user, [(self.regular_100, 1)])
        forged_res = self._post_json(
            self.client,
            "/orders/api/apply-coupon/",
            {"code": "FIRST50", "cart_total": "999.00"},
        )
        self.assertEqual(forged_res.status_code, 400)

        # Pure Today's Deals / already-discounted cart (2 × ₹150 = ₹300) -> rejected by FIRST50
        self._set_cart(self.user, [(self.deal_item, 2)])
        deal_only_res = self._post_json(self.client, "/orders/api/apply-coupon/", {"code": "FIRST50"})
        self.assertEqual(deal_only_res.status_code, 400)
        self.assertIn("discounted", deal_only_res.json()["error"].lower())

        # Mixed cart: ₹100 regular + ₹300 deals = ₹400 raw, but eligible non-discounted is ₹100 < ₹299 -> rejected
        self._set_cart(self.user, [(self.regular_100, 1), (self.deal_item, 2)])
        mixed_low_res = self._post_json(self.client, "/orders/api/apply-coupon/", {"code": "FIRST50"})
        self.assertEqual(mixed_low_res.status_code, 400)
        self.assertIn("299", mixed_low_res.json()["error"])

        # Mixed cart: ₹299 regular + ₹150 deal = ₹449 raw, eligible ₹299 >= ₹299 -> ₹50 off => ₹399.00
        self._set_cart(self.user, [(self.regular_299, 1), (self.deal_item, 1)])
        mixed_ok_res = self._post_json(self.client, "/orders/api/apply-coupon/", {"code": "FIRST50"})
        self.assertEqual(mixed_ok_res.status_code, 200)
        self.assertEqual(mixed_ok_res.json()["discount_amount"], "50.00")
        self.assertEqual(mixed_ok_res.json()["new_total"], "399.00")

        # Coupon stacking rejected
        stack_res = self._post_json(
            self.client,
            "/orders/checkout/place-order/",
            {**self.delivery_payload, "coupon_code": "FIRST50,SAVE10", "discount_amount": "500.00", "total_amount": "1.00"},
        )
        self.assertEqual(stack_res.status_code, 400)

        # Client forged discount_amount/total_amount on valid order is ignored; server recalculates ₹399.00
        clean_res = self._post_json(
            self.client,
            "/orders/checkout/place-order/",
            {**self.delivery_payload, "coupon_code": "FIRST50", "discount_amount": "400.00", "total_amount": "1.00"},
        )
        self.assertEqual(clean_res.status_code, 201)
        self.assertEqual(clean_res.json()["total_amount"], "399.00")
        self.assertEqual(clean_res.json()["discount_amount"], "50.00")

    def test_anonymous_guest_rejected_for_first50_and_cod_only_enforced_everywhere(self):
        # Anonymous apply_coupon with FIRST50 -> 401
        anon_apply = self._post_json(self.client, "/orders/api/apply-coupon/", {"code": "FIRST50"})
        self.assertEqual(anon_apply.status_code, 401)

        # Anonymous guest checkout with FIRST50 -> 401
        anon_order = self._post_json(
            self.client,
            "/orders/checkout/guest-order/",
            {
                **self.delivery_payload,
                "items": [{"product_id": self.regular_299.id, "quantity": 1}],
                "coupon_code": "FIRST50",
            },
        )
        self.assertEqual(anon_order.status_code, 401)
        self.assertEqual(Order.objects.count(), 0)

        # Anonymous guest order without coupon (COD) -> succeeds cleanly with DB total
        guest_ok = self._post_json(
            self.client,
            "/orders/checkout/guest-order/",
            {
                **self.delivery_payload,
                "items": [{"product_id": self.regular_299.id, "quantity": 1}],
            },
        )
        self.assertEqual(guest_ok.status_code, 201)
        self.assertEqual(guest_ok.json()["payment_method"], "COD")
        self.assertEqual(guest_ok.json()["total_amount"], "299.00")

        # UPI rejected on guest, mobile, and web checkout endpoints
        upi_guest = self._post_json(
            self.client,
            "/orders/checkout/guest-order/",
            {
                **self.delivery_payload,
                "payment_method": "UPI",
                "items": [{"product_id": self.regular_299.id, "quantity": 1}],
            },
        )
        self.assertEqual(upi_guest.status_code, 400)

        self.client.force_login(self.user)
        self._set_cart(self.user, [(self.regular_299, 1)])
        upi_web = self._post_json(
            self.client,
            "/orders/checkout/place-order/",
            {**self.delivery_payload, "payment_method": "UPI"},
        )
        self.assertEqual(upi_web.status_code, 400)

        token = Token.objects.create(user=self.other_user)
        api_client = Client(HTTP_AUTHORIZATION=f"Token {token.key}")
        upi_mobile = self._post_json(
            api_client,
            "/orders/checkout/mobile-order/",
            {
                **self.delivery_payload,
                "payment_method": "UPI",
                "items": [{"product_id": self.regular_299.id, "quantity": 1}],
            },
        )
        self.assertEqual(upi_mobile.status_code, 400)

    def test_expired_inactive_invalid_coupons_and_existing_coupons_compatibility_and_rate_limit(self):
        expired = Coupon.objects.create(
            code="OLD50",
            discount_type="fixed",
            discount_value=Decimal("50.00"),
            min_order_amount=Decimal("100.00"),
            end_date=timezone.now() - timedelta(hours=1),
            is_active=True,
        )
        self.client.force_login(self.user)
        self._set_cart(self.user, [(self.regular_299, 1)])

        self.assertEqual(self._post_json(self.client, "/orders/api/apply-coupon/", {"code": "NOPE999"}).status_code, 404)
        self.assertEqual(self._post_json(self.client, "/orders/api/apply-coupon/", {"code": expired.code}).status_code, 400)

        # Existing reusable percentage coupon works across multiple orders by same user & on deal items
        res1 = self._post_json(
            self.client,
            "/orders/checkout/place-order/",
            {**self.delivery_payload, "coupon_code": "SAVE10"},
        )
        self.assertEqual(res1.status_code, 201)
        self.assertEqual(res1.json()["discount_amount"], "29.90")
        self.assertEqual(res1.json()["total_amount"], "269.10")

        self._set_cart(self.user, [(self.deal_item, 1)])
        res2 = self._post_json(
            self.client,
            "/orders/checkout/place-order/",
            {**self.delivery_payload, "coupon_code": "SAVE10"},
        )
        self.assertEqual(res2.status_code, 201)
        self.assertEqual(res2.json()["discount_amount"], "15.00")

        # Rate limit burst & abuse cooldown test
        cache.clear()
        self._set_cart(self.user, [(self.regular_299, 1)])
        statuses = [
            self._post_json(self.client, "/orders/api/apply-coupon/", {"code": "NOPE"}).status_code
            for _ in range(10)
        ]
        self.assertIn(429, statuses)

        # Abuse cooldown also blocks coupon-bearing checkout POST with HTTP 429,
        # while legitimate non-coupon COD checkout still succeeds cleanly (201).
        blocked_checkout = self._post_json(
            self.client,
            "/orders/checkout/place-order/",
            {**self.delivery_payload, "coupon_code": "FIRST50"},
        )
        self.assertEqual(blocked_checkout.status_code, 429)

        legit_no_coupon = self._post_json(
            self.client,
            "/orders/checkout/place-order/",
            {**self.delivery_payload},
        )
        self.assertEqual(legit_no_coupon.status_code, 201)

    def test_guest_general_coupon_no_double_decrement_across_cancelled_and_delivery_failed(self):
        from django.contrib.admin.sites import AdminSite
        from django.test import RequestFactory
        from orders.admin import OrderAdmin

        # Two anonymous guest orders using general SAVE10 coupon -> times_used == 2
        for _ in range(2):
            res = self._post_json(
                self.client,
                "/orders/checkout/guest-order/",
                {
                    **self.delivery_payload,
                    "items": [{"product_id": self.regular_299.id, "quantity": 1}],
                    "coupon_code": "SAVE10",
                },
            )
            self.assertEqual(res.status_code, 201)

        self.save10.refresh_from_db()
        self.assertEqual(self.save10.times_used, 2)

        guest_order1 = Order.objects.filter(coupon=self.save10, user__isnull=True).order_by("id").first()
        staff = User.objects.create_user(
            username="admin_guest_sync",
            email="admin_guest_sync@tipsycart.in",
            password="StrongPass!123",
            is_staff=True,
            is_superuser=True,
        )
        req = RequestFactory().post("/admin/orders/order/")
        req.user = staff
        order_admin = OrderAdmin(Order, AdminSite())

        # Transition Pending -> Cancelled: decrements times_used once (2 -> 1)
        guest_order1.status = "Cancelled"
        order_admin.save_model(req, guest_order1, form=None, change=True)
        self.save10.refresh_from_db()
        self.assertEqual(self.save10.times_used, 1)

        # Repeated transition Cancelled -> Delivery Failed must NOT decrement a second time
        guest_order1.status = "Delivery Failed"
        order_admin.save_model(req, guest_order1, form=None, change=True)
        self.save10.refresh_from_db()
        self.assertEqual(self.save10.times_used, 1)


class ConcurrentCouponRedemptionTests(TransactionTestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username="racebuyer",
            email="racebuyer@tipsycart.in",
            password="StrongPass!123",
        )
        self.cat = Category.objects.create(name="Pantry", slug="pantry", is_active=True)
        self.prod = Product.objects.create(
            name="Race Grocery Pack",
            category=self.cat.name,
            category_ref=self.cat,
            price=Decimal("320.00"),
            original_price=Decimal("320.00"),
            discount_enabled=False,
            stock=50,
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
        self.token = Token.objects.create(user=self.user)

    def test_concurrent_first50_requests_allow_only_single_redemption(self):
        barrier = threading.Barrier(2)
        results = []
        payload = json.dumps({
            "full_name": "Race Customer",
            "phone": "9876543210",
            "address": "Mall Road",
            "city": "Kanpur",
            "state": "Uttar Pradesh",
            "pincode": "208001",
            "payment_method": "COD",
            "items": [{"product_id": self.prod.id, "quantity": 1}],
            "coupon_code": "FIRST50",
        })

        def worker():
            close_old_connections()
            c = Client(HTTP_AUTHORIZATION=f"Token {self.token.key}")
            try:
                barrier.wait(timeout=5)
                resp = c.post("/orders/checkout/mobile-order/", data=payload, content_type="application/json")
                results.append(resp.status_code)
            finally:
                close_old_connections()

        t1 = threading.Thread(target=worker)
        t2 = threading.Thread(target=worker)
        t1.start()
        t2.start()
        t1.join(timeout=15)
        t2.join(timeout=15)

        self.assertEqual(len(results), 2)
        self.assertEqual(results.count(201), 1, f"Expected strictly 1 created order, got statuses={results}")
        self.assertEqual(Order.objects.filter(user=self.user, coupon=self.first50).count(), 1)
        self.assertEqual(CouponRedemption.objects.filter(user=self.user, coupon=self.first50, is_active=True).count(), 1)
        self.first50.refresh_from_db()
        self.assertEqual(self.first50.times_used, 1)
