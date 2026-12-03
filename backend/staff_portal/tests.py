from decimal import Decimal

from django.contrib.admin.sites import AdminSite
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import Client, TestCase
from django.urls import reverse
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from delivery.models import OrderStatusHistory
from orders.models import Order
from products.models import Category, Product
from staff_portal.admin import StaffProfileAdmin, StaffProfileAdminForm
from staff_portal.models import StaffProfile
from vendors.models import Shop, VendorProfile

User = get_user_model()


class StaffPortalSecurityAndRoleTests(TestCase):
    def setUp(self):
        cache.clear()
        self.admin_user = User.objects.create_superuser(
            username="portal_admin",
            email="portal_admin@tipsycart.in",
            password="AdminPass!234",
        )
        self.category, _ = Category.objects.get_or_create(
            slug="groceries-staff-test",
            defaults={"name": "Groceries Staff Test", "is_active": True},
        )
        self.product = Product.objects.create(
            name="Staff Test Rice 5kg",
            category=self.category.name,
            category_ref=self.category,
            price=Decimal("320.00"),
            original_price=Decimal("350.00"),
            stock=25,
            is_active=True,
            is_available=True,
            approval_status="approved",
            image_url="https://res.cloudinary.com/demo/image/upload/sample.jpg",
        )
        self.customer = User.objects.create_user(
            username="cust_portal_test",
            email="cust@tipsycart.in",
            password="CustPass!234",
            first_name="Aarav",
            last_name="Verma",
        )
        self.order = Order.objects.create(
            user=self.customer,
            full_name="Aarav Verma",
            phone="9876543210",
            address="12 Civil Lines, Kanpur",
            city="Kanpur",
            state="Uttar Pradesh",
            pincode="208001",
            total_amount=Decimal("320.00"),
            payment_method="COD",
            status="Pending",
        )

    def tearDown(self):
        cache.clear()

    def _create_staff(self, username, role, **overrides):
        form = StaffProfileAdminForm(
            data={
                "username": username,
                "password": "StaffPass!234",
                "full_name": f"{username} Full",
                "email": f"{username}@tipsycart.in",
                "phone": "9988776655",
                "role": role,
                "is_active": True,
                **overrides,
            }
        )
        self.assertTrue(form.is_valid(), form.errors)
        return form.save()

    def test_admin_creates_staff_never_is_staff_or_superuser(self):
        staff = self._create_staff("pm_user", "product_manager")
        staff.user.refresh_from_db()
        self.assertFalse(staff.user.is_staff)
        self.assertFalse(staff.user.is_superuser)
        self.assertTrue(staff.can_view_products)
        self.assertTrue(staff.can_add_products)
        self.assertTrue(staff.can_edit_products)
        self.assertFalse(staff.can_view_orders)

        client = Client()
        client.force_login(staff.user)
        admin_resp = client.get("/admin/", follow=False)
        self.assertNotEqual(admin_resp.status_code, 200)
        self.assertIn(admin_resp.status_code, (302, 403))

    def test_staff_deactivation_revokes_token_and_session_access(self):
        staff = self._create_staff("deact_staff", "order_manager")
        token = Token.objects.create(user=staff.user)

        api = APIClient()
        api.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        self.assertEqual(api.get("/api/staff/me/").status_code, 200)

        staff_admin = StaffProfileAdmin(StaffProfile, AdminSite())
        req = self.client.get("/admin/").wsgi_request
        req.user = self.admin_user
        staff.is_active = False
        staff_admin.save_model(req, staff, form=None, change=True)

        self.assertFalse(Token.objects.filter(user=staff.user).exists())
        staff.user.refresh_from_db()
        self.assertFalse(staff.user.is_active)
        self.assertIn(api.get("/api/staff/me/").status_code, (401, 403))

    def test_product_manager_permissions_web_and_api(self):
        staff = self._create_staff("pm_web", "product_manager")

        web = Client()
        login_resp = web.post(
            reverse("staff_portal:login"),
            {"username": "pm_web", "password": "StaffPass!234"},
            follow=False,
        )
        self.assertEqual(login_resp.status_code, 302)
        self.assertEqual(web.get(reverse("staff_portal:products")).status_code, 200)
        self.assertEqual(web.get(reverse("staff_portal:orders")).status_code, 403)
        self.assertEqual(web.get(reverse("staff_portal:support")).status_code, 403)

        add_resp = web.post(
            reverse("staff_portal:product_add"),
            {
                "name": "Staff Created Pulses 1kg",
                "category_id": self.category.id,
                "price": "140.00",
                "original_price": "160.00",
                "stock": "15",
                "image_url": "https://res.cloudinary.com/demo/image/upload/sample.jpg",
            },
        )
        self.assertEqual(add_resp.status_code, 302)
        created = Product.objects.get(name="Staff Created Pulses 1kg")
        self.assertIsNone(created.vendor)
        self.assertEqual(created.submitted_by, staff.user)
        # New Staff submissions must enter Admin review workflow (not auto-published)
        self.assertEqual(created.approval_status, "pending")
        self.assertFalse(created.is_active)
        self.assertEqual(Client().get(f"/product/{created.id}/").status_code, 404)

        api = APIClient()
        tok = api.post(
            "/api/staff/login/",
            {"username": "pm_web", "password": "StaffPass!234"},
            format="json",
        ).json()["token"]
        api.credentials(HTTP_AUTHORIZATION=f"Token {tok}")
        self.assertEqual(api.get("/api/staff/products/").status_code, 200)
        self.assertEqual(api.get("/api/staff/orders/").status_code, 403)
        self.assertEqual(
            api.patch(
                f"/api/staff/orders/{self.order.id}/",
                {"status": "Confirmed"},
                format="json",
            ).status_code,
            403,
        )

    def test_order_manager_can_update_order_but_blocked_from_products(self):
        self._create_staff("om_user", "order_manager")
        web = Client()
        web.post(reverse("staff_portal:login"), {"username": "om_user", "password": "StaffPass!234"})

        self.assertEqual(web.get(reverse("staff_portal:orders")).status_code, 200)
        self.assertEqual(web.get(reverse("staff_portal:products")).status_code, 403)
        self.assertEqual(web.get(reverse("staff_portal:product_add")).status_code, 403)

        resp = web.post(
            reverse("staff_portal:order_status", args=[self.order.id]),
            {"status": "Confirmed"},
        )
        self.assertEqual(resp.status_code, 302)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, "Confirmed")
        self.assertTrue(OrderStatusHistory.objects.filter(order=self.order, new_status="Confirmed").exists())

    def test_inventory_manager_stock_only_restriction(self):
        self._create_staff("inv_user", "inventory_manager")
        api = APIClient()
        tok = api.post(
            "/api/staff/login/",
            {"username": "inv_user", "password": "StaffPass!234"},
            format="json",
        ).json()["token"]
        api.credentials(HTTP_AUTHORIZATION=f"Token {tok}")

        self.assertEqual(api.get("/api/staff/products/").status_code, 200)
        self.assertEqual(api.get("/api/staff/orders/").status_code, 403)
        self.assertEqual(
            api.post("/api/staff/products/", {"name": "Blocked", "price": "10"}, format="json").status_code,
            403,
        )

        # Updating stock works
        ok_resp = api.patch(
            f"/api/staff/products/{self.product.id}/",
            {"stock": 7, "is_available": True},
            format="json",
        )
        self.assertEqual(ok_resp.status_code, 200)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 7)

        # Attempting to change price or name is rejected with 403
        bad_resp = api.patch(
            f"/api/staff/products/{self.product.id}/",
            {"stock": 10, "price": "999.00"},
            format="json",
        )
        self.assertEqual(bad_resp.status_code, 403)
        self.product.refresh_from_db()
        self.assertEqual(self.product.price, Decimal("320.00"))

    def test_customer_support_is_read_only(self):
        self._create_staff("sup_user", "customer_support")
        web = Client()
        web.post(reverse("staff_portal:login"), {"username": "sup_user", "password": "StaffPass!234"})

        self.assertEqual(web.get(reverse("staff_portal:support")).status_code, 200)
        self.assertEqual(web.get(reverse("staff_portal:orders")).status_code, 200)
        self.assertEqual(web.get(reverse("staff_portal:products")).status_code, 403)
        self.assertEqual(
            web.post(
                reverse("staff_portal:order_status", args=[self.order.id]),
                {"status": "Confirmed"},
            ).status_code,
            403,
        )

    def test_cross_portal_isolation_and_login_rate_limiting(self):
        shop = Shop.objects.create(name="Kanpur Kirana", city="Kanpur")
        vendor_user = User.objects.create_user(username="vnd_only", password="VendorPass!234")
        VendorProfile.objects.create(user=vendor_user, shop=shop, full_name="Vendor Only", phone="9111222333")

        web = Client()
        # Customer and Vendor cannot log into /staff/login/
        cust_resp = web.post(reverse("staff_portal:login"), {"username": "cust_portal_test", "password": "CustPass!234"})
        self.assertEqual(cust_resp.status_code, 403)
        vnd_resp = web.post(reverse("staff_portal:login"), {"username": "vnd_only", "password": "VendorPass!234"})
        self.assertEqual(vnd_resp.status_code, 403)

        # Rate limit after 5 failed attempts returns 429
        cache.clear()
        api = APIClient()
        for _ in range(5):
            r = api.post("/api/staff/login/", {"username": "nobody", "password": "wrong"}, format="json")
            self.assertEqual(r.status_code, 401)
        locked = api.post("/api/staff/login/", {"username": "nobody", "password": "wrong"}, format="json")
        self.assertEqual(locked.status_code, 429)

    def test_csrf_enforced_and_post_logout(self):
        staff = self._create_staff("csrf_staff", "product_manager")
        csrf_client = Client(enforce_csrf_checks=True)
        # Missing CSRF token -> 403 on POST
        no_csrf = csrf_client.post(
            reverse("staff_portal:login"),
            {"username": "csrf_staff", "password": "StaffPass!234"},
        )
        self.assertEqual(no_csrf.status_code, 403)

        # Non-CSRF test client verifies POST logout clears session
        web = Client()
        web.post(reverse("staff_portal:login"), {"username": "csrf_staff", "password": "StaffPass!234"})
        self.assertEqual(web.get(reverse("staff_portal:dashboard")).status_code, 200)
        self.assertEqual(web.get(reverse("staff_portal:logout")).status_code, 405)
        out = web.post(reverse("staff_portal:logout"))
        self.assertEqual(out.status_code, 302)
        self.assertEqual(web.get(reverse("staff_portal:dashboard"), follow=False).status_code, 302)

    def test_admin_submission_review_api_and_authorization(self):
        staff = self._create_staff("pm_review", "product_manager")
        staff_tok = Token.objects.create(user=staff.user)

        s_api = APIClient()
        s_api.credentials(HTTP_AUTHORIZATION=f"Token {staff_tok.key}")
        sub_resp = s_api.post(
            "/api/staff/products/",
            {
                "name": "Staff Submitted Tea 500g",
                "category_id": self.category.id,
                "barcode": "8901234567890",
                "pack_size": "500 g",
                "price": "195.00",
                "original_price": "220.00",
                "stock": 20,
                "is_food_item": True,
                "dietary_preference": "veg",
                "fssai_license_number": "10012011000168",
            },
            format="json",
        )
        self.assertEqual(sub_resp.status_code, 201)
        pid = sub_resp.json()["product"]["id"]

        # Staff cannot approve/reject or view Admin submission review API
        self.assertEqual(s_api.get("/api/admin/product-submissions/").status_code, 403)
        self.assertEqual(s_api.post(f"/api/admin/product-submissions/{pid}/approve/").status_code, 403)

        # Admin can inspect, reject (reason required), and approve
        admin_tok = Token.objects.create(user=self.admin_user)
        a_api = APIClient()
        a_api.credentials(HTTP_AUTHORIZATION=f"Token {admin_tok.key}")

        list_resp = a_api.get("/api/admin/product-submissions/?approval_status=pending")
        self.assertEqual(list_resp.status_code, 200)
        self.assertIn(pid, [item["id"] for item in list_resp.json()["submissions"]])

        bad_reject = a_api.post(f"/api/admin/product-submissions/{pid}/reject/", {"rejection_reason": ""}, format="json")
        self.assertEqual(bad_reject.status_code, 400)

        ok_reject = a_api.post(
            f"/api/admin/product-submissions/{pid}/reject/",
            {"rejection_reason": "Please upload clearer pack photo."},
            format="json",
        )
        self.assertEqual(ok_reject.status_code, 200)
        self.assertEqual(Client().get(f"/product/{pid}/").status_code, 404)

        # Staff edits rejected item -> resets cleanly back to pending
        edit_resp = s_api.patch(
            f"/api/staff/products/{pid}/",
            {"image_url": "https://res.cloudinary.com/demo/image/upload/sample.jpg"},
            format="json",
        )
        self.assertEqual(edit_resp.status_code, 200)
        self.assertEqual(edit_resp.json()["product"]["approval_status"], "pending")

        # Admin approves -> becomes public
        ok_approve = a_api.post(f"/api/admin/product-submissions/{pid}/approve/")
        self.assertEqual(ok_approve.status_code, 200)
        self.assertEqual(Client().get(f"/product/{pid}/").status_code, 200)

    def test_staff_invitation_single_use_setup_and_session_termination(self):
        from accounts.services.portal_auth import create_portal_invitation_token
        form = StaffProfileAdminForm(
            data={
                "username": "invited_staff",
                "full_name": "Invited Staff",
                "email": "invited_staff@tipsycart.in",
                "role": "order_manager",
                "send_invitation_email": True,
                "is_active": True,
            }
        )
        self.assertTrue(form.is_valid(), form.errors)
        invited = form.save()
        self.assertFalse(invited.user.has_usable_password())

        token = create_portal_invitation_token("staff", invited)
        setup_url = reverse("staff_portal:setup_password", kwargs={"token": token})
        self.assertEqual(self.client.get(setup_url).status_code, 200)

        done = self.client.post(
            setup_url,
            {"password": "StrongStaff!2026", "confirm_password": "StrongStaff!2026"},
        )
        self.assertEqual(done.status_code, 302)
        # Single-use link cannot be reused
        self.assertEqual(self.client.get(setup_url).status_code, 400)

        # Active browser session is terminated upon Admin deactivation
        web = Client()
        web.post(reverse("staff_portal:login"), {"username": "invited_staff", "password": "StrongStaff!2026"})
        self.assertEqual(web.get(reverse("staff_portal:dashboard")).status_code, 200)

        staff_admin = StaffProfileAdmin(StaffProfile, AdminSite())
        req = self.client.get("/admin/").wsgi_request
        req.user = self.admin_user
        from django.contrib.messages.storage.fallback import FallbackStorage
        req.session = {}
        req._messages = FallbackStorage(req)
        staff_admin.deactivate_staff_accounts(req, StaffProfile.objects.filter(pk=invited.pk))

        self.assertEqual(web.get(reverse("staff_portal:dashboard"), follow=False).status_code, 302)
