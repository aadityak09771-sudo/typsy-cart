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
            "delivery_latitude": "26.472500",
            "delivery_longitude": "80.313000",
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

        # ₹500 subtotal preview on a fresh account -> ₹450.00 (web session + mobile Token auth)
        user3 = User.objects.create_user(username="u500", email="u500@tipsycart.in", password="StrongPass!123")
        client3 = Client()
        client3.force_login(user3)
        self._set_cart(user3, [(self.regular_500, 1)])
        res_500 = self._post_json(client3, "/orders/api/apply-coupon/", {"code": "FIRST50"})
        self.assertEqual(res_500.status_code, 200)
        self.assertEqual(res_500.json()["new_total"], "450.00")

        token3 = Token.objects.create(user=user3)
        mob_apply = self._post_json(
            Client(HTTP_AUTHORIZATION=f"Token {token3.key}"),
            "/orders/api/apply-coupon/",
            {"code": "FIRST50", "items": [{"product_id": self.regular_500.id, "quantity": 1}]},
        )
        self.assertEqual(mob_apply.status_code, 200)
        self.assertEqual(mob_apply.json()["discount_amount"], "50.00")
        self.assertEqual(mob_apply.json()["new_total"], "450.00")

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

        # Anonymous guest checkout without coordinates or outside 10 km Kanpur radius rejected with 400
        no_coords_guest = self._post_json(
            self.client,
            "/orders/checkout/guest-order/",
            {
                **{k: v for k, v in self.delivery_payload.items() if not k.startswith("delivery_")},
                "items": [{"product_id": self.regular_299.id, "quantity": 1}],
            },
        )
        self.assertEqual(no_coords_guest.status_code, 400)

        far_coords_guest = self._post_json(
            self.client,
            "/orders/checkout/guest-order/",
            {
                **self.delivery_payload,
                "delivery_latitude": "26.846700",
                "delivery_longitude": "80.946200",
                "items": [{"product_id": self.regular_299.id, "quantity": 1}],
            },
        )
        self.assertEqual(far_coords_guest.status_code, 400)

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
        from django.contrib.messages.storage.fallback import FallbackStorage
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
        req.session = self.client.session
        req._messages = FallbackStorage(req)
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
            "delivery_latitude": "26.472500",
            "delivery_longitude": "80.313000",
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


class CartApiSyncRegressionTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username="cartbuyer",
            email="cartbuyer@tipsycart.in",
            password="StrongPass!123",
        )
        self.token = Token.objects.create(user=self.user)
        self.api_client = Client(HTTP_AUTHORIZATION=f"Token {self.token.key}")
        self.cat, _ = Category.objects.get_or_create(
            slug="cart-sync-test",
            defaults={"name": "Cart Sync Test", "is_active": True},
        )
        self.product = Product.objects.create(
            name="Fresh Paneer 200g",
            category=self.cat.name,
            category_ref=self.cat,
            price=Decimal("95.00"),
            original_price=Decimal("95.00"),
            discount_enabled=False,
            stock=3,
            is_active=True,
            is_available=True,
            approval_status="approved",
        )

    def test_remove_from_cart_without_cart_row_returns_200(self):
        self.assertFalse(Cart.objects.filter(user=self.user).exists())
        resp = self.api_client.post(
            "/orders/cart/remove/",
            data=json.dumps({"product_id": self.product.id}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body["success"])
        self.assertEqual(body["cart_count"], 0)
        self.assertEqual(body["quantity"], 0)
        self.assertEqual(body["product_id"], self.product.id)

    def test_cart_token_add_fetch_remove_clear_and_stock_validation(self):
        unauth = Client().get("/orders/cart/")
        self.assertEqual(unauth.status_code, 401)

        add_res = self.api_client.post(
            "/orders/cart/add/",
            data=json.dumps({"product_id": self.product.id, "quantity": 2}),
            content_type="application/json",
        )
        self.assertEqual(add_res.status_code, 200)
        self.assertEqual(add_res.json()["cart_count"], 2)

        over_stock = self.api_client.post(
            "/orders/cart/add/",
            data=json.dumps({"product_id": self.product.id, "quantity": 2}),
            content_type="application/json",
        )
        self.assertEqual(over_stock.status_code, 400)

        get_res = self.api_client.get("/orders/cart/")
        self.assertEqual(get_res.status_code, 200)
        cart_data = get_res.json()
        self.assertEqual(cart_data["count"], 2)
        self.assertEqual(len(cart_data["items"]), 1)
        cart_item_id = cart_data["items"][0]["cart_item_id"]

        dec_res = self.api_client.post(
            "/orders/cart/remove/",
            data=json.dumps({"cart_item_id": cart_item_id, "product_id": self.product.id}),
            content_type="application/json",
        )
        self.assertEqual(dec_res.status_code, 200)
        self.assertEqual(dec_res.json()["quantity"], 1)
        self.assertEqual(dec_res.json()["cart_count"], 1)

        clear_res = self.api_client.post("/orders/cart/clear/", data="{}", content_type="application/json")
        self.assertEqual(clear_res.status_code, 200)
        self.assertEqual(clear_res.json()["cart_count"], 0)
        self.assertEqual(self.api_client.get("/orders/cart/").json()["items"], [])


class MobileOrderCancelAndTrackingTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username="trackbuyer",
            email="trackbuyer@tipsycart.in",
            password="StrongPass!123",
        )
        self.other_user = User.objects.create_user(
            username="othertrackbuyer",
            email="othertrackbuyer@tipsycart.in",
            password="StrongPass!123",
        )
        self.token = Token.objects.create(user=self.user)
        self.other_token = Token.objects.create(user=self.other_user)
        self.api_client = Client(HTTP_AUTHORIZATION=f"Token {self.token.key}")
        self.other_client = Client(HTTP_AUTHORIZATION=f"Token {self.other_token.key}")
        self.cat, _ = Category.objects.get_or_create(
            slug="track-cancel-test",
            defaults={"name": "Track Cancel Test", "is_active": True},
        )
        self.product = Product.objects.create(
            name="Mango Smoothie Pack",
            category=self.cat.name,
            category_ref=self.cat,
            price=Decimal("180.00"),
            original_price=Decimal("180.00"),
            discount_enabled=False,
            stock=5,
            is_active=True,
            is_available=True,
            approval_status="approved",
        )

    def test_mobile_cancel_api_restores_stock_and_rejects_shipped_orders(self):
        from orders.models import OrderItem
        from delivery.models import OrderStatusHistory

        unauth_res = Client().post("/orders/api/cancel/1/", data="{}", content_type="application/json")
        self.assertEqual(unauth_res.status_code, 401)

        place_res = self.api_client.post(
            "/orders/checkout/mobile-order/",
            data=json.dumps({
                "full_name": "Track Buyer",
                "phone": "9876543210",
                "address": "14 Mall Road, Kanpur",
                "city": "Kanpur",
                "state": "Uttar Pradesh",
                "pincode": "208001",
                "delivery_latitude": "26.472500",
                "delivery_longitude": "80.313000",
                "payment_method": "COD",
                "items": [{"product_id": self.product.id, "quantity": 2}],
            }),
            content_type="application/json",
        )
        self.assertEqual(place_res.status_code, 201)
        order_id = place_res.json()["order_id"]
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 3)

        # Other user cannot cancel this order
        other_res = self.other_client.post(
            f"/orders/api/cancel/{order_id}/",
            data="{}",
            content_type="application/json",
        )
        self.assertEqual(other_res.status_code, 404)

        # Owner cancels Pending order
        cancel_res = self.api_client.post(
            f"/orders/api/cancel/{order_id}/",
            data="{}",
            content_type="application/json",
        )
        self.assertEqual(cancel_res.status_code, 200)
        payload = cancel_res.json()
        self.assertTrue(payload["success"])
        self.assertEqual(payload["status"], "Cancelled")
        self.assertEqual(payload["order_id"], order_id)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 5)
        self.assertTrue(
            OrderStatusHistory.objects.filter(order_id=order_id, new_status="Cancelled").exists()
        )

        # Shipped order cannot be cancelled
        shipped_order = Order.objects.create(
            user=self.user,
            full_name="Track Buyer",
            phone="9876543210",
            address="14 Mall Road, Kanpur",
            city="Kanpur",
            state="Uttar Pradesh",
            pincode="208001",
            total_amount=Decimal("180.00"),
            status="Shipped",
            delivery_latitude=Decimal("26.472500"),
            delivery_longitude=Decimal("80.313000"),
        )
        OrderItem.objects.create(order=shipped_order, product=self.product, quantity=1, price=Decimal("180.00"))
        shipped_res = self.api_client.post(
            f"/orders/api/cancel/{shipped_order.id}/",
            data="{}",
            content_type="application/json",
        )
        self.assertEqual(shipped_res.status_code, 400)

    def test_my_orders_api_includes_tracking_fields_and_live_tracking_endpoint(self):
        order = Order.objects.create(
            user=self.user,
            full_name="Track Buyer",
            phone="9876543210",
            address="14 Mall Road, Kanpur",
            city="Kanpur",
            state="Uttar Pradesh",
            pincode="208001",
            total_amount=Decimal("180.00"),
            status="Shipped",
            delivery_latitude=Decimal("26.472500"),
            delivery_longitude=Decimal("80.313000"),
        )
        driver_user = User.objects.create_user(
            username="driver_live_test",
            email="driver_live@tipsycart.in",
            password="StrongPass!123",
        )
        partner = DeliveryPartner.objects.create(
            user=driver_user,
            full_name="Ravi Verma",
            phone="9988776655",
            vehicle_type="bike",
            vehicle_number="UP78AB1234",
            current_latitude=Decimal("26.475000"),
            current_longitude=Decimal("80.315000"),
            location_updated_at=timezone.now(),
            is_sharing_location=True,
            is_active=True,
        )
        DeliveryAssignment.objects.create(
            order=order,
            partner=partner,
            status="Out for Delivery",
        )

        orders_res = self.api_client.get("/accounts/api/my-orders/")
        self.assertEqual(orders_res.status_code, 200)
        orders_list = orders_res.json()["orders"]
        self.assertEqual(len(orders_list), 1)
        row = orders_list[0]
        self.assertFalse(row["can_cancel"])
        self.assertIn("step_info", row)
        self.assertIn("steps", row["step_info"])
        self.assertIn("eta_display", row)

        track_res = self.api_client.get(f"/orders/api/track/{order.id}/")
        self.assertEqual(track_res.status_code, 200)
        track_json = track_res.json()
        self.assertEqual(track_json["order_id"], order.id)
        self.assertTrue(track_json["tracking_active"])
        self.assertEqual(track_json["driver"]["name"], "Ravi Verma")
        self.assertIsNotNone(track_json["driver_location"]["latitude"])
        self.assertIsNotNone(track_json["destination"]["latitude"])
        self.assertEqual(self.other_client.get(f"/orders/api/track/{order.id}/").status_code, 404)


class RazorpayPaymentIntegrationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username="rzpbuyer",
            email="rzpbuyer@tipsycart.in",
            password="StrongPass!123",
        )
        self.other_user = User.objects.create_user(
            username="rzpother",
            email="rzpother@tipsycart.in",
            password="StrongPass!123",
        )
        self.token = Token.objects.create(user=self.user)
        self.other_token = Token.objects.create(user=self.other_user)
        self.api_client = Client(HTTP_AUTHORIZATION=f"Token {self.token.key}")
        self.other_client = Client(HTTP_AUTHORIZATION=f"Token {self.other_token.key}")
        self.cat, _ = Category.objects.get_or_create(
            slug="rzp-test-cat",
            defaults={"name": "Razorpay Test Cat", "is_active": True},
        )
        self.product = Product.objects.create(
            name="Dark Chocolate Truffle Box",
            category=self.cat.name,
            category_ref=self.cat,
            price=Decimal("300.00"),
            original_price=Decimal("300.00"),
            discount_enabled=False,
            stock=6,
            is_active=True,
            is_available=True,
            approval_status="approved",
        )
        self.coupon = Coupon.objects.create(
            code="FIRST50",
            discount_type="flat",
            discount_value=Decimal("50.00"),
            min_order_amount=Decimal("299.00"),
            per_user_limit=1,
            is_active=True,
        )
        self.checkout_payload = {
            "full_name": "Rzp Buyer",
            "phone": "9876543210",
            "address": "22 Swaroop Nagar, Kanpur",
            "city": "Kanpur",
            "state": "Uttar Pradesh",
            "pincode": "208001",
            "delivery_latitude": "26.472500",
            "delivery_longitude": "80.313000",
            "coupon_code": "FIRST50",
            "items": [{"product_id": self.product.id, "quantity": 1}],
        }

    def test_returns_503_when_razorpay_keys_not_configured(self):
        from django.test import override_settings

        with override_settings(RAZORPAY_KEY_ID="", RAZORPAY_KEY_SECRET=""):
            res = self.api_client.post(
                "/orders/api/payments/razorpay/create-order/",
                data=json.dumps(self.checkout_payload),
                content_type="application/json",
            )
            self.assertEqual(res.status_code, 503)
            self.assertEqual(res.json().get("code"), "razorpay_not_configured")
            self.assertEqual(Order.objects.count(), 0)

    def test_create_checkout_page_and_verify_hmac_flow(self):
        import hashlib
        import hmac
        from unittest.mock import MagicMock, patch
        from django.test import override_settings
        from orders.models import RazorpayPaymentIntent

        cart, _ = Cart.objects.get_or_create(user=self.user)
        CartItem.objects.create(cart=cart, product=self.product, quantity=1)

        mock_rp_resp = MagicMock()
        mock_rp_resp.ok = True
        mock_rp_resp.status_code = 200
        mock_rp_resp.json.return_value = {"id": "order_RzpTest12345", "amount": 25000, "currency": "INR"}

        with override_settings(RAZORPAY_KEY_ID="rzp_test_abc", RAZORPAY_KEY_SECRET="secret_xyz_123"):
            with patch("orders.razorpay_views.requests.post", return_value=mock_rp_resp) as post_mock:
                init_res = self.api_client.post(
                    "/orders/api/payments/razorpay/create-order/",
                    data=json.dumps(self.checkout_payload),
                    content_type="application/json",
                )
            self.assertEqual(init_res.status_code, 201)
            post_mock.assert_called_once()
            init_data = init_res.json()
            self.assertEqual(init_data["razorpay_order_id"], "order_RzpTest12345")
            self.assertEqual(init_data["amount_paise"], 25000)
            self.assertEqual(init_data["discount_amount"], "50.00")
            self.assertIn("/orders/payments/razorpay/checkout/", init_data["checkout_url"])

            # Order & stock must NOT be committed until payment is verified
            self.assertEqual(Order.objects.count(), 0)
            self.product.refresh_from_db()
            self.assertEqual(self.product.stock, 6)

            # Checkout page loads cleanly
            page_res = self.client.get(
                "/orders/payments/razorpay/checkout/?order_id=order_RzpTest12345&callback=tipsycartapp%3A%2F%2Fpayment-result"
            )
            self.assertEqual(page_res.status_code, 200)
            self.assertContains(page_res, "checkout.razorpay.com/v1/checkout.js")
            self.assertContains(page_res, "order_RzpTest12345")

            # Forged signature rejected
            bad_verify = self.api_client.post(
                "/orders/api/payments/razorpay/verify/",
                data=json.dumps({
                    "razorpay_order_id": "order_RzpTest12345",
                    "razorpay_payment_id": "pay_Test999",
                    "razorpay_signature": "forged_signature",
                }),
                content_type="application/json",
            )
            self.assertEqual(bad_verify.status_code, 400)
            self.assertEqual(Order.objects.count(), 0)

            # Reset intent back to created so valid signature test proceeds on the same order
            RazorpayPaymentIntent.objects.filter(razorpay_order_id="order_RzpTest12345").update(status="created")

            valid_sig = hmac.new(
                b"secret_xyz_123",
                b"order_RzpTest12345|pay_Test999",
                hashlib.sha256,
            ).hexdigest()

            # Other user cannot verify this user's intent
            wrong_user_res = self.other_client.post(
                "/orders/api/payments/razorpay/verify/",
                data=json.dumps({
                    "razorpay_order_id": "order_RzpTest12345",
                    "razorpay_payment_id": "pay_Test999",
                    "razorpay_signature": valid_sig,
                }),
                content_type="application/json",
            )
            self.assertEqual(wrong_user_res.status_code, 403)

            # Valid verification confirms paid order, redeems coupon, deducts stock, clears cart
            verify_res = self.api_client.post(
                "/orders/api/payments/razorpay/verify/",
                data=json.dumps({
                    "razorpay_order_id": "order_RzpTest12345",
                    "razorpay_payment_id": "pay_Test999",
                    "razorpay_signature": valid_sig,
                }),
                content_type="application/json",
            )
            self.assertEqual(verify_res.status_code, 201)
            vdata = verify_res.json()
            self.assertTrue(vdata["success"])
            self.assertEqual(vdata["payment_method"], "UPI")
            self.assertEqual(vdata["payment_status"], "Paid")
            self.assertEqual(vdata["total_amount"], "250.00")
            self.assertEqual(vdata["razorpay_payment_id"], "pay_Test999")

            self.product.refresh_from_db()
            self.assertEqual(self.product.stock, 5)
            self.assertFalse(CartItem.objects.filter(cart__user=self.user).exists())
            self.assertTrue(CouponRedemption.objects.filter(order_id=vdata["order_id"], coupon=self.coupon).exists())

            # Idempotent repeat verify call returns 200 without duplicating order or decrementing stock again
            dup_res = self.api_client.post(
                "/orders/api/payments/razorpay/verify/",
                data=json.dumps({
                    "razorpay_order_id": "order_RzpTest12345",
                    "razorpay_payment_id": "pay_Test999",
                    "razorpay_signature": valid_sig,
                }),
                content_type="application/json",
            )
            self.assertEqual(dup_res.status_code, 200)
            self.assertEqual(Order.objects.count(), 1)
            self.product.refresh_from_db()
            self.assertEqual(self.product.stock, 5)

            # MyOrdersAPIView returns payment_status and razorpay_payment_id
            orders_res = self.api_client.get("/accounts/api/my-orders/")
            self.assertEqual(orders_res.status_code, 200)
            row = orders_res.json()["orders"][0]
            self.assertEqual(row["payment_method"], "UPI")
            self.assertEqual(row["payment_status"], "Paid")
            self.assertEqual(row["razorpay_payment_id"], "pay_Test999")

    def test_select_for_update_queries_avoid_outer_joins_for_postgresql(self):
        from orders.models import RazorpayPaymentIntent
        from products.models import ProductVariant

        intent_sql = str(
            RazorpayPaymentIntent.objects.select_for_update()
            .filter(razorpay_order_id="order_test")
            .query
        ).upper()
        product_sql = str(
            Product.objects.select_for_update()
            .filter(id__in=[self.product.id])
            .order_by("id")
            .query
        ).upper()
        variant_sql = str(
            ProductVariant.objects.select_for_update()
            .filter(id__in=[1])
            .order_by("id")
            .query
        ).upper()
        add_cart_variant_sql = str(
            ProductVariant.objects.order_by()
            .select_for_update()
            .filter(id=1, product=self.product, is_active=True)
            .query
        ).upper()

        self.assertNotIn("OUTER JOIN", intent_sql)
        self.assertNotIn("OUTER JOIN", product_sql)
        self.assertNotIn("OUTER JOIN", variant_sql)
        self.assertNotIn("OUTER JOIN", add_cart_variant_sql)


class CatalogQueryPerformanceTests(TestCase):
    def setUp(self):
        from products.models import ProductColour, ProductSize, ProductVariant, Subcategory

        self.categories = []
        for idx in range(5):
            cat = Category.objects.create(
                name=f"Perf Cat {idx}",
                slug=f"perf-cat-{idx}",
                is_active=True,
                display_order=idx,
            )
            Subcategory.objects.create(
                category=cat,
                name=f"Perf Sub {idx}",
                slug=f"perf-sub-{idx}",
                is_active=True,
                display_order=idx,
            )
            self.categories.append(cat)

        for idx in range(8):
            cat = self.categories[idx % len(self.categories)]
            prod = Product.objects.create(
                name=f"Perf Serum Item {idx}",
                category=cat.name,
                category_ref=cat,
                product_type="variable",
                price=Decimal("250.00"),
                original_price=Decimal("300.00"),
                stock=0,
                is_active=True,
                is_available=True,
                approval_status="approved",
            )
            colour = ProductColour.objects.create(
                product=prod,
                name=f"Rose {idx}",
                color_code="#e11d48",
                is_active=True,
            )
            size = ProductSize.objects.create(
                product=prod,
                name="30ml",
                is_active=True,
            )
            ProductVariant.objects.create(
                product=prod,
                colour=colour,
                size=size,
                sku=f"PERF-{idx}-1",
                price=Decimal("250.00"),
                original_price=Decimal("300.00"),
                stock=5,
                is_active=True,
            )

    def test_products_categories_and_search_apis_use_constant_bounded_queries(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        with CaptureQueriesContext(connection) as prod_ctx:
            prod_res = self.client.get("/orders/api/products/")
        self.assertEqual(prod_res.status_code, 200)
        prod_payload = prod_res.json()
        self.assertEqual(len(prod_payload["products"]), 8)
        self.assertLessEqual(len(prod_ctx), 9)

        with CaptureQueriesContext(connection) as cat_ctx:
            cat_res = self.client.get("/orders/api/categories/")
        self.assertEqual(cat_res.status_code, 200)
        cat_payload = cat_res.json()
        perf_cats = [c for c in cat_payload["categories"] if c["slug"].startswith("perf-cat-")]
        self.assertEqual(len(perf_cats), 5)
        self.assertEqual(len(perf_cats[0]["subcategories"]), 1)
        self.assertLessEqual(len(cat_ctx), 3)

        with CaptureQueriesContext(connection) as search_ctx:
            search_res = self.client.get("/orders/api/search/?q=Perf")
        self.assertEqual(search_res.status_code, 200)
        search_payload = search_res.json()
        self.assertEqual(search_payload["total"], 8)
        self.assertLessEqual(len(search_ctx), 7)
        if search_payload["results"]:
            self.assertIn("category_id", search_payload["results"][0])
            self.assertIn("subcategory_slug", search_payload["results"][0])

    def test_products_and_categories_apis_exclude_orphan_inactive_and_unapproved_records(self):
        from products.models import Subcategory

        orphan_prod = Product.objects.create(
            name="Deleted Safety Orphan",
            category="",
            price=Decimal("99.00"),
            stock=0,
            is_active=True,
            is_available=False,
            approval_status="approved",
        )
        inactive_cat = Category.objects.create(
            name="Inactive Cat",
            slug="inactive-cat",
            is_active=False,
            approval_status="approved",
        )
        inactive_cat_prod = Product.objects.create(
            name="Hidden Inactive Cat Prod",
            category=inactive_cat.name,
            category_ref=inactive_cat,
            price=Decimal("50.00"),
            stock=5,
            is_active=True,
            approval_status="approved",
        )
        pending_cat = Category.objects.create(
            name="Pending Cat",
            slug="pending-cat",
            is_active=True,
            approval_status="pending",
        )
        active_cat = Category.objects.filter(is_active=True, approval_status="approved").first()
        pending_sub = Subcategory.objects.create(
            category=active_cat,
            name="Pending Sub",
            slug="pending-sub",
            is_active=True,
            approval_status="pending",
        )
        pending_sub_prod = Product.objects.create(
            name="Hidden Pending Sub Prod",
            category=active_cat.name,
            category_ref=active_cat,
            subcategory="Pending Sub",
            subcategory_ref=pending_sub,
            price=Decimal("70.00"),
            stock=5,
            is_active=True,
            approval_status="approved",
        )

        prod_ids = {p["id"] for p in self.client.get("/orders/api/products/").json()["products"]}
        self.assertNotIn(orphan_prod.id, prod_ids)
        self.assertNotIn(inactive_cat_prod.id, prod_ids)
        self.assertNotIn(pending_sub_prod.id, prod_ids)

        cats_json = self.client.get("/orders/api/categories/").json()["categories"]
        cat_slugs = {c["slug"] for c in cats_json}
        self.assertNotIn("inactive-cat", cat_slugs)
        self.assertNotIn("pending-cat", cat_slugs)
        perf_cat0 = next(c for c in cats_json if c["id"] == active_cat.id)
        sub_slugs = {s["slug"] for s in perf_cat0["subcategories"]}
        self.assertNotIn("pending-sub", sub_slugs)

        # Search APIs must also exclude orphan, inactive-category, and unapproved-subcategory products
        search_ids = {
            p["id"] for p in self.client.get("/orders/api/search/?q=Hidden").json()["results"]
        }
        self.assertNotIn(inactive_cat_prod.id, search_ids)
        self.assertNotIn(pending_sub_prod.id, search_ids)
        sugg_ids = {
            p["id"] for p in self.client.get("/api/search/suggestions/?q=Safety").json()["products"]
        }
        self.assertNotIn(orphan_prod.id, sugg_ids)

    def test_vegetables_fruits_api_parity_with_apostrophe_and_case_variations(self):
        from products.models import Subcategory

        vf_cat = Category.objects.create(
            name="VEGETABLES & FRUITS",
            slug="vegetables-fruits",
            is_active=True,
            approval_status="approved",
        )
        fruits_sub = Subcategory.objects.create(
            category=vf_cat,
            name="Fruits",
            slug="fruits",
            is_active=True,
            approval_status="approved",
        )
        veg_sub = Subcategory.objects.create(
            category=vf_cat,
            name="Vegetables",
            slug="Vegetables",
            is_active=True,
            approval_status="approved",
        )
        apple = Product.objects.create(
            name="Fresh Red Apple",
            category="Vegetables & Fruits",
            category_ref=vf_cat,
            subcategory="Fruit's",
            subcategory_ref=fruits_sub,
            price=Decimal("120.00"),
            stock=10,
            is_active=True,
            is_available=True,
            approval_status="approved",
        )
        tomato = Product.objects.create(
            name="Fresh Desi Tomato",
            category="Vegetables & Fruits",
            category_ref=vf_cat,
            subcategory="Vegetables",
            subcategory_ref=veg_sub,
            price=Decimal("40.00"),
            stock=0,
            is_active=True,
            is_available=False,
            approval_status="approved",
        )

        vf_res = self.client.get("/orders/api/products/?category=vegetables-fruits")
        self.assertEqual(vf_res.status_code, 200)
        vf_prods = vf_res.json()["products"]
        self.assertEqual({p["id"] for p in vf_prods}, {apple.id, tomato.id})

        fruits_res = self.client.get("/orders/api/products/?category=vegetables-fruits&subcategory=fruits")
        self.assertEqual(fruits_res.status_code, 200)
        fruits_prods = fruits_res.json()["products"]
        self.assertEqual([p["id"] for p in fruits_prods], [apple.id])
        self.assertEqual(fruits_prods[0]["subcategory_id"], fruits_sub.id)
        self.assertEqual(fruits_prods[0]["subcategory_slug"], "fruits")
        self.assertTrue(fruits_prods[0]["is_available"])
        self.assertEqual(fruits_prods[0]["stock"], 10)

        veg_res = self.client.get("/orders/api/products/?category=vegetables-fruits&subcategory=vegetables")
        self.assertEqual(veg_res.status_code, 200)
        veg_prods = veg_res.json()["products"]
        self.assertEqual([p["id"] for p in veg_prods], [tomato.id])
        self.assertFalse(veg_prods[0]["is_available"])
        self.assertEqual(veg_prods[0]["stock"], 0)


class SwiggyCheckoutAddressTipPhotoTests(TestCase):
    def setUp(self):
        cache.clear()
        self.customer = User.objects.create_user(
            username="swiggy_buyer",
            email="swiggy_buyer@tipsycart.in",
            password="StrongPass!123",
        )
        self.other_customer = User.objects.create_user(
            username="other_buyer",
            email="other_buyer@tipsycart.in",
            password="StrongPass!123",
        )
        self.driver_user = User.objects.create_user(
            username="swiggy_driver",
            email="swiggy_driver@tipsycart.in",
            password="StrongPass!123",
        )
        self.partner = DeliveryPartner.objects.create(
            user=self.driver_user,
            full_name="Arjun Rider",
            phone="9111222333",
            vehicle_type="bike",
            vehicle_number="UP78XX1234",
            is_active=True,
            availability_status="available",
        )
        self.token = Token.objects.create(user=self.customer)
        self.other_token = Token.objects.create(user=self.other_customer)
        self.cat, _ = Category.objects.get_or_create(
            slug="groceries-swiggy-checkout-test",
            defaults={"name": "Groceries Swiggy Checkout Test", "is_active": True},
        )
        self.product = Product.objects.create(
            name="Cold Brew Bottle Test",
            category=self.cat.name,
            category_ref=self.cat,
            price=Decimal("100.00"),
            stock=25,
            is_active=True,
            is_available=True,
            approval_status="approved",
        )
        self.coupon, _ = Coupon.objects.get_or_create(
            code="SWIGGYTIPSY20",
            defaults={
                "discount_type": "fixed",
                "discount_value": Decimal("20.00"),
                "min_order_amount": Decimal("50.00"),
                "is_active": True,
            },
        )

    @staticmethod
    def _make_png_file(name="door.png"):
        import io
        from PIL import Image
        from django.core.files.uploadedfile import SimpleUploadedFile

        buf = io.BytesIO()
        img = Image.new("RGB", (32, 32), color=(249, 115, 22))
        img.save(buf, format="PNG")
        return SimpleUploadedFile(name, buf.getvalue(), content_type="image/png")

    def test_structured_address_and_web_checkout_bill_tip_and_idempotency(self):
        self.client.force_login(self.customer)
        addr_res = self.client.post(
            "/api/customer/addresses/",
            data=json.dumps(
                {
                    "label": "House",
                    "full_name": "Aditya Kumar",
                    "phone": "9696338646",
                    "house_flat_number": "117/426/14 O Block",
                    "floor_number": "1st",
                    "building_street": "Geeta Nagar Road",
                    "area_locality": "Geeta Nagar",
                    "delivery_instructions": "Leave at door; Avoid ringing bell",
                    "city": "Kanpur",
                    "state": "Uttar Pradesh",
                    "pincode": "208025",
                    "latitude": "26.483057",
                    "longitude": "80.288212",
                    "is_default": True,
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(addr_res.status_code, 201)
        addr_data = addr_res.json()["address"]
        self.assertEqual(addr_data["label"], "House")
        self.assertEqual(addr_data["floor_number"], "1st")
        self.assertEqual(addr_data["delivery_instructions"], "Leave at door; Avoid ringing bell")

        cart, _ = Cart.objects.get_or_create(user=self.customer)
        CartItem.objects.create(cart=cart, product=self.product, quantity=2)

        payload = {
            "address_label": "House",
            "full_name": "Aditya Kumar",
            "phone": "9696338646",
            "house_flat_number": "117/426/14 O Block",
            "floor_number": "1st",
            "building_street": "Geeta Nagar Road",
            "area_locality": "Geeta Nagar",
            "delivery_instructions": "Avoid ringing bell",
            "city": "Kanpur",
            "state": "Uttar Pradesh",
            "pincode": "208025",
            "delivery_latitude": "26.483057",
            "delivery_longitude": "80.288212",
            "coupon_code": "SWIGGYTIPSY20",
            "rider_tip": "20.00",
            "idempotency_key": "idem-web-001",
            "payment_method": "COD",
        }
        res = self.client.post(
            "/orders/checkout/place-order/",
            data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 201)
        body = res.json()
        self.assertEqual(body["item_total"], "200.00")
        self.assertEqual(body["discount_amount"], "20.00")
        self.assertEqual(body["tax_amount"], "0.00")
        self.assertEqual(body["delivery_fee"], "0.00")
        self.assertEqual(body["rider_tip"], "20.00")
        self.assertEqual(body["total_amount"], "200.00")
        self.assertEqual(body["step_info"]["steps"][0]["name"], "Order Received")

        # Duplicate submit with same idempotency_key returns existing order without creating a second order or decrementing stock again
        dup_res = self.client.post(
            "/orders/checkout/place-order/",
            data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(dup_res.status_code, 200)
        self.assertEqual(dup_res.json()["order_id"], body["order_id"])
        self.assertEqual(Order.objects.filter(idempotency_key="idem-web-001").count(), 1)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 23)

    def test_tip_bounds_and_cod_only_enforced(self):
        api_headers = {"HTTP_AUTHORIZATION": f"Token {self.token.key}"}
        bad_tip_res = self.client.post(
            "/orders/checkout/mobile-order/",
            data=json.dumps(
                {
                    "full_name": "Aditya Kumar",
                    "phone": "9696338646",
                    "address": "117 Geeta Nagar",
                    "city": "Kanpur",
                    "state": "Uttar Pradesh",
                    "pincode": "208025",
                    "delivery_latitude": "26.483057",
                    "delivery_longitude": "80.288212",
                    "payment_method": "COD",
                    "rider_tip": "600",
                    "items": [{"product_id": self.product.id, "quantity": 1}],
                }
            ),
            content_type="application/json",
            **api_headers,
        )
        self.assertEqual(bad_tip_res.status_code, 400)

        upi_res = self.client.post(
            "/orders/checkout/mobile-order/",
            data=json.dumps(
                {
                    "full_name": "Aditya Kumar",
                    "phone": "9696338646",
                    "address": "117 Geeta Nagar",
                    "city": "Kanpur",
                    "state": "Uttar Pradesh",
                    "pincode": "208025",
                    "delivery_latitude": "26.483057",
                    "delivery_longitude": "80.288212",
                    "payment_method": "UPI",
                    "items": [{"product_id": self.product.id, "quantity": 1}],
                }
            ),
            content_type="application/json",
            **api_headers,
        )
        self.assertEqual(upi_res.status_code, 400)

    def test_building_photo_stage_auth_delivery_delete_and_tip_release(self):
        from django.core.files.storage import default_storage
        from django.core.files.uploadedfile import SimpleUploadedFile
        from orders.photo_service import cleanup_expired_building_photos

        api_headers = {"HTTP_AUTHORIZATION": f"Token {self.token.key}"}

        # Reject invalid image bytes
        bad_file = SimpleUploadedFile("bad.jpg", b"not-an-image", content_type="image/jpeg")
        bad_stage = self.client.post(
            "/orders/api/building-photo/stage/",
            data={"photo": bad_file},
            **api_headers,
        )
        self.assertEqual(bad_stage.status_code, 400)

        # Stage valid PNG
        stage_res = self.client.post(
            "/orders/api/building-photo/stage/",
            data={"photo": self._make_png_file("door1.png")},
            **api_headers,
        )
        self.assertEqual(stage_res.status_code, 201)
        stage_token = stage_res.json()["token"]

        # Place mobile order attaching staged photo + ₹30 tip
        order_res = self.client.post(
            "/orders/checkout/mobile-order/",
            data=json.dumps(
                {
                    "address_label": "Office",
                    "full_name": "Aditya Kumar",
                    "phone": "9696338646",
                    "house_flat_number": "2nd Floor Cabin",
                    "area_locality": "Geeta Nagar",
                    "city": "Kanpur",
                    "state": "Uttar Pradesh",
                    "pincode": "208025",
                    "delivery_latitude": "26.483057",
                    "delivery_longitude": "80.288212",
                    "rider_tip": "30",
                    "building_photo_token": stage_token,
                    "payment_method": "COD",
                    "items": [{"product_id": self.product.id, "quantity": 1}],
                }
            ),
            content_type="application/json",
            **api_headers,
        )
        self.assertEqual(order_res.status_code, 201)
        order_id = order_res.json()["order_id"]
        order = Order.objects.get(pk=order_id)
        self.assertTrue(bool(order.building_photo))
        stored_name = order.building_photo.name

        # Owner can fetch protected photo
        owner_photo_res = self.client.get(f"/orders/api/building-photo/{order_id}/", **api_headers)
        self.assertEqual(owner_photo_res.status_code, 200)

        # Unrelated user gets 403
        other_headers = {"HTTP_AUTHORIZATION": f"Token {self.other_token.key}"}
        other_photo_res = self.client.get(f"/orders/api/building-photo/{order_id}/", **other_headers)
        self.assertEqual(other_photo_res.status_code, 403)

        # Assign driver, pick up, out for delivery, and deliver
        assignment = DeliveryAssignment.objects.create(
            order=order,
            partner=self.partner,
            status="Out for Delivery",
        )
        order.status = "Out for Delivery"
        order.save(update_fields=["status"])

        driver_client = Client()
        driver_client.force_login(self.driver_user)
        session = driver_client.session
        session["tc_active_portal"] = "driver"
        session.save()

        # Assigned driver can view photo while Out for Delivery
        driver_photo_res = driver_client.get(f"/orders/api/building-photo/{order_id}/")
        self.assertEqual(driver_photo_res.status_code, 200)

        # Complete delivery -> tip released and door photo deleted
        deliver_res = driver_client.post(
            reverse("delivery:deliver_order", args=[assignment.id])
        )
        self.assertEqual(deliver_res.status_code, 302)
        order.refresh_from_db()
        self.assertEqual(order.status, "Delivered")
        self.assertTrue(order.tip_released)
        self.assertEqual(order.tip_recipient_id, self.partner.id)
        self.assertIsNotNone(order.building_photo_deleted_at)
        self.assertFalse(default_storage.exists(stored_name))

        # After delivery photo is 404 even for owner
        post_deliv_res = self.client.get(f"/orders/api/building-photo/{order_id}/", **api_headers)
        self.assertEqual(post_deliv_res.status_code, 404)

        # Expired staged photo cleanup removes old uploads
        stage2 = self.client.post(
            "/orders/api/building-photo/stage/",
            data={"photo": self._make_png_file("door2.png")},
            **api_headers,
        )
        self.assertEqual(stage2.status_code, 201)
        from orders.models import OrderBuildingPhotoUpload

        expired_rec = OrderBuildingPhotoUpload.objects.get(upload_token=stage2.json()["token"])
        expired_rec.expires_at = timezone.now() - timedelta(hours=25)
        expired_rec.save(update_fields=["expires_at"])
        cleaned = cleanup_expired_building_photos()
        self.assertGreaterEqual(cleaned["staged_deleted"], 1)

    def test_track_order_template_has_no_leaflet_or_osm(self):
        self.client.force_login(self.customer)
        order = Order.objects.create(
            user=self.customer,
            full_name="Aditya Kumar",
            phone="9696338646",
            address="117 Geeta Nagar",
            city="Kanpur",
            state="Uttar Pradesh",
            pincode="208025",
            delivery_latitude=Decimal("26.483057"),
            delivery_longitude=Decimal("80.288212"),
            total_amount=Decimal("120.00"),
            payment_method="COD",
            status="Pending",
        )
        res = self.client.get(f"/track-order/?order_id={order.id}")
        self.assertEqual(res.status_code, 200)
        html = res.content.decode("utf-8")
        self.assertNotIn("leaflet", html.lower())
        self.assertNotIn("tile.openstreetmap.org", html.lower())
        self.assertIn("Order Received", html)

    def test_website_checkout_supports_gps_and_manual_area_pin_without_forcing_gps(self):
        from accounts.models import CustomerAddress
        from accounts.serviceability import KANPUR_RESTRICTION_MESSAGE, MISSING_COORDINATES_MESSAGE

        self.client.force_login(self.customer)
        page_res = self.client.get("/checkout/")
        self.assertEqual(page_res.status_code, 200)
        page_html = page_res.content.decode("utf-8")
        self.assertIn('id="checkout-gps-pin-btn"', page_html)
        self.assertIn('id="checkout-open-loc-btn"', page_html)
        self.assertIn('id="tc-location-modal"', page_html)

        cart, _ = Cart.objects.get_or_create(user=self.customer)
        CartItem.objects.create(cart=cart, product=self.product, quantity=1)

        # 1. Manual text WITHOUT coordinates or pinned saved address -> rejected with 400 + clear message
        no_pin_res = self.client.post(
            "/orders/checkout/place-order/",
            data=json.dumps({
                "full_name": "Manual Buyer",
                "phone": "9696338646",
                "house_flat_number": "18/2 Kakadeo",
                "area_locality": "Kakadeo",
                "city": "Kanpur",
                "state": "Uttar Pradesh",
                "pincode": "208025",
                "payment_method": "COD",
            }),
            content_type="application/json",
        )
        self.assertEqual(no_pin_res.status_code, 400)
        self.assertEqual(no_pin_res.json()["error"], MISSING_COORDINATES_MESSAGE)

        # 2. Manual address WITHOUT GPS permission using a pinned Kanpur CustomerAddress -> 201
        pinned_addr = CustomerAddress.objects.create(
            user=self.customer,
            label="Home",
            full_name="Manual Buyer",
            phone="9696338646",
            house_flat_number="18/2 Kakadeo",
            area_locality="Kakadeo",
            address_line="18/2 Kakadeo, Kanpur",
            city="Kanpur",
            state="Uttar Pradesh",
            pincode="208025",
            latitude=Decimal("26.483057"),
            longitude=Decimal("80.288212"),
            is_default=True,
        )
        manual_pin_res = self.client.post(
            "/orders/checkout/place-order/",
            data=json.dumps({
                "address_label": "House",
                "full_name": "Manual Buyer",
                "phone": "9696338646",
                "house_flat_number": "18/2B Custom Flat",
                "floor_number": "2nd",
                "building_street": "Main Kakadeo Lane",
                "area_locality": "Kakadeo",
                "city": "Kanpur",
                "state": "Uttar Pradesh",
                "pincode": "208025",
                "delivery_address_id": pinned_addr.id,
                "payment_method": "COD",
            }),
            content_type="application/json",
        )
        self.assertEqual(manual_pin_res.status_code, 201)
        manual_order = Order.objects.get(pk=manual_pin_res.json()["order_id"])
        self.assertEqual(manual_order.house_flat_number, "18/2B Custom Flat")
        self.assertEqual(manual_order.delivery_latitude, Decimal("26.483057"))

        # 3. Outside 10 km GPS coordinates still blocked with Kanpur restriction message
        CartItem.objects.create(cart=cart, product=self.product, quantity=1)
        far_res = self.client.post(
            "/orders/checkout/place-order/",
            data=json.dumps({
                "full_name": "Far Buyer",
                "phone": "9696338646",
                "address": "Gomti Nagar, Lucknow",
                "city": "Lucknow",
                "state": "Uttar Pradesh",
                "pincode": "226010",
                "delivery_latitude": "26.846700",
                "delivery_longitude": "80.946200",
                "payment_method": "COD",
            }),
            content_type="application/json",
        )
        self.assertEqual(far_res.status_code, 400)
        self.assertEqual(far_res.json()["error"], KANPUR_RESTRICTION_MESSAGE)
