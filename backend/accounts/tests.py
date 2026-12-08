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

        # Delivery Partner A assigned sees address + directions; unassigned Partner B gets 404
        DeliveryAssignment.objects.create(order=order, partner=self.driver_a, status="Assigned")
        drv_a = Client()
        drv_a.force_login(self.driver_user_a)
        det_a = drv_a.get(f"/delivery/orders/{order.id}/")
        self.assertEqual(det_a.status_code, 200)
        self.assertContains(det_a, "Open Delivery Directions")
        self.assertContains(det_a, "26.472500")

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
