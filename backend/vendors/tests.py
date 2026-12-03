from decimal import Decimal
import io
import tempfile
from unittest import mock

from django.contrib.admin.sites import AdminSite
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.storage import FileSystemStorage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.urls import reverse
from PIL import Image
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from orders.models import Order, OrderItem
from products.admin import ProductAdmin
from products.models import Category, Product
from vendors.admin import VendorProfileAdmin, VendorProfileAdminForm
from vendors.models import Shop, VendorProfile

User = get_user_model()


def _make_png_file(name="sample.png"):
    buf = io.BytesIO()
    img = Image.new("RGB", (20, 20), color=(220, 40, 100))
    img.save(buf, format="PNG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/png")


class VendorPortalAndOwnershipTests(TestCase):
    def setUp(self):
        cache.clear()
        self.admin_user = User.objects.create_superuser(
            username="vendor_admin",
            email="vendor_admin@tipsycart.in",
            password="AdminPass!234",
        )
        self.category, _ = Category.objects.get_or_create(
            slug="groceries-vendor-test",
            defaults={"name": "Groceries Vendor Test", "is_active": True},
        )
        self.shop_a = Shop.objects.create(name="Kanpur Fresh Mart", city="Kanpur", pincode="208001")
        self.shop_b = Shop.objects.create(name="Gomti Daily Bazaar", city="Kanpur", pincode="208002")

        self.vendor_a = self._create_vendor("vendor_alpha", self.shop_a, can_publish=False)
        self.vendor_b = self._create_vendor("vendor_beta", self.shop_b, can_publish=False)

    def tearDown(self):
        cache.clear()

    def _create_vendor(self, username, shop, can_publish=False):
        form = VendorProfileAdminForm(
            data={
                "username": username,
                "password": "VendorPass!234",
                "full_name": f"{username} Owner",
                "phone": "9876500011",
                "email": f"{username}@tipsycart.in",
                "shop": shop.id,
                "status": "active",
                "can_publish_directly": can_publish,
            }
        )
        self.assertTrue(form.is_valid(), form.errors)
        return form.save()

    def test_admin_creates_vendor_never_is_staff_or_superuser(self):
        self.vendor_a.user.refresh_from_db()
        self.assertFalse(self.vendor_a.user.is_staff)
        self.assertFalse(self.vendor_a.user.is_superuser)
        self.assertTrue(self.vendor_a.is_account_active)

        web = Client()
        web.force_login(self.vendor_a.user)
        self.assertNotEqual(web.get("/admin/", follow=False).status_code, 200)
        self.assertIn(web.get("/staff/dashboard/", follow=False).status_code, (302, 403))

    def test_vendor_suspension_and_deactivation_revoke_access_and_tokens(self):
        token = Token.objects.create(user=self.vendor_a.user)
        api = APIClient()
        api.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        self.assertEqual(api.get("/api/vendor/me/").status_code, 200)

        vendor_admin = VendorProfileAdmin(VendorProfile, AdminSite())
        req = self.client.get("/admin/").wsgi_request
        req.user = self.admin_user
        self.vendor_a.status = "suspended"
        vendor_admin.save_model(req, self.vendor_a, form=None, change=True)

        self.assertFalse(Token.objects.filter(user=self.vendor_a.user).exists())
        self.assertIn(api.get("/api/vendor/me/").status_code, (401, 403))

        web = Client()
        login_resp = web.post(
            reverse("vendors:login"),
            {"username": "vendor_alpha", "password": "VendorPass!234"},
        )
        self.assertIn(login_resp.status_code, (401, 403))

    def test_vendor_product_defaults_to_pending_hidden_until_admin_approves(self):
        api = APIClient()
        tok = api.post(
            "/api/vendor/login/",
            {"username": "vendor_alpha", "password": "VendorPass!234"},
            format="json",
        ).json()["token"]
        api.credentials(HTTP_AUTHORIZATION=f"Token {tok}")

        # Forge vendor/approval_status/is_active in request payload; server must ignore them
        create_resp = api.post(
            "/api/vendor/products/",
            {
                "name": "Pending Vendor Honey 500g",
                "category": self.category.id,
                "price": "249.00",
                "original_price": "299.00",
                "stock": 12,
                "image_url": "https://res.cloudinary.com/demo/image/upload/sample.jpg",
                "vendor": self.vendor_b.id,
                "vendor_id": self.vendor_b.id,
                "approval_status": "approved",
                "is_active": True,
            },
            format="json",
        )
        self.assertEqual(create_resp.status_code, 201)
        product = Product.objects.get(name="Pending Vendor Honey 500g")
        self.assertEqual(product.vendor, self.vendor_a)
        self.assertEqual(product.approval_status, "pending")
        self.assertFalse(product.is_active)

        # Hidden from storefront, search, detail, sitemap, API, and cart
        public_client = Client()
        self.assertNotContains(public_client.get("/"), product.name)
        self.assertNotContains(public_client.get("/shop/"), product.name)
        self.assertNotContains(public_client.get("/search/?q=Honey"), product.name)
        self.assertEqual(public_client.get(f"/product/{product.id}/").status_code, 404)
        self.assertNotContains(public_client.get("/sitemap.xml"), f"/product/{product.id}/")
        orders_api = public_client.get("/orders/products/").json()
        self.assertNotIn(product.id, [p["id"] for p in orders_api.get("products", [])])

        # Admin approves via bulk action -> immediately visible on storefront & detail page
        p_admin = ProductAdmin(Product, AdminSite())
        req = self.client.get("/admin/").wsgi_request
        req.user = self.admin_user
        from django.contrib.messages.storage.fallback import FallbackStorage
        req.session = {}
        req._messages = FallbackStorage(req)
        p_admin.approve_vendor_products(req, Product.objects.filter(pk=product.id))

        product.refresh_from_db()
        self.assertEqual(product.approval_status, "approved")
        self.assertTrue(product.is_active)
        self.assertEqual(public_client.get(f"/product/{product.id}/").status_code, 200)

        # Admin rejects -> hidden again
        p_admin.reject_vendor_products(req, Product.objects.filter(pk=product.id))
        product.refresh_from_db()
        self.assertEqual(product.approval_status, "rejected")
        self.assertFalse(product.is_active)
        self.assertEqual(public_client.get(f"/product/{product.id}/").status_code, 404)

    def test_trusted_vendor_can_publish_directly(self):
        trusted = self._create_vendor("vendor_trusted", self.shop_a, can_publish=True)
        web = Client()
        web.post(reverse("vendors:login"), {"username": "vendor_trusted", "password": "VendorPass!234"})

        with tempfile.TemporaryDirectory() as tmpdir:
            temp_storage = FileSystemStorage(location=tmpdir)
            with mock.patch.object(Product._meta.get_field("image"), "storage", temp_storage):
                resp = web.post(
                    reverse("vendors:product_add"),
                    {
                        "name": "Trusted Vendor Desi Ghee",
                        "category_id": self.category.id,
                        "price": "590.00",
                        "original_price": "650.00",
                        "stock": "10",
                        "image": _make_png_file(),
                    },
                )
        self.assertEqual(resp.status_code, 302)
        p = Product.objects.get(name="Trusted Vendor Desi Ghee")
        self.assertEqual(p.approval_status, "approved")
        self.assertTrue(p.is_active)
        self.assertEqual(Client().get(f"/product/{p.id}/").status_code, 200)

    def test_vendor_idor_ownership_and_image_validation(self):
        prod_b = Product.objects.create(
            name="Vendor Beta Exclusive Item",
            category=self.category.name,
            category_ref=self.category,
            price=Decimal("180.00"),
            original_price=Decimal("200.00"),
            stock=5,
            vendor=self.vendor_b,
            approval_status="approved",
            is_active=True,
            image_url="https://res.cloudinary.com/demo/image/upload/sample.jpg",
        )

        # Vendor A cannot view or edit Vendor B product via Web or API
        web = Client()
        web.post(reverse("vendors:login"), {"username": "vendor_alpha", "password": "VendorPass!234"})
        self.assertNotContains(web.get(reverse("vendors:products")), prod_b.name)
        self.assertEqual(web.get(reverse("vendors:product_edit", args=[prod_b.id])).status_code, 404)
        self.assertEqual(
            web.post(
                reverse("vendors:product_edit", args=[prod_b.id]),
                {"name": "Hacked", "category": self.category.id, "price": "1", "stock": "1"},
            ).status_code,
            404,
        )

        api = APIClient()
        tok = api.post(
            "/api/vendor/login/",
            {"username": "vendor_alpha", "password": "VendorPass!234"},
            format="json",
        ).json()["token"]
        api.credentials(HTTP_AUTHORIZATION=f"Token {tok}")
        self.assertEqual(api.get(f"/api/vendor/products/{prod_b.id}/").status_code, 404)
        self.assertEqual(
            api.patch(f"/api/vendor/products/{prod_b.id}/", {"price": "1.00"}, format="json").status_code,
            404,
        )
        prod_b.refresh_from_db()
        self.assertEqual(prod_b.price, Decimal("180.00"))

        # Invalid image file extension rejected
        bad_file = SimpleUploadedFile("payload.exe", b"MZ...", content_type="application/octet-stream")
        bad_upload = api.post(
            "/api/vendor/products/",
            {
                "name": "Bad Upload Item",
                "category": self.category.id,
                "price": "120.00",
                "stock": 5,
                "image": bad_file,
            },
            format="multipart",
        )
        self.assertEqual(bad_upload.status_code, 400)

    def test_vendor_orders_isolation_and_privacy_minimization(self):
        item_a = Product.objects.create(
            name="Vendor A Tea Pack",
            category=self.category.name,
            category_ref=self.category,
            price=Decimal("100.00"),
            original_price=Decimal("100.00"),
            stock=10,
            vendor=self.vendor_a,
            approval_status="approved",
            is_active=True,
        )
        item_b = Product.objects.create(
            name="Vendor B Coffee Jar",
            category=self.category.name,
            category_ref=self.category,
            price=Decimal("250.00"),
            original_price=Decimal("250.00"),
            stock=10,
            vendor=self.vendor_b,
            approval_status="approved",
            is_active=True,
        )
        mixed_order = Order.objects.create(
            full_name="Priya Sharma",
            phone="9998887776",
            address="Flat 404 Secret Street Address Kanpur",
            city="Kanpur",
            state="Uttar Pradesh",
            pincode="208012",
            total_amount=Decimal("600.00"),
            payment_method="COD",
            status="Confirmed",
        )
        OrderItem.objects.create(order=mixed_order, product=item_a, product_name=item_a.name, price=Decimal("100.00"), quantity=2)
        OrderItem.objects.create(order=mixed_order, product=item_b, product_name=item_b.name, price=Decimal("250.00"), quantity=1)

        api = APIClient()
        tok = api.post(
            "/api/vendor/login/",
            {"username": "vendor_alpha", "password": "VendorPass!234"},
            format="json",
        ).json()["token"]
        api.credentials(HTTP_AUTHORIZATION=f"Token {tok}")

        orders_data = api.get("/api/vendor/orders/").json()
        self.assertEqual(len(orders_data["orders"]), 1)
        row = orders_data["orders"][0]
        self.assertEqual(row["customer_first_name"], "Priya")
        self.assertEqual(row["city"], "Kanpur")
        self.assertEqual(row["pincode"], "208012")
        self.assertEqual(row["vendor_subtotal"], "200.00")
        self.assertEqual(len(row["items"]), 1)
        self.assertEqual(row["items"][0]["product_name"], "Vendor A Tea Pack")
        # Sensitive PII and Vendor B data must never leak
        raw = str(orders_data)
        self.assertNotIn("9998887776", raw)
        self.assertNotIn("Flat 404 Secret Street Address Kanpur", raw)
        self.assertNotIn("Vendor B Coffee Jar", raw)

    def test_vendor_login_rate_limit_and_csrf_logout(self):
        cache.clear()
        api = APIClient()
        for _ in range(5):
            r = api.post("/api/vendor/login/", {"username": "bad_vnd", "password": "wrong"}, format="json")
            self.assertEqual(r.status_code, 401)
        self.assertEqual(
            api.post("/api/vendor/login/", {"username": "bad_vnd", "password": "wrong"}, format="json").status_code,
            429,
        )

        cache.clear()
        web = Client()
        web.post(reverse("vendors:login"), {"username": "vendor_alpha", "password": "VendorPass!234"})
        self.assertEqual(web.get(reverse("vendors:dashboard")).status_code, 200)
        self.assertEqual(web.get(reverse("vendors:logout")).status_code, 405)
        web.post(reverse("vendors:logout"))
        self.assertEqual(web.get(reverse("vendors:dashboard"), follow=False).status_code, 302)

    def test_vendor_food_compliance_requires_admin_review_and_invite_flow(self):
        from accounts.services.portal_auth import create_portal_invitation_token

        # Trusted vendor submitting compliance-sensitive food item still enters Pending Approval
        trusted = self._create_vendor("trusted_food_vnd", self.shop_a, can_publish=True)
        api = APIClient()
        tok = api.post(
            "/api/vendor/login/",
            {"username": "trusted_food_vnd", "password": "VendorPass!234"},
            format="json",
        ).json()["token"]
        api.credentials(HTTP_AUTHORIZATION=f"Token {tok}")

        food_resp = api.post(
            "/api/vendor/products/",
            {
                "name": "Trusted Vendor Organic Atta 5kg",
                "category_id": self.category.id,
                "pack_size": "5 kg",
                "price": "260.00",
                "original_price": "290.00",
                "stock": 15,
                "is_food_item": True,
                "dietary_preference": "veg",
                "ingredients": "Whole wheat",
                "fssai_license_number": "10012011000168",
            },
            format="json",
        )
        self.assertEqual(food_resp.status_code, 201)
        self.assertEqual(food_resp.json()["product"]["approval_status"], "pending")
        self.assertFalse(food_resp.json()["product"]["is_active"])

        # Invite onboarding flow for Vendor (without setting initial password)
        inv_form = VendorProfileAdminForm(
            data={
                "username": "invited_vendor_user",
                "full_name": "Invited Vendor Owner",
                "phone": "9800001122",
                "email": "invited_vendor@tipsycart.in",
                "shop": self.shop_a.id,
                "status": "active",
                "send_invitation_email": True,
            }
        )
        self.assertTrue(inv_form.is_valid(), inv_form.errors)
        inv_vendor = inv_form.save()
        token = create_portal_invitation_token("vendor", inv_vendor)
        setup_url = reverse("vendors:setup_password", kwargs={"token": token})

        self.assertEqual(self.client.get(setup_url).status_code, 200)
        post_resp = self.client.post(
            setup_url,
            {"password": "StrongVendor!2026", "confirm_password": "StrongVendor!2026"},
        )
        self.assertEqual(post_resp.status_code, 302)
        self.assertEqual(self.client.get(setup_url).status_code, 400)

        cache.clear()
        web = Client()
        web.post(reverse("vendors:login"), {"username": "invited_vendor_user", "password": "StrongVendor!2026"})
        self.assertEqual(web.get(reverse("vendors:dashboard")).status_code, 200)
