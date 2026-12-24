from contextlib import ExitStack
from decimal import Decimal
import io
import json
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

from delivery.models import OrderStatusHistory
from orders.models import Order
from products.models import (
    Category,
    Product,
    ProductColourImage,
    ProductImage,
    ProductVariantImage,
    Subcategory,
)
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

    def test_staff_category_toggle_catalog_search_admin_parity_and_approval_queue(self):
        def _png(fname):
            buf = io.BytesIO()
            Image.new("RGB", (24, 24), color=(165, 22, 85)).save(buf, format="PNG")
            return SimpleUploadedFile(fname, buf.getvalue(), content_type="image/png")

        # 1. Staff without can_create_categories is blocked with 403
        no_cat_staff = self._create_staff("pm_nocat", "product_manager")
        self.assertFalse(no_cat_staff.can_create_categories)
        web = Client()
        web.post(reverse("staff_portal:login"), {"username": "pm_nocat", "password": "StaffPass!234"})
        self.assertEqual(web.get(reverse("staff_portal:category_add")).status_code, 403)
        self.assertEqual(web.get(reverse("staff_portal:subcategory_add")).status_code, 403)

        # Homepage logo & live catalog search work (View Only lookup on existing catalog)
        dash_html = web.get(reverse("staff_portal:dashboard")).content.decode()
        self.assertIn("tipsycart-logo.png", dash_html)
        search_resp = web.get(reverse("staff_portal:catalog_search_api"), {"q": "Rice"})
        self.assertEqual(search_resp.status_code, 200)
        self.assertIn("Staff Test Rice 5kg", [p["name"] for p in search_resp.json()["products"]])
        detail_resp = web.get(reverse("staff_portal:catalog_detail", args=[self.product.id]))
        self.assertEqual(detail_resp.status_code, 200)
        self.assertContains(detail_resp, "View Only")
        self.assertNotContains(detail_resp, "Delete Product")

        # 2. Staff WITH can_create_categories can submit Category + Subcategory -> hidden until Admin approves
        cat_staff = self._create_staff(
            "pm_withcat",
            "custom",
            can_view_products=True,
            can_add_products=True,
            can_edit_products=True,
            can_create_categories=True,
        )
        web2 = Client()
        web2.post(reverse("staff_portal:login"), {"username": "pm_withcat", "password": "StaffPass!234"})

        with tempfile.TemporaryDirectory() as tmp_media:
            temp_storage = FileSystemStorage(location=tmp_media)
            with ExitStack() as stack:
                for cls in (Category, Subcategory, Product, ProductImage, ProductColourImage, ProductVariantImage):
                    stack.enter_context(mock.patch.object(cls._meta.get_field("image"), "storage", temp_storage))
                c_resp = web2.post(
                    reverse("staff_portal:category_add"),
                    {"name": "Organic HoneyHub", "description": "Pure natural honey", "image": _png("cat.png")},
                )
                self.assertEqual(c_resp.status_code, 302)
                pending_cat = Category.objects.get(name="Organic HoneyHub")
                self.assertEqual(pending_cat.approval_status, "pending")
                self.assertFalse(pending_cat.is_active)

                s_resp = web2.post(
                    reverse("staff_portal:subcategory_add"),
                    {"category": pending_cat.id, "name": "Wild Forest Honey", "description": "Raw jar"},
                )
                self.assertEqual(s_resp.status_code, 302)
                pending_sub = Subcategory.objects.get(name="Wild Forest Honey", category=pending_cat)
                self.assertEqual(pending_sub.approval_status, "pending")

                # Public storefront MUST hide pending Category & Subcategory
                pub = Client()
                self.assertNotContains(pub.get("/categories/"), "Organic HoneyHub")
                self.assertEqual(pub.get(f"/shop/?category={pending_cat.slug}").status_code, 200)
                self.assertNotContains(pub.get("/api/search/suggestions/?q=Honey"), "Organic HoneyHub")

                # 3. Full Admin-parity Variable Product submission (discount auto-calc + colours/sizes/variants + multi-images)
                colours_payload = json.dumps([{"client_key": "c1", "name": "Amber Gold", "color_code": "#D97706"}])
                sizes_payload = json.dumps([{"client_key": "s1", "name": "500g"}])
                variants_payload = json.dumps([{
                    "client_key": "v1",
                    "colour_key": "c1",
                    "size_key": "s1",
                    "variant_name": "Amber Gold / 500g",
                    "sku": "HNY-AMB-500",
                    "original_price": "500.00",
                    "discount_enabled": True,
                    "discount_type": "percentage",
                    "discount_value": "20.00",
                    "stock": 14,
                    "is_active": True,
                }])
                add_resp = web2.post(
                    reverse("staff_portal:product_add"),
                    {
                        "name": "Kashmiri Forest Honey",
                        "brand": "PureValley",
                        "category_ref": pending_cat.id,
                        "subcategory_ref": pending_sub.id,
                        "product_type": "variable",
                        "variant_display_style": "both",
                        "original_price": "500.00",
                        "discount_enabled": "1",
                        "discount_type": "percentage",
                        "discount_value": "20",
                        "stock": "14",
                        "is_available": "1",
                        "image": _png("prod_main.png"),
                        "bulk_gallery_images": [_png("gal_1.png"), _png("gal_2.png")],
                        "tc_colours_json": colours_payload,
                        "tc_sizes_json": sizes_payload,
                        "tc_variants_json": variants_payload,
                        "colour_files_c1": [_png("col_1.png")],
                        "variant_files_v1": [_png("var_1.png"), _png("var_2.png")],
                    },
                )
                self.assertEqual(add_resp.status_code, 302)
                prod = Product.objects.get(name="Kashmiri Forest Honey")
                self.assertEqual(prod.approval_status, "pending")
                self.assertEqual(prod.price, Decimal("400.00"))
                self.assertEqual(prod.gallery_images.count(), 2)
                self.assertEqual(prod.colours.count(), 1)
                self.assertEqual(prod.colours.first().images.count(), 1)
                self.assertEqual(prod.variants.count(), 1)
                var_obj = prod.variants.first()
                self.assertEqual(var_obj.price, Decimal("400.00"))
                self.assertEqual(var_obj.images.count(), 2)

                # 4. Visual Admin Approval Queue shows category/subcategory counts, all images, and approves together
                admin_client = Client()
                admin_client.force_login(self.admin_user)
                aq_resp = admin_client.get(reverse("admin_approval_queue"))
                self.assertEqual(aq_resp.status_code, 200)
                self.assertContains(aq_resp, "Organic HoneyHub")
                self.assertContains(aq_resp, "Wild Forest Honey")
                self.assertContains(aq_resp, "Kashmiri Forest Honey")

                approve_resp = admin_client.post(
                    reverse("admin_approval_queue"),
                    {"action": "approve_product", "item_id": prod.id, "approve_taxonomy": "1"},
                )
                self.assertEqual(approve_resp.status_code, 302)

                pending_cat.refresh_from_db()
                pending_sub.refresh_from_db()
                prod.refresh_from_db()
                self.assertEqual(pending_cat.approval_status, "approved")
                self.assertEqual(pending_sub.approval_status, "approved")
                self.assertEqual(prod.approval_status, "approved")
                self.assertTrue(prod.is_active)
                self.assertContains(pub.get("/categories/"), "Organic HoneyHub")
                self.assertEqual(pub.get(f"/product/{prod.id}/").status_code, 200)

                # 5. Editing an already-approved store product by Staff puts it back to Pending Approval
                re_edit = web2.post(
                    reverse("staff_portal:product_edit", args=[prod.id]),
                    {
                        "name": "Kashmiri Forest Honey Updated",
                        "category_ref": pending_cat.id,
                        "subcategory_ref": pending_sub.id,
                        "product_type": "variable",
                        "original_price": "520.00",
                        "price": "410.00",
                        "stock": "14",
                        "is_available": "1",
                    },
                )
                self.assertEqual(re_edit.status_code, 302)
                prod.refresh_from_db()
                self.assertEqual(prod.approval_status, "pending")
                self.assertFalse(prod.is_active)
                self.assertEqual(pub.get(f"/product/{prod.id}/").status_code, 404)

                # 6. Staff cannot edit Vendor-owned products (strictly view-only in Staff portal)
                vnd_user = User.objects.create_user(username="vnd_own_chk", password="VendorPass!234")
                vnd_shop = Shop.objects.create(name="OwnChk Shop", city="Kanpur")
                vnd_prof = VendorProfile.objects.create(user=vnd_user, shop=vnd_shop, full_name="Owner", phone="9000112233")
                vnd_prod = Product.objects.create(
                    name="Vendor Private Pickle",
                    category=pending_cat.name,
                    category_ref=pending_cat,
                    price=Decimal("120.00"),
                    original_price=Decimal("120.00"),
                    stock=5,
                    vendor=vnd_prof,
                    approval_status="approved",
                    is_active=True,
                )
                self.assertEqual(web2.get(reverse("staff_portal:product_edit", args=[vnd_prod.id])).status_code, 403)

                # 7. Inline API category create gated by can_create_categories
                self.assertEqual(
                    web.post(reverse("staff_portal:category_create_api"), {"name": "Blocked Inline Cat"}).status_code,
                    403,
                )
                ok_inline = web2.post(reverse("staff_portal:category_create_api"), {"name": "Staff Inline Herbs"})
                self.assertEqual(ok_inline.status_code, 201)
                self.assertEqual(ok_inline.json()["category"]["approval_status"], "pending")
                self.assertContains(web2.get(reverse("staff_portal:category_add")), "Staff Inline Herbs")

    def test_staff_catalog_search_page_variable_deferred_price_and_excel_zip_import(self):
        import io
        import zipfile
        import openpyxl

        cat = Category.objects.create(name="Pantry Basics", slug="pantry-basics", is_active=True, approval_status="approved")
        sub = Subcategory.objects.create(category=cat, name="Pulses", slug="pulses", is_active=True, approval_status="approved")
        staff_user = User.objects.create_user(username="staff_imp_user", password="StrongPass!123")
        StaffProfile.objects.create(
            user=staff_user,
            full_name="Import Staff",
            phone="9876500112",
            role="product_manager",
            is_active=True,
            can_add_products=True,
            can_view_products=False,
            can_manage_inventory=False,
            can_create_categories=False,
        )
        web = Client()
        web.force_login(staff_user)

        # 1. Variable product with deferred base price & variant stock
        resp = web.post(
            reverse("staff_portal:product_add"),
            {
                "name": "Organic Toor Dal",
                "product_number": "DAL-901",
                "category_ref": str(cat.id),
                "subcategory_ref": str(sub.id),
                "product_type": "variable",
                "stock": "0",
                "is_available": "1",
                "tc_colours_json": json.dumps([]),
                "tc_sizes_json": json.dumps([{"client_key": "s1", "name": "500g", "display_order": 1, "is_active": True}]),
                "tc_variants_json": json.dumps([
                    {"client_key": "v1", "size_key": "s1", "original_price": "120.00", "price": "99.00", "stock": 15, "sku": "DAL-500", "is_active": True}
                ]),
            },
        )
        self.assertEqual(resp.status_code, 302)
        dal = Product.objects.get(name="Organic Toor Dal")
        self.assertEqual(dal.price, Decimal("99.00"))
        self.assertTrue(dal.is_available)
        self.assertEqual(dal.approval_status, "pending")
        self.assertFalse(dal.is_active)

        # 2. Catalog search page works even when can_view_products=False
        search_page = web.get(reverse("staff_portal:catalog_search_page") + "?q=DAL-901")
        self.assertEqual(search_page.status_code, 200)
        self.assertContains(search_page, "Organic Toor Dal")
        self.assertContains(search_page, "Pantry Basics")
        self.assertContains(search_page, "Pulses")

        # 3. Sample Excel download & Excel upload -> preview -> confirm (pending approval)
        sample_resp = web.get(reverse("staff_portal:product_sample_excel"))
        self.assertEqual(sample_resp.status_code, 200)
        self.assertIn("spreadsheetml", sample_resp["Content-Type"])

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(["Name", "SKU", "Category", "Subcategory", "MRP", "Selling Price", "Stock", "Product Type"])
        ws.append(["Imported Moong Dal", "MOONG-101", "Pantry Basics", "Pulses", 150, 130, 20, "simple"])
        xlsx_buf = io.BytesIO()
        wb.save(xlsx_buf)
        xlsx_buf.seek(0)
        xlsx_buf.name = "staff_products.xlsx"

        prev_resp = web.post(reverse("staff_portal:product_import_excel"), {"excel_file": xlsx_buf})
        self.assertEqual(prev_resp.status_code, 200)
        self.assertContains(prev_resp, "Imported Moong Dal")
        token = prev_resp.context["token"]
        conf_resp = web.post(reverse("staff_portal:product_import_excel_confirm"), {"token": token})
        self.assertEqual(conf_resp.status_code, 302)

        imp_prod = Product.objects.get(name="Imported Moong Dal")
        self.assertEqual(imp_prod.approval_status, "pending")
        self.assertFalse(imp_prod.is_active)
        self.assertEqual(imp_prod.submitted_by_id, staff_user.id)

        # 4. Bulk ZIP Import endpoint renders cleanly
        zip_get = web.get(reverse("staff_portal:product_import_zip"))
        self.assertEqual(zip_get.status_code, 200)


class MultiPickerQueueAndShiftTests(TestCase):
    """Tests for multi-picker claim locking, shift availability, auto-assignment, and responsive login UI."""

    def setUp(self):
        cache.clear()
        self.picker1_user = User.objects.create_user(username="picker_one", password="PickerPass!123")
        self.picker1 = StaffProfile.objects.create(
            user=self.picker1_user,
            full_name="Ankit Picker",
            phone="9876501111",
            role="packer",
            is_active=True,
            can_pack_orders=True,
        )
        self.picker2_user = User.objects.create_user(username="picker_two", password="PickerPass!123")
        self.picker2 = StaffProfile.objects.create(
            user=self.picker2_user,
            full_name="Sonia Picker",
            phone="9876502222",
            role="packer",
            is_active=True,
            can_pack_orders=True,
        )
        self.order = Order.objects.create(
            full_name="Karan Mehta",
            phone="9876001122",
            address="21 Mall Road, Kanpur",
            city="Kanpur",
            state="Uttar Pradesh",
            pincode="208001",
            total_amount=Decimal("240.00"),
            payment_method="COD",
            status="Pending",
        )

    def tearDown(self):
        cache.clear()

    def test_staff_login_renders_real_tipsycart_logo(self):
        res = self.client.get(reverse("staff_portal:login"))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "tipsycart-logo.png")

    def test_multi_picker_claim_lock_release_and_packed_pin(self):
        p1_c = Client()
        p1_c.force_login(self.picker1_user)
        p2_c = Client()
        p2_c.force_login(self.picker2_user)

        # Picker 1 claims order -> transitions to Processing & locks
        res1 = p1_c.post(reverse("staff_portal:packing_claim", args=[self.order.id]))
        self.assertEqual(res1.status_code, 302)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, "Processing")

        # Picker 2 cannot steal claimed order
        p2_c.post(reverse("staff_portal:packing_claim", args=[self.order.id]))
        q2 = p2_c.get(reverse("staff_portal:packing_queue"))
        self.assertContains(q2, "Packing by Ankit Picker")

        # Picker 1 releases -> Picker 2 claims and marks Packed
        p1_c.post(reverse("staff_portal:packing_release", args=[self.order.id]))
        p2_c.post(reverse("staff_portal:packing_claim", args=[self.order.id]))
        p2_c.post(reverse("staff_portal:packing_status", args=[self.order.id]), {"status": "Packed"})
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, "Packed")
        packed_page = p2_c.get(reverse("staff_portal:packing_queue"))
        self.assertContains(packed_page, "Pickup PIN:")

    def test_auto_assign_free_picker_prefers_available_picker(self):
        from orders.models import PortalNotification
        from staff_portal.services import auto_assign_free_picker, set_picker_shift_status

        set_picker_shift_status(self.picker1, "busy")
        set_picker_shift_status(self.picker2, "available")

        assigned = auto_assign_free_picker(self.order)
        self.assertIsNotNone(assigned)
        self.assertEqual(assigned.pk, self.picker2.pk)
        self.assertTrue(
            PortalNotification.objects.filter(
                recipient=self.picker2_user,
                role="staff",
                event_type="staff_packing_assigned",
                order=self.order,
            ).exists()
        )
