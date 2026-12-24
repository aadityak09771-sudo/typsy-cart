import json
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from products.models import Category, Product, ProductSize, ProductVariant

User = get_user_model()


class AdminInlineQuickEditTests(TestCase):
    def setUp(self):
        self.superuser = User.objects.create_superuser(
            username="admin_qe",
            email="admin_qe@tipsycart.in",
            password="StrongAdminPassword123!",
        )
        self.customer = User.objects.create_user(
            username="cust_qe",
            email="cust_qe@tipsycart.in",
            password="CustomerPassword123!",
        )
        self.unpriv_staff = User.objects.create_user(
            username="staff_no_perm",
            email="staff_no_perm@tipsycart.in",
            password="StaffPassword123!",
            is_staff=True,
        )
        self.category, _ = Category.objects.get_or_create(
            slug="groceries",
            defaults={
                "name": "Groceries",
                "is_active": True,
                "approval_status": "approved",
            },
        )
        self.simple_product = Product.objects.create(
            name="Quick Edit Simple Rice",
            category="Groceries",
            category_ref=self.category,
            original_price=Decimal("200.00"),
            price=Decimal("200.00"),
            stock=20,
            is_active=True,
            is_available=True,
            approval_status="approved",
        )
        self.var_product = Product.objects.create(
            name="Quick Edit Variable Juice",
            category="Groceries",
            category_ref=self.category,
            product_type="variable",
            original_price=Decimal("100.00"),
            price=Decimal("100.00"),
            stock=25,
            is_active=True,
            is_available=True,
            approval_status="approved",
        )
        self.size_500 = ProductSize.objects.create(product=self.var_product, name="500 ml", display_order=1)
        self.size_1l = ProductSize.objects.create(product=self.var_product, name="1 L", display_order=2)
        self.var_1 = ProductVariant.objects.create(
            product=self.var_product,
            size=self.size_500,
            original_price=Decimal("100.00"),
            price=Decimal("100.00"),
            stock=10,
            is_active=True,
        )
        self.var_2 = ProductVariant.objects.create(
            product=self.var_product,
            size=self.size_1l,
            original_price=Decimal("180.00"),
            price=Decimal("180.00"),
            stock=15,
            is_active=True,
        )

    def test_changelist_filters_search_export_add_and_edit_pages_work(self):
        self.client.force_login(self.superuser)

        changelist = self.client.get("/admin/products/product/")
        self.assertEqual(changelist.status_code, 200)
        html = changelist.content.decode("utf-8")
        self.assertIn("tc-qe-box", html)
        self.assertIn("Quick Edit Simple Rice", html)

        # Search & stock filter
        filtered = self.client.get("/admin/products/product/?q=Simple&stock_status=in_stock")
        self.assertEqual(filtered.status_code, 200)
        self.assertIn("Quick Edit Simple Rice", filtered.content.decode("utf-8"))

        # Excel export still works
        export_res = self.client.get("/admin/products/product/export-excel/")
        self.assertEqual(export_res.status_code, 200)

        # Add & individual Edit pages still work
        add_res = self.client.get("/admin/products/product/add/")
        self.assertEqual(add_res.status_code, 200)
        edit_res = self.client.get(f"/admin/products/product/{self.simple_product.pk}/change/")
        self.assertEqual(edit_res.status_code, 200)

    def test_simple_product_mrp_discount_and_stock_updates_and_frontend_sync(self):
        self.client.force_login(self.superuser)
        url = reverse("admin:products_product_quick_update", args=[self.simple_product.pk])

        # 1. Update MRP + 20% discount + stock 5 (LOW STOCK)
        res = self.client.post(
            url,
            data=json.dumps({
                "original_price": "250.00",
                "discount_value": "20",
                "discount_type": "percentage",
                "stock": "5",
            }),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertTrue(body["success"])
        self.assertEqual(Decimal(body["original_price"]), Decimal("250.00"))
        self.assertEqual(Decimal(body["price"]), Decimal("200.00"))
        self.assertEqual(body["stock"], 5)
        self.assertEqual(body["stock_status"], "LOW STOCK")

        self.simple_product.refresh_from_db()
        self.assertEqual(self.simple_product.original_price, Decimal("250.00"))
        self.assertEqual(self.simple_product.price, Decimal("200.00"))
        self.assertEqual(self.simple_product.stock, 5)
        self.assertTrue(self.simple_product.is_available)

        # 2. Fixed discount + increase stock to 30 (IN STOCK)
        res2 = self.client.post(
            url,
            data=json.dumps({
                "original_price": "300.00",
                "discount_value": "50",
                "discount_type": "fixed",
                "stock": "30",
            }),
            content_type="application/json",
        )
        self.assertEqual(res2.status_code, 200)
        self.assertEqual(Decimal(res2.json()["price"]), Decimal("250.00"))
        self.assertEqual(res2.json()["stock_status"], "IN STOCK")

        # Frontend reflects updated price & IN STOCK
        detail_html = self.client.get(f"/product/{self.simple_product.pk}/", HTTP_HOST="tipsycart.in").content.decode("utf-8")
        self.assertIn("250", detail_html)
        self.assertIn("IN STOCK", detail_html)

        # 2b. Direct selling_price edit auto-calculates discount
        res_sell = self.client.post(
            url,
            data=json.dumps({
                "original_price": "200.00",
                "selling_price": "150.00",
                "use_selling_price": True,
                "discount_value": "0",
                "discount_type": "percentage",
                "stock": "15",
            }),
            content_type="application/json",
        )
        self.assertEqual(res_sell.status_code, 200)
        self.assertEqual(Decimal(res_sell.json()["price"]), Decimal("150.00"))
        self.assertEqual(Decimal(res_sell.json()["discount_value"]), Decimal("25.00"))

        # 3. Set stock to 0 -> OUT OF STOCK & customer blocked from cart/ordering
        res0 = self.client.post(
            url,
            data=json.dumps({
                "original_price": "300.00",
                "discount_value": "0",
                "discount_type": "percentage",
                "stock": "0",
            }),
            content_type="application/json",
        )
        self.assertEqual(res0.status_code, 200)
        self.assertEqual(res0.json()["stock_status"], "OUT OF STOCK")
        self.assertFalse(res0.json()["is_available"])

        self.client.force_login(self.customer)
        cart_res = self.client.post(
            "/orders/cart/add/",
            data=json.dumps({"product_id": self.simple_product.pk, "quantity": 1}),
            content_type="application/json",
        )
        self.assertEqual(cart_res.status_code, 400)

    def test_variable_product_updates_only_selected_variant(self):
        self.client.force_login(self.superuser)
        url = reverse("admin:products_product_quick_update", args=[self.var_product.pk])

        res = self.client.post(
            url,
            data=json.dumps({
                "variant_id": self.var_1.pk,
                "original_price": "120.00",
                "discount_value": "10",
                "discount_type": "percentage",
                "stock": "4",
            }),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(Decimal(body["price"]), Decimal("108.00"))
        self.assertEqual(body["stock"], 4)
        self.assertEqual(body["parent_stock"], 19)  # 4 + 15 (var_2 untouched)

        self.var_1.refresh_from_db()
        self.var_2.refresh_from_db()
        self.var_product.refresh_from_db()
        self.assertEqual(self.var_1.stock, 4)
        self.assertEqual(self.var_1.price, Decimal("108.00"))
        self.assertEqual(self.var_2.stock, 15)
        self.assertEqual(self.var_2.price, Decimal("180.00"))
        self.assertEqual(self.var_product.stock, 19)

    def test_invalid_inputs_and_unauthorized_access_blocked(self):
        url = reverse("admin:products_product_quick_update", args=[self.simple_product.pk])

        # Unauthenticated
        unauth = self.client.post(url, data="{}", content_type="application/json")
        self.assertEqual(unauth.status_code, 302)

        # Regular customer
        self.client.force_login(self.customer)
        cust_res = self.client.post(url, data="{}", content_type="application/json")
        self.assertEqual(cust_res.status_code, 302)

        # Staff without change_product permission
        self.client.force_login(self.unpriv_staff)
        staff_res = self.client.post(
            url,
            data=json.dumps({"original_price": "100", "discount_value": "0", "stock": "5"}),
            content_type="application/json",
        )
        self.assertEqual(staff_res.status_code, 403)

        # Invalid values as superuser
        self.client.force_login(self.superuser)
        for bad_payload in (
            {"original_price": "-10", "discount_value": "0", "stock": "5"},
            {"original_price": "0", "discount_value": "0", "stock": "5"},
            {"original_price": "100", "discount_value": "0", "stock": "-1"},
            {"original_price": "100", "discount_value": "100", "discount_type": "percentage", "stock": "5"},
            {"original_price": "100", "discount_value": "100", "discount_type": "fixed", "stock": "5"},
        ):
            bad_res = self.client.post(url, data=json.dumps(bad_payload), content_type="application/json")
            self.assertEqual(bad_res.status_code, 400)

    def test_changelist_renders_active_quick_edit_script_and_styles(self):
        self.client.force_login(self.superuser)
        res = self.client.get(reverse("admin:products_product_changelist"))
        self.assertEqual(res.status_code, 200)
        html = res.content.decode("utf-8")
        self.assertIn("tc-qe-box", html)
        self.assertIn("tc-qe-save", html)
        self.assertIn("/quick-update/", html)
        self.assertIn("parent_stock", html)

    def test_quick_update_six_seven_zero_reflects_on_storefront_and_preserves_fixed_discount(self):
        self.client.force_login(self.superuser)
        url = reverse("admin:products_product_quick_update", args=[self.simple_product.pk])

        for qty in ("6", "7"):
            res = self.client.post(
                url,
                data=json.dumps({
                    "original_price": "300.00",
                    "discount_value": "20",
                    "discount_type": "fixed",
                    "stock": qty,
                }),
                content_type="application/json",
            )
            self.assertEqual(res.status_code, 200)
            data = res.json()
            self.assertEqual(data["stock"], int(qty))
            self.assertEqual(data["discount_type"], "fixed")
            self.assertEqual(Decimal(data["price"]), Decimal("280.00"))
            self.assertEqual(data["stock_status"], "LOW STOCK")
            self.simple_product.refresh_from_db()
            self.assertEqual(self.simple_product.stock, int(qty))
            self.assertTrue(self.simple_product.is_available)

            detail_res = self.client.get(reverse("product_detail", args=[self.simple_product.pk]), HTTP_HOST="tipsycart.in")
            self.assertEqual(detail_res.status_code, 200)
            detail_html = detail_res.content.decode("utf-8")
            self.assertIn("280", detail_html)
            self.assertIn(f"IN STOCK ({qty} available)", detail_html)
            self.assertNotIn('class="tc-stock-indicator out-of-stock"', detail_html)

        # Updating stock to 0 shows Out of Stock on product detail and disables availability
        res0 = self.client.post(
            url,
            data=json.dumps({
                "original_price": "300.00",
                "discount_value": "20",
                "discount_type": "fixed",
                "stock": "0",
            }),
            content_type="application/json",
        )
        self.assertEqual(res0.status_code, 200)
        self.assertEqual(res0.json()["stock"], 0)
        self.assertEqual(res0.json()["stock_status"], "OUT OF STOCK")
        self.simple_product.refresh_from_db()
        self.assertEqual(self.simple_product.stock, 0)
        self.assertFalse(self.simple_product.is_available)

        detail0_html = self.client.get(reverse("product_detail", args=[self.simple_product.pk]), HTTP_HOST="tipsycart.in").content.decode("utf-8")
        self.assertIn("OUT OF STOCK", detail0_html)

        # Variable product also preserves fixed discount and syncs parent prices
        var_url = reverse("admin:products_product_quick_update", args=[self.var_product.pk])
        vres = self.client.post(
            var_url,
            data=json.dumps({
                "variant_id": self.var_1.pk,
                "original_price": "150.00",
                "discount_value": "30",
                "discount_type": "fixed",
                "stock": "6",
            }),
            content_type="application/json",
        )
        self.assertEqual(vres.status_code, 200)
        self.var_1.refresh_from_db()
        self.var_product.refresh_from_db()
        self.assertEqual(self.var_1.stock, 6)
        self.assertEqual(self.var_1.discount_type, "fixed")
        self.assertEqual(self.var_1.price, Decimal("120.00"))
        self.assertEqual(self.var_product.price, Decimal("120.00"))
        self.assertEqual(self.var_product.original_price, Decimal("150.00"))

        # PostgreSQL compatibility: locked variant lookup must clear Meta ordering so no LEFT OUTER JOIN is emitted
        from products.models import ProductVariant
        locked_sql = str(
            ProductVariant.objects.order_by().select_for_update().filter(pk=self.var_1.pk, is_active=True).query
        )
        self.assertNotIn("OUTER JOIN", locked_sql.upper())
