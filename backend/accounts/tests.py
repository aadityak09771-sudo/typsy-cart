from django.test import TestCase, Client
from django.contrib.auth import get_user_model
from django.urls import reverse

User = get_user_model()


class AuthenticationAndSessionTests(TestCase):

    def setUp(self):
        self.client = Client(SERVER_NAME="127.0.0.1")
        self.customer_user = User.objects.create_user(
            username="Test Customer",
            email="customer@example.com",
            password="CustomerPass123!"
        )
        self.admin_user = User.objects.create_superuser(
            username="testadmin",
            email="admin@example.com",
            password="AdminPass123!"
        )
        self.inactive_user = User.objects.create_user(
            username="Inactive User",
            email="inactive@example.com",
            password="InactivePass123!",
            is_active=False
        )

    # TEST 1: Customer logs in -> Customer Dashboard opens
    def test_customer_login_dashboard_opens(self):
        response = self.client.post(
            reverse("login"),
            {"username": "Test Customer", "password": "CustomerPass123!"},
            follow=True
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["user"].is_authenticated)
        self.assertEqual(response.context["user"].username, "Test Customer")
        self.assertContains(response, "Test Customer")
        self.assertContains(response, "My Profile")

    # TEST 2: Customer logs out -> Session is cleared
    def test_customer_logout_session_cleared(self):
        self.client.login(username="Test Customer", password="CustomerPass123!")
        # Test POST logout
        response = self.client.post(reverse("logout"), follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["user"].is_authenticated)

        # Test GET logout
        self.client.login(username="Test Customer", password="CustomerPass123!")
        response = self.client.get(reverse("logout"), follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["user"].is_authenticated)

    # TEST 3: Admin logs in -> Django Administration opens
    def test_admin_login_and_admin_opens(self):
        response = self.client.post(
            "/admin/login/",
            {"username": "testadmin", "password": "AdminPass123!"},
            follow=True
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["user"].is_authenticated)
        self.assertTrue(response.context["user"].is_staff)
        self.assertContains(response, "Site administration")

    # TEST 4: Admin logs out -> Session is cleared
    def test_admin_logout_session_cleared(self):
        self.client.login(username="testadmin", password="AdminPass123!")
        response = self.client.get("/admin/logout/", follow=True)
        self.assertEqual(response.status_code, 200)
        # Verify access to admin is now denied
        admin_response = self.client.get("/admin/")
        self.assertEqual(admin_response.status_code, 302)
        self.assertIn("/admin/login/", admin_response.url)

    # TEST 5: Normal customer attempts to open /admin/ -> Access is denied
    def test_normal_customer_denied_admin_access(self):
        self.client.login(username="Test Customer", password="CustomerPass123!")
        response = self.client.get("/admin/", follow=True)
        self.assertEqual(response.status_code, 200)
        # Should be redirected to admin login with error message and logout link
        self.assertContains(response, "You are authenticated as Test Customer, but are not authorized to access this page")
        self.assertContains(response, "Log out of Test Customer")
        self.assertNotContains(response, "Site administration")

    # TEST 6: Admin attempts to open customer dashboard -> Correct behavior is maintained
    def test_admin_opens_customer_dashboard(self):
        self.client.login(username="testadmin", password="AdminPass123!")
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Welcome, testadmin! 👋")

    # TEST 7: Customer in normal window, Admin in Incognito window -> Both work independently
    def test_simultaneous_independent_sessions(self):
        normal_client = Client(SERVER_NAME="127.0.0.1")
        incognito_client = Client(SERVER_NAME="127.0.0.1")

        # Customer logs into normal client
        normal_client.post(
            reverse("login"),
            {"username": "Test Customer", "password": "CustomerPass123!"}
        )
        # Admin logs into incognito client
        incognito_client.post(
            "/admin/login/",
            {"username": "testadmin", "password": "AdminPass123!"}
        )

        # Normal client dashboard
        resp1 = normal_client.get(reverse("dashboard"))
        self.assertEqual(resp1.status_code, 200)
        self.assertEqual(resp1.context["user"].username, "Test Customer")

        # Incognito client admin
        resp2 = incognito_client.get("/admin/")
        self.assertEqual(resp2.status_code, 200)
        self.assertContains(resp2, "Site administration")

        # Normal client still denied admin
        resp3 = normal_client.get("/admin/", follow=True)
        self.assertContains(resp3, "You are authenticated as Test Customer, but are not authorized to access this page")

    # TEST 8: Switch from Customer to Admin in the same browser -> Correct logout and account switching
    def test_switch_customer_to_admin_same_browser(self):
        # 1. Customer logs in
        self.client.post(
            reverse("login"),
            {"username": "Test Customer", "password": "CustomerPass123!"}
        )
        dashboard_resp = self.client.get(reverse("dashboard"))
        self.assertContains(dashboard_resp, "Test Customer")

        # 2. Customer logs out (via the admin error note link)
        logout_resp = self.client.get(reverse("logout") + "?next=/admin/login/", follow=True)
        self.assertEqual(logout_resp.status_code, 200)
        self.assertNotContains(logout_resp, "You are authenticated as")

        # 3. Admin logs in
        admin_resp = self.client.post(
            "/admin/login/",
            {"username": "testadmin", "password": "AdminPass123!"},
            follow=True
        )
        self.assertEqual(admin_resp.status_code, 200)
        self.assertContains(admin_resp, "Site administration")

    # TEST 9: Invalid password -> Login is rejected
    def test_invalid_password_rejected(self):
        response = self.client.post(
            reverse("login"),
            {"username": "Test Customer", "password": "WrongPassword999!"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Invalid username or password. Please try again.")

    # TEST 10: Refresh the page after login -> Correct user identity remains displayed
    def test_refresh_preserves_identity(self):
        self.client.login(username="Test Customer", password="CustomerPass123!")
        # First visit
        resp1 = self.client.get(reverse("dashboard"))
        self.assertContains(resp1, "Welcome, Test Customer! 👋")
        # Refresh (second request)
        resp2 = self.client.get(reverse("dashboard"))
        self.assertContains(resp2, "Welcome, Test Customer! 👋")

    # Additional security & edge-case tests
    def test_inactive_user_cannot_login(self):
        response = self.client.post(
            reverse("login"),
            {"username": "Inactive User", "password": "InactivePass123!"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Invalid username or password. Please try again.")

    def test_unauthenticated_dashboard_redirects(self):
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/?next=/accounts/dashboard/", response.url)

    def test_customer_registration_success(self):
        """Register route seamlessly redirects to passwordless OTP authentication flow."""
        response = self.client.get(reverse("register"))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("login"))


class WishlistAndAddressIsolationTests(TestCase):
    def setUp(self):
        from decimal import Decimal
        from delivery.models import DeliveryPartner
        from products.models import Category, Product

        self.user_a = User.objects.create_user(username="wl_cust_a", email="wla@tipsycart.in", password="PassA!234")
        self.user_b = User.objects.create_user(username="wl_cust_b", email="wlb@tipsycart.in", password="PassB!234")
        self.cat, _ = Category.objects.get_or_create(
            slug="wishlist-test-cat",
            defaults={"name": "Wishlist Test Cat", "is_active": True},
        )
        self.prod = Product.objects.create(
            name="Wishlist Approved Item",
            brand="KanpurSelect",
            pack_size="500 g",
            price=Decimal("150.00"),
            original_price=Decimal("180.00"),
            stock=10,
            category=self.cat.name,
            category_ref=self.cat,
            is_active=True,
            approval_status="approved",
        )
        self.pending_prod = Product.objects.create(
            name="Wishlist Pending Hidden Item",
            price=Decimal("90.00"),
            original_price=Decimal("100.00"),
            stock=5,
            category=self.cat.name,
            category_ref=self.cat,
            is_active=False,
            approval_status="pending",
        )
        self.driver_user_a = User.objects.create_user(username="drv_loc_a", password="DriverPass!234")
        self.driver_user_b = User.objects.create_user(username="drv_loc_b", password="DriverPass!234")
        self.driver_a = DeliveryPartner.objects.create(
            user=self.driver_user_a, phone="9000011111", vehicle_type="scooter", is_active=True
        )
        self.driver_b = DeliveryPartner.objects.create(
            user=self.driver_user_b, phone="9000022222", vehicle_type="scooter", is_active=True
        )

    def test_wishlist_auth_isolation_and_unavailable_product_handling(self):
        from django.test import Client
        from rest_framework.authtoken.models import Token
        from rest_framework.test import APIClient
        from accounts.models import WishlistItem

        anon = Client()
        self.assertIn(anon.get("/api/customer/wishlist/").status_code, (401, 403))
        self.assertIn(
            anon.post("/api/customer/wishlist/toggle/", {"product_id": self.prod.id}, content_type="application/json").status_code,
            (401, 403),
        )
        ssr_anon = anon.get("/wishlist/", follow=False)
        self.assertEqual(ssr_anon.status_code, 302)
        self.assertIn("/login/?next=/wishlist/", ssr_anon.url)

        tok_a = Token.objects.create(user=self.user_a)
        tok_b = Token.objects.create(user=self.user_b)
        api_a = APIClient()
        api_b = APIClient()
        api_a.credentials(HTTP_AUTHORIZATION=f"Token {tok_a.key}")
        api_b.credentials(HTTP_AUTHORIZATION=f"Token {tok_b.key}")

        # Cannot add pending/unapproved product
        self.assertEqual(api_a.post("/api/customer/wishlist/toggle/", {"product_id": self.pending_prod.id}, format="json").status_code, 404)

        # Customer A toggles approved product into wishlist
        add_r = api_a.post("/api/customer/wishlist/toggle/", {"product_id": self.prod.id}, format="json")
        self.assertEqual(add_r.status_code, 201)
        self.assertTrue(add_r.json()["in_wishlist"])
        item_id = add_r.json()["item_id"]

        # Customer B cannot read or delete Customer A's wishlist item
        self.assertEqual(api_b.get("/api/customer/wishlist/").json()["count"], 0)
        self.assertEqual(api_b.delete(f"/api/customer/wishlist/{item_id}/").status_code, 404)
        self.assertTrue(WishlistItem.objects.filter(pk=item_id).exists())

        # Product deactivation later does not break /wishlist/ page & allows safe removal
        self.prod.is_active = False
        self.prod.save(update_fields=["is_active"])
        web_a = Client()
        web_a.force_login(self.user_a)
        page = web_a.get("/wishlist/")
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "Currently Unavailable")

        rem_r = api_a.post("/api/customer/wishlist/toggle/", {"product_id": self.prod.id}, format="json")
        self.assertEqual(rem_r.status_code, 200)
        self.assertFalse(rem_r.json()["in_wishlist"])

    def test_wishlist_post_and_variant_switching(self):
        from decimal import Decimal
        from rest_framework.authtoken.models import Token
        from rest_framework.test import APIClient
        from products.models import Product, ProductVariant

        var_prod = Product.objects.create(
            name="Variant Wishlist Shirt",
            product_type="variable",
            price=Decimal("499.00"),
            stock=0,
            category=self.cat.name,
            category_ref=self.cat,
            is_active=True,
            approval_status="approved",
        )
        v1 = ProductVariant.objects.create(
            product=var_prod,
            variant_name="Red - M",
            price=Decimal("499.00"),
            original_price=Decimal("599.00"),
            stock=5,
            is_active=True,
        )
        v2 = ProductVariant.objects.create(
            product=var_prod,
            variant_name="Blue - L",
            price=Decimal("549.00"),
            original_price=Decimal("649.00"),
            stock=3,
            is_active=True,
        )

        tok_a = Token.objects.create(user=self.user_a)
        api_a = APIClient()
        api_a.credentials(HTTP_AUTHORIZATION=f"Token {tok_a.key}")

        # Add via POST /api/customer/wishlist/ with variant 1
        post_r = api_a.post(
            "/api/customer/wishlist/",
            {"product_id": var_prod.id, "variant_id": v1.id},
            format="json",
        )
        self.assertEqual(post_r.status_code, 201)
        self.assertEqual(post_r.json()["variant_id"], v1.id)
        self.assertEqual(post_r.json()["item"]["product"]["variant_title"], "Red - M")

        # Toggle while viewing variant 2 updates saved variant instead of deleting
        sw_r = api_a.post(
            "/api/customer/wishlist/toggle/",
            {"product_id": var_prod.id, "variant_id": v2.id},
            format="json",
        )
        self.assertEqual(sw_r.status_code, 200)
        self.assertTrue(sw_r.json()["in_wishlist"])
        self.assertEqual(sw_r.json()["variant_id"], v2.id)
        self.assertEqual(sw_r.json()["item"]["product"]["price"], "549.00")
        self.assertEqual(sw_r.json()["item"]["product"]["variant_title"], "Blue - L")

        # Toggle again on same variant 2 removes it
        off_r = api_a.post(
            "/api/customer/wishlist/toggle/",
            {"product_id": var_prod.id, "variant_id": v2.id},
            format="json",
        )
        self.assertEqual(off_r.status_code, 200)
        self.assertFalse(off_r.json()["in_wishlist"])

    def test_customer_addresses_coordinates_checkout_and_driver_isolation(self):
        from decimal import Decimal
        from django.test import Client
        from rest_framework.authtoken.models import Token
        from rest_framework.test import APIClient
        from accounts.models import CustomerAddress
        from delivery.models import DeliveryAssignment
        from orders.models import Cart, CartItem, Order

        tok_a = Token.objects.create(user=self.user_a)
        tok_b = Token.objects.create(user=self.user_b)
        api_a = APIClient()
        api_b = APIClient()
        api_a.credentials(HTTP_AUTHORIZATION=f"Token {tok_a.key}")
        api_b.credentials(HTTP_AUTHORIZATION=f"Token {tok_b.key}")

        # Invalid coordinates rejected
        bad_geo = api_a.post(
            "/api/customer/addresses/",
            {
                "label": "Home",
                "full_name": "Riya Singh",
                "phone": "9876543210",
                "address_line": "Mall Road",
                "city": "Kanpur",
                "state": "Uttar Pradesh",
                "pincode": "208001",
                "latitude": "120.50",
                "longitude": "80.33",
            },
            format="json",
        )
        self.assertEqual(bad_geo.status_code, 400)

        # Valid saved address created
        ok_geo = api_a.post(
            "/api/customer/addresses/",
            {
                "label": "Home",
                "full_name": "Riya Singh",
                "phone": "9876543210",
                "address_line": "42 Swaroop Nagar",
                "city": "Kanpur",
                "state": "Uttar Pradesh",
                "pincode": "208002",
                "latitude": "26.472500",
                "longitude": "80.313000",
            },
            format="json",
        )
        self.assertEqual(ok_geo.status_code, 201)
        addr_id = ok_geo.json()["address"]["id"]

        # Cross-customer address isolation
        self.assertEqual(api_b.get(f"/api/customer/addresses/{addr_id}/").status_code, 404)
        self.assertEqual(api_b.delete(f"/api/customer/addresses/{addr_id}/").status_code, 404)

        # Customer A places COD order referencing saved address + coordinates
        cart = Cart.objects.create(user=self.user_a)
        CartItem.objects.create(cart=cart, product=self.prod, quantity=1)
        web_a = Client()
        web_a.force_login(self.user_a)
        # Foreign saved address blocked during checkout
        bad_order = web_a.post(
            "/orders/checkout/place-order/",
            data={
                "full_name": "Riya Singh",
                "phone": "9876543210",
                "address": "42 Swaroop Nagar",
                "city": "Kanpur",
                "state": "Uttar Pradesh",
                "pincode": "208002",
                "payment_method": "COD",
                "delivery_address_id": 999999,
            },
            content_type="application/json",
        )
        self.assertEqual(bad_order.status_code, 404)

        ok_order = web_a.post(
            "/orders/checkout/place-order/",
            data={
                "full_name": "Riya Singh",
                "phone": "9876543210",
                "address": "42 Swaroop Nagar",
                "city": "Kanpur",
                "state": "Uttar Pradesh",
                "pincode": "208002",
                "payment_method": "COD",
                "delivery_address_id": addr_id,
            },
            content_type="application/json",
        )
        self.assertEqual(ok_order.status_code, 201)
        order = Order.objects.get(pk=ok_order.json()["order_id"])
        self.assertEqual(order.delivery_address_ref_id, addr_id)
        self.assertEqual(order.delivery_latitude, Decimal("26.472500"))
        self.assertEqual(order.delivery_longitude, Decimal("80.313000"))

        # Delivery Partner A assigned sees privacy lock before pickup; unassigned Partner B gets 404
        assignment = DeliveryAssignment.objects.create(
            order=order, partner=self.driver_a, status="Assigned"
        )
        drv_a = Client()
        drv_a.force_login(self.driver_user_a)
        det_a_assigned = drv_a.get(f"/delivery/orders/{order.id}/")
        self.assertEqual(det_a_assigned.status_code, 200)
        self.assertNotContains(det_a_assigned, "Open Delivery Directions")
        self.assertNotContains(det_a_assigned, "26.472500")

        # After Partner A accepts and picks up the order, address + directions unlock
        self.assertEqual(
            drv_a.post(f"/delivery/assignment/{assignment.id}/accept/").status_code,
            302,
        )
        self.assertEqual(
            drv_a.post(f"/delivery/assignment/{assignment.id}/pickup/").status_code,
            302,
        )
        det_a_picked = drv_a.get(f"/delivery/orders/{order.id}/")
        self.assertEqual(det_a_picked.status_code, 200)
        self.assertContains(det_a_picked, "Open Delivery Directions")
        self.assertContains(det_a_picked, "Open in Google Maps")
        self.assertContains(det_a_picked, "26.472500")

        drv_b = Client()
        drv_b.force_login(self.driver_user_b)
        self.assertEqual(drv_b.get(f"/delivery/orders/{order.id}/").status_code, 404)

    def test_reverse_geocode_endpoint_validates_coords_and_returns_readable_address(self):
        from unittest.mock import Mock, patch

        c = Client()
        bad = c.get("/api/location/reverse-geocode/?lat=999&lng=80.33")
        self.assertEqual(bad.status_code, 400)

        fake_resp = Mock()
        fake_resp.ok = True
        fake_resp.json.return_value = {
            "display_name": "42 Swaroop Nagar, Kanpur, Uttar Pradesh, 208002, India",
            "address": {
                "house_number": "42",
                "road": "Mall Road",
                "suburb": "Swaroop Nagar",
                "city": "Kanpur",
                "state": "Uttar Pradesh",
                "postcode": "208002",
            },
        }
        with patch("requests.get", return_value=fake_resp):
            ok = c.get("/api/location/reverse-geocode/?lat=26.472500&lng=80.313000")
        self.assertEqual(ok.status_code, 200)
        data = ok.json()
        self.assertTrue(data["success"])
        self.assertTrue(data["available"])
        self.assertEqual(data["address"]["city"], "Kanpur")
        self.assertEqual(data["address"]["pincode"], "208002")


class MobileForgotPasswordApiTests(TestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        self.User = get_user_model()
        self.user = self.User.objects.create_user(
            username="reset_customer",
            email="resetme@tipsycart.in",
            password="InitialStrong!123",
        )

    def test_forgot_password_send_verify_and_reset_flow(self):
        import json
        from unittest.mock import patch
        from django.contrib.auth.hashers import make_password
        from django.utils import timezone
        from datetime import timedelta
        from accounts.models import EmailOTP

        client = Client()

        with patch("accounts.services.otp_service.send_otp_email", return_value=(True, "Sent")) as mock_email:
            send_res = client.post(
                "/accounts/api/auth/forgot-password/send-otp/",
                data=json.dumps({"email": "resetme@tipsycart.in"}),
                content_type="application/json",
            )
        self.assertEqual(send_res.status_code, 200)
        self.assertTrue(send_res.json()["success"])
        mock_email.assert_called_once()

        # Replace OTP hash with known 6-digit code matching the service's SHA-256 scheme or mock verify
        otp_row = EmailOTP.objects.filter(email="resetme@tipsycart.in", purpose="forgot_password").latest("id")
        with patch(
            "accounts.api_views.verify_otp_submission",
            return_value=(True, "Verified", {"otp_id": otp_row.id}),
        ):
            verify_res = client.post(
                "/accounts/api/auth/forgot-password/verify-otp/",
                data=json.dumps({"email": "resetme@tipsycart.in", "otp": "654321"}),
                content_type="application/json",
            )
        self.assertEqual(verify_res.status_code, 200)
        reset_token = verify_res.json()["reset_token"]
        self.assertTrue(reset_token)

        # Weak password rejected
        weak_res = client.post(
            "/accounts/api/auth/reset-password/",
            data=json.dumps({
                "reset_token": reset_token,
                "new_password": "short",
                "confirm_password": "short",
            }),
            content_type="application/json",
        )
        self.assertEqual(weak_res.status_code, 400)

        # Strong 12+ character password succeeds
        ok_res = client.post(
            "/accounts/api/auth/reset-password/",
            data=json.dumps({
                "reset_token": reset_token,
                "new_password": "NewUltraStrong!2026",
                "confirm_password": "NewUltraStrong!2026",
            }),
            content_type="application/json",
        )
        self.assertEqual(ok_res.status_code, 200)
        self.assertTrue(ok_res.json()["success"])
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("NewUltraStrong!2026"))


class ProfileEditAndReverseGeocodeAccuracyTests(TestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        self.User = get_user_model()
        self.user = self.User.objects.create_user(
            username="profile_tester",
            email="profile@tipsycart.in",
            password="StrongPass!123",
        )
        self.other = self.User.objects.create_user(
            username="taken_name",
            email="taken@tipsycart.in",
            password="StrongPass!123",
        )

    def test_profile_get_and_patch_updates_name_and_validates_username(self):
        from rest_framework.authtoken.models import Token
        from rest_framework.test import APIClient

        token = Token.objects.create(user=self.user)
        api = APIClient()
        api.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

        get_res = api.get("/accounts/api/profile/")
        self.assertEqual(get_res.status_code, 200)
        self.assertEqual(get_res.json()["user"]["username"], "profile_tester")
        self.assertEqual(get_res.json()["user"]["first_name"], "")

        dup_res = api.patch(
            "/accounts/api/profile/",
            {"username": "taken_name"},
            format="json",
        )
        self.assertEqual(dup_res.status_code, 400)

        patch_res = api.patch(
            "/accounts/api/profile/",
            {"first_name": "Aarav", "last_name": "Verma", "username": "aarav_kanpur"},
            format="json",
        )
        self.assertEqual(patch_res.status_code, 200)
        self.assertTrue(patch_res.json()["success"])
        self.assertEqual(patch_res.json()["user"]["first_name"], "Aarav")
        self.assertEqual(patch_res.json()["user"]["last_name"], "Verma")
        self.assertEqual(patch_res.json()["user"]["username"], "aarav_kanpur")

    def test_reverse_geocode_never_assumes_missing_pincode(self):
        from unittest.mock import Mock, patch

        c = Client()
        fake_resp = Mock()
        fake_resp.ok = True
        fake_resp.json.return_value = {
            "display_name": "Geeta Nagar, Kanpur, Uttar Pradesh, India",
            "address": {
                "neighbourhood": "Geeta Nagar",
                "city": "Kanpur",
                "state": "Uttar Pradesh",
            },
        }
        with patch("requests.get", return_value=fake_resp) as mock_get:
            ok = c.get("/api/location/reverse-geocode/?lat=26.483057&lng=80.288212")

        self.assertEqual(ok.status_code, 200)
        data = ok.json()
        self.assertTrue(data["available"])
        self.assertEqual(data["address"]["locality"], "Geeta Nagar")
        self.assertEqual(data["address"]["pincode"], "")
        self.assertEqual(mock_get.call_args.kwargs["params"]["zoom"], 18)


class BrandedOTPEmailTests(TestCase):
    def test_otp_email_html_contains_official_https_logo_and_navy_orange_white_branding(self):
        from unittest.mock import patch
        from django.test import override_settings
        from accounts.services.email_service import build_otp_email_html, send_otp_email

        html = build_otp_email_html("482910", "customer_login", expiry_minutes=5)
        self.assertIn("https://tipsycart.in/static/home/images/tipsycart-logo.png", html)
        self.assertIn("#0f2544", html.lower())
        self.assertIn("#ea580c", html.lower())
        self.assertIn("#ffffff", html.lower())
        self.assertIn("482910", html)
        self.assertIn("Valid for 5 minutes only", html)

        with override_settings(SUPPRESS_TEST_EMAILS=False, RESEND_API_KEY="re_test_dummy_key"):
            with patch("accounts.services.email_service.resend.Emails.send", return_value={"id": "msg_123"}) as mock_send:
                ok, msg_id = send_otp_email("Buyer@TipsyCart.in", "482910", "customer_login")
        self.assertTrue(ok)
        self.assertEqual(msg_id, "msg_123")
        sent_params = mock_send.call_args.args[0]
        self.assertEqual(sent_params["to"], ["buyer@tipsycart.in"])
        self.assertEqual(sent_params["subject"], "Your TipsyCart Login Code")
        self.assertIn("https://tipsycart.in/static/home/images/tipsycart-logo.png", sent_params["html"])
        self.assertIn("482910", sent_params["text"])


class LocationSystemWebsiteTests(TestCase):
    def setUp(self):
        self.User = get_user_model()
        self.customer = self.User.objects.create_user(
            username="loc_tester",
            email="loctester@tipsycart.in",
            password="StrongPass!123",
        )

    def test_location_select_10km_inside_outside_and_refresh_persistence(self):
        import json

        c = Client(SERVER_NAME="127.0.0.1")

        # Outside 10 km radius (Lucknow coordinates) rejected
        far_res = c.post(
            "/api/location/select/",
            data=json.dumps({
                "city": "Lucknow",
                "pincode": "226001",
                "address_line": "Hazratganj",
                "latitude": "26.846700",
                "longitude": "80.946200",
            }),
            content_type="application/json",
        )
        self.assertEqual(far_res.status_code, 400)
        self.assertFalse(far_res.json()["serviceable"])

        # Inside 10 km Geeta Nagar radius accepted and persisted in session across refresh
        ok_res = c.post(
            "/api/location/select/",
            data=json.dumps({
                "city": "Kanpur",
                "pincode": "208025",
                "address_line": "Geeta Nagar Block B",
                "landmark": "Near Park",
                "latitude": "26.483057",
                "longitude": "80.288212",
            }),
            content_type="application/json",
        )
        self.assertEqual(ok_res.status_code, 200)
        self.assertTrue(ok_res.json()["serviceable"])
        self.assertEqual(c.session["tipsycart_delivery_location"]["pincode"], "208025")

        home_res = c.get("/")
        self.assertEqual(home_res.status_code, 200)
        self.assertContains(home_res, "Geeta Nagar Block B, 208025")
        self.assertNotContains(home_res, 'id="tc-loc-map"')
        self.assertNotContains(home_res, "tc-loc-recenter-store-btn")
        self.assertNotContains(home_res, "basemaps.cartocdn.com")
        self.assertNotContains(home_res, "openstreetmap")
        self.assertNotContains(home_res, "leaflet")
        self.assertContains(home_res, "tc-loc-gps-btn")
        self.assertContains(home_res, "tc-loc-distance-pill")
        self.assertContains(home_res, "tc-loc-gps-debug")
        self.assertContains(home_res, "tc-loc-bottom-feedback")
        self.assertContains(home_res, "tc-loc-review-btn")
        self.assertContains(home_res, "tc-loc-search-input")
        self.assertContains(home_res, "tc-loc-search-results")
        self.assertContains(home_res, "tc-loc-preset-chips")
        self.assertContains(home_res, 'id="tc-loc-house"')
        self.assertContains(home_res, 'id="tc-loc-state"')
        self.assertContains(home_res, 'id="tc-loc-manual-form" class="tc-loc-manual-form" novalidate')
        self.assertNotContains(home_res, 'id="tc-loc-confirm-city" type="text" required')
        self.assertNotContains(home_res, "tc-loc-label-pills")

    def test_manual_kanpur_address_fallback_without_gps_and_out_of_area_rejection(self):
        import json

        c = Client(SERVER_NAME="127.0.0.1")

        # Valid Kanpur manual entry without GPS coords is allowed without fabricating coordinates
        ok_res = c.post(
            "/api/location/select/",
            data=json.dumps({
                "city": "Kanpur",
                "state": "Uttar Pradesh",
                "pincode": "208025",
                "address_line": "House 14B, Block K, Kakadeo",
                "landmark": "Near Coaching Mandi",
            }),
            content_type="application/json",
        )
        self.assertEqual(ok_res.status_code, 200)
        ok_data = ok_res.json()
        self.assertTrue(ok_data["serviceable"])
        self.assertEqual(ok_data["location"]["pincode"], "208025")
        self.assertEqual(ok_data["location"]["latitude"], "")
        self.assertEqual(ok_data["location"]["longitude"], "")

        # Non-Kanpur manual entry without coords is rejected
        bad_res = c.post(
            "/api/location/select/",
            data=json.dumps({
                "city": "Lucknow",
                "state": "Uttar Pradesh",
                "pincode": "226001",
                "address_line": "Hazratganj",
            }),
            content_type="application/json",
        )
        self.assertEqual(bad_res.status_code, 400)
        self.assertFalse(bad_res.json()["serviceable"])

        # Authenticated saved address allows manual Kanpur without GPS, rejects non-Kanpur PIN
        c.force_login(self.customer)
        addr_ok = c.post(
            "/api/customer/addresses/",
            data=json.dumps({
                "label": "Other",
                "full_name": "Manual Customer",
                "phone": "9876543210",
                "address_line": "House 14B, Kakadeo",
                "landmark": "Near Park",
                "city": "Kanpur",
                "state": "Uttar Pradesh",
                "pincode": "208005",
                "latitude": None,
                "longitude": None,
            }),
            content_type="application/json",
        )
        self.assertEqual(addr_ok.status_code, 201)
        self.assertIsNone(addr_ok.json()["address"]["latitude"])
        self.assertIsNone(addr_ok.json()["address"]["longitude"])

        addr_bad = c.post(
            "/api/customer/addresses/",
            data=json.dumps({
                "label": "Other",
                "full_name": "Manual Customer",
                "phone": "9876543210",
                "address_line": "Gomti Nagar",
                "city": "Lucknow",
                "state": "Uttar Pradesh",
                "pincode": "226010",
                "latitude": None,
                "longitude": None,
            }),
            content_type="application/json",
        )
        self.assertEqual(addr_bad.status_code, 400)

    def test_reverse_geocode_fresh_flag_and_coordinate_echo(self):
        from unittest.mock import Mock, patch
        from django.core.cache import cache

        cache.clear()
        c = Client(SERVER_NAME="127.0.0.1")

        first_resp = Mock()
        first_resp.ok = True
        first_resp.json.return_value = {
            "display_name": "Old Cached Road, Kanpur",
            "address": {"road": "Old Cached Road", "city": "Kanpur", "state": "Uttar Pradesh", "postcode": "208025"},
        }
        second_resp = Mock()
        second_resp.ok = True
        second_resp.json.return_value = {
            "display_name": "Geeta Nagar, Kanpur, Uttar Pradesh, 208025",
            "address": {"neighbourhood": "Geeta Nagar", "city": "Kanpur", "state": "Uttar Pradesh", "postcode": "208025"},
        }
        with patch("requests.get", side_effect=[first_resp, second_resp]) as mock_get:
            r1 = c.get("/api/location/reverse-geocode/?lat=26.483057&lng=80.288212")
            r2_cached = c.get("/api/location/reverse-geocode/?lat=26.483057&lng=80.288212")
            r3_fresh = c.get("/api/location/reverse-geocode/?lat=26.483057&lng=80.288212&fresh=1")

        self.assertEqual(mock_get.call_count, 2)
        self.assertEqual(r1.json()["latitude"], "26.483057")
        self.assertEqual(r1.json()["longitude"], "80.288212")
        self.assertEqual(r2_cached.json()["address"]["locality"], "Old Cached Road")
        self.assertEqual(r3_fresh.json()["address"]["locality"], "Geeta Nagar")
        self.assertEqual(r3_fresh.json()["latitude"], "26.483057")
        self.assertEqual(r3_fresh.json()["longitude"], "80.288212")

    def test_reverse_geocode_geeta_nagar_avoids_false_armapur_suburb(self):
        from unittest.mock import Mock, patch
        from django.core.cache import cache

        cache.clear()
        c = Client(SERVER_NAME="127.0.0.1")

        noisy_resp = Mock()
        noisy_resp.ok = True
        noisy_resp.json.return_value = {
            "display_name": "Armapur Estate, Kanpur, Uttar Pradesh, India",
            "address": {
                "suburb": "Armapur",
                "city_district": "Armapur Estate",
                "city": "Kanpur",
                "state": "Uttar Pradesh",
            },
        }
        with patch("requests.get", return_value=noisy_resp):
            res = c.get("/api/location/reverse-geocode/?lat=26.483057&lng=80.288212&fresh=1")

        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertTrue(data["available"])
        self.assertEqual(data["address"]["locality"], "Geeta Nagar")
        self.assertNotIn("armapur", data["address"]["address_line"].lower())
        self.assertNotIn("armapur", data["address"]["display_name"].lower())
        self.assertEqual(data["address"]["pincode"], "")

    def test_saved_addresses_home_work_other_and_login_persistence(self):
        from rest_framework.authtoken.models import Token
        from rest_framework.test import APIClient

        web = Client(SERVER_NAME="127.0.0.1")
        web.force_login(self.customer)

        for lbl, addr in [
            ("Home", "12 Kakadeo Kanpur"),
            ("Work", "44 Civil Lines Kanpur"),
            ("Other", "7 Swaroop Nagar Kanpur"),
        ]:
            r = web.post(
                "/api/customer/addresses/",
                {
                    "label": lbl,
                    "full_name": "Loc Tester",
                    "phone": "9876543210",
                    "address_line": addr,
                    "city": "Kanpur",
                    "state": "Uttar Pradesh",
                    "pincode": "208025",
                    "latitude": "26.483057",
                    "longitude": "80.288212",
                },
                content_type="application/json",
            )
            self.assertEqual(r.status_code, 201)
            self.assertEqual(r.json()["address"]["label"], lbl)

        # Shared Saved Addresses readable via Mobile App DRF Token API
        token = Token.objects.create(user=self.customer)
        app_api = APIClient()
        app_api.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        list_res = app_api.get("/api/customer/addresses/")
        self.assertEqual(list_res.status_code, 200)
        labels = [item["label"] for item in list_res.json()["addresses"]]
        self.assertEqual(set(labels), {"Home", "Work", "Other"})

        work_id = next(a["id"] for a in list_res.json()["addresses"] if a["label"] == "Work")
        def_res = app_api.post(f"/api/customer/addresses/{work_id}/set-default/")
        self.assertEqual(def_res.status_code, 200)

        # Fresh login on website automatically restores default saved address
        fresh_web = Client(SERVER_NAME="127.0.0.1")
        login_res = fresh_web.post(
            reverse("login"),
            {"username": "loctester@tipsycart.in", "password": "StrongPass!123"},
            follow=True,
        )
        self.assertEqual(login_res.status_code, 200)
        self.assertEqual(fresh_web.session["tipsycart_delivery_location"]["address_id"], work_id)
        auth_home = fresh_web.get("/")
        self.assertContains(auth_home, "44 Civil Lines Kanpur, 208025")
        self.assertContains(auth_home, "tc-loc-label-pills")
        self.assertContains(auth_home, 'data-label="Home"')
        self.assertContains(auth_home, 'data-label="Work"')
        self.assertContains(auth_home, 'data-label="Other"')
        self.assertContains(auth_home, 'id="tc-loc-acc-label"')
        self.assertContains(auth_home, 'id="tc-loc-acc-default"')

        # Logout clears session location, and logging back in restores default Work address
        fresh_web.post(reverse("logout"))
        relogin_res = fresh_web.post(
            reverse("login"),
            {"username": "loctester@tipsycart.in", "password": "StrongPass!123"},
            follow=True,
        )
        self.assertEqual(relogin_res.status_code, 200)
        self.assertEqual(fresh_web.session["tipsycart_delivery_location"]["address_id"], work_id)
        self.assertContains(fresh_web.get("/"), "44 Civil Lines Kanpur, 208025")


class SameEmailCustomerDriverAuthTests(TestCase):
    def setUp(self):
        from django.core.cache import cache
        from delivery.models import DeliveryPartner

        cache.clear()
        self.User = get_user_model()
        self.driver_user = self.User.objects.create_user(
            username="driver_karan",
            email="karan@tipsycart.in",
            first_name="Karan Driver",
            password="DriverPass!1234",
        )
        self.partner = DeliveryPartner.objects.create(
            user=self.driver_user,
            full_name="Karan Driver",
            phone="9876501122",
            email="karan@tipsycart.in",
            vehicle_type="bike",
            is_active=True,
        )

    def test_customer_otp_preserves_driver_identity_and_opens_customer_dashboard(self):
        import json
        from unittest.mock import patch

        c = Client(SERVER_NAME="127.0.0.1")
        with patch("accounts.views.verify_otp_submission", return_value=(True, "Verified", {"otp_id": 1})):
            res = c.post(
                reverse("verify_otp"),
                data=json.dumps({
                    "email": "karan@tipsycart.in",
                    "otp": "123456",
                    "username": "Karan Shopper",
                    "purpose": "customer_login",
                }),
                content_type="application/json",
            )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["redirect_url"], "/dashboard/")

        self.driver_user.refresh_from_db()
        self.assertEqual(self.driver_user.username, "driver_karan")
        self.assertEqual(self.driver_user.first_name, "Karan Driver")
        self.assertEqual(self.User.objects.filter(email__iexact="karan@tipsycart.in").count(), 1)

        dash_res = c.get(reverse("dashboard"))
        self.assertEqual(dash_res.status_code, 200)
        self.assertContains(dash_res, "YOUR TIPSY CART ACCOUNT")
        self.assertContains(dash_res, "Switch to Driver Portal")

    def test_customer_dashboard_accessible_after_driver_login_and_portal_switch(self):
        c = Client(SERVER_NAME="127.0.0.1")

        # 1. Log into Driver Portal first
        drv_login = c.post(
            reverse("delivery:login"),
            {"username": "driver_karan", "password": "DriverPass!1234"},
            follow=True,
        )
        self.assertEqual(drv_login.status_code, 200)
        self.assertEqual(c.session.get("tc_active_portal"), "driver")

        # 2. Visiting /login/ after Driver login offers switching without trapping in Driver Dashboard
        cust_login_page = c.get(reverse("login"))
        self.assertEqual(cust_login_page.status_code, 200)
        self.assertContains(cust_login_page, "Continue to Customer Dashboard")

        # 3. Switching to Customer Dashboard opens Customer Dashboard & storefront controls
        switch_cust = c.get(reverse("login") + "?switch=customer", follow=True)
        self.assertEqual(switch_cust.status_code, 200)
        self.assertContains(switch_cust, "YOUR TIPSY CART ACCOUNT")
        self.assertEqual(c.session.get("tc_active_portal"), "customer")

        home_res = c.get("/")
        self.assertEqual(home_res.status_code, 200)
        self.assertContains(home_res, "nav-location-btn")
        self.assertContains(home_res, "nav-wishlist-link")

        # 4. Switching back to Driver Portal works seamlessly
        switch_drv = c.post(reverse("switch_portal"), {"target": "driver"}, follow=True)
        self.assertEqual(switch_drv.status_code, 200)
        self.assertEqual(c.session.get("tc_active_portal"), "driver")
