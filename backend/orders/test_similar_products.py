from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import Client, TestCase
from django.urls import reverse
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from products.models import Category, Product, Subcategory

User = get_user_model()


class SimilarProductsAPITests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = Client(SERVER_NAME="127.0.0.1")

        self.cat_beverages = Category.objects.create(
            name="Sim Beverages",
            slug="sim-beverages",
            is_active=True,
            approval_status="approved",
        )
        self.cat_groceries = Category.objects.create(
            name="Sim Groceries",
            slug="sim-groceries",
            is_active=True,
            approval_status="approved",
        )
        self.cat_personal = Category.objects.create(
            name="Sim Personal Care",
            slug="sim-personal-care",
            is_active=True,
            approval_status="approved",
        )
        self.cat_household = Category.objects.create(
            name="Sim Household",
            slug="sim-household",
            is_active=True,
            approval_status="approved",
        )

        self.sub_juices = Subcategory.objects.create(
            category=self.cat_beverages,
            name="Sim Juices",
            slug="sim-juices",
            is_active=True,
            approval_status="approved",
        )
        self.sub_tea = Subcategory.objects.create(
            category=self.cat_beverages,
            name="Sim Tea & Coffee",
            slug="sim-tea-coffee",
            is_active=True,
            approval_status="approved",
        )

        self.target_bev = Product.objects.create(
            name="Real Mango Juice 1L",
            brand="Real",
            category=self.cat_beverages.name,
            category_ref=self.cat_beverages,
            subcategory=self.sub_juices.name,
            subcategory_ref=self.sub_juices,
            price=Decimal("110.00"),
            original_price=Decimal("130.00"),
            stock=15,
            is_active=True,
            is_available=True,
            approval_status="approved",
        )
        self.same_sub_bev = Product.objects.create(
            name="Real Mixed Fruit Juice 1L",
            brand="Real",
            category=self.cat_beverages.name,
            category_ref=self.cat_beverages,
            subcategory=self.sub_juices.name,
            subcategory_ref=self.sub_juices,
            price=Decimal("115.00"),
            original_price=Decimal("140.00"),
            stock=12,
            is_active=True,
            is_available=True,
            approval_status="approved",
        )
        self.same_cat_diff_sub_bev = Product.objects.create(
            name="Real Green Tea 25 Bags",
            brand="Real",
            category=self.cat_beverages.name,
            category_ref=self.cat_beverages,
            subcategory=self.sub_tea.name,
            subcategory_ref=self.sub_tea,
            price=Decimal("160.00"),
            original_price=Decimal("180.00"),
            stock=8,
            is_active=True,
            is_available=True,
            approval_status="approved",
        )
        self.hidden_bev = Product.objects.create(
            name="Unapproved Beverage",
            brand="Real",
            category=self.cat_beverages.name,
            category_ref=self.cat_beverages,
            subcategory=self.sub_juices.name,
            subcategory_ref=self.sub_juices,
            price=Decimal("90.00"),
            stock=10,
            is_active=True,
            is_available=True,
            approval_status="pending",
        )

        # Groceries, Personal Care, and Household categories
        self.groc_1 = Product.objects.create(
            name="Basmati Rice 5kg",
            brand="IndiaGate",
            category=self.cat_groceries.name,
            category_ref=self.cat_groceries,
            price=Decimal("450.00"),
            stock=10,
            is_active=True,
            is_available=True,
            approval_status="approved",
        )
        self.groc_2 = Product.objects.create(
            name="Brown Rice 1kg",
            brand="IndiaGate",
            category=self.cat_groceries.name,
            category_ref=self.cat_groceries,
            price=Decimal("140.00"),
            stock=6,
            is_active=True,
            is_available=True,
            approval_status="approved",
        )
        self.pers_1 = Product.objects.create(
            name="Aloe Face Wash",
            brand="HerbGlow",
            category=self.cat_personal.name,
            category_ref=self.cat_personal,
            price=Decimal("199.00"),
            stock=9,
            is_active=True,
            is_available=True,
            approval_status="approved",
        )
        self.pers_2 = Product.objects.create(
            name="Vitamin C Serum",
            brand="HerbGlow",
            category=self.cat_personal.name,
            category_ref=self.cat_personal,
            price=Decimal("349.00"),
            stock=5,
            is_active=True,
            is_available=True,
            approval_status="approved",
        )
        self.house_1 = Product.objects.create(
            name="Floor Cleaner Lemon",
            brand="SparkleHome",
            category=self.cat_household.name,
            category_ref=self.cat_household,
            price=Decimal("185.00"),
            stock=14,
            is_active=True,
            is_available=True,
            approval_status="approved",
        )
        self.house_2 = Product.objects.create(
            name="Dishwash Gel Refill",
            brand="SparkleHome",
            category=self.cat_household.name,
            category_ref=self.cat_household,
            price=Decimal("155.00"),
            stock=11,
            is_active=True,
            is_available=True,
            approval_status="approved",
        )

    def test_similar_products_prioritizes_subcategory_excludes_self_and_unapproved(self):
        url = reverse("orders:product_similar_api", args=[self.target_bev.id])
        res = self.client.get(url)
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertTrue(data["success"])
        self.assertEqual(data["product_id"], self.target_bev.id)

        returned_ids = [item["id"] for item in data["products"]]
        self.assertNotIn(self.target_bev.id, returned_ids)
        self.assertNotIn(self.hidden_bev.id, returned_ids)
        self.assertEqual(returned_ids[0], self.same_sub_bev.id)
        self.assertIn(self.same_cat_diff_sub_bev.id, returned_ids)

        first = data["products"][0]
        self.assertEqual(first["name"], "Real Mixed Fruit Juice 1L")
        self.assertEqual(first["price"], "115.00")
        self.assertEqual(first["original_price"], "140.00")
        self.assertGreater(first["discount_percentage"], 0)
        self.assertTrue(first["is_available"])
        self.assertIn("image_url", first)
        self.assertIn("product_number", first)
        self.assertIn("barcode", first)
        self.assertIn("food_info", first)

    def test_similar_products_works_across_groceries_personal_care_and_household(self):
        pairs = [
            (self.groc_1.id, self.groc_2.id),
            (self.pers_1.id, self.pers_2.id),
            (self.house_1.id, self.house_2.id),
        ]
        for target_id, expected_sim_id in pairs:
            res = self.client.get(reverse("orders:product_similar_api", args=[target_id]))
            self.assertEqual(res.status_code, 200)
            ids = [p["id"] for p in res.json()["products"]]
            self.assertNotIn(target_id, ids)
            self.assertIn(expected_sim_id, ids)

    def test_similar_products_returns_404_for_missing_or_unapproved_product(self):
        res_404 = self.client.get(reverse("orders:product_similar_api", args=[999999]))
        self.assertEqual(res_404.status_code, 404)
        self.assertFalse(res_404.json()["success"])

        res_pending = self.client.get(reverse("orders:product_similar_api", args=[self.hidden_bev.id]))
        self.assertEqual(res_pending.status_code, 404)

    def test_similar_products_accepts_expo_token_header_and_limit_param(self):
        user = User.objects.create_user(
            username="sim_token_user",
            email="sim_token@tipsycart.in",
            password="StrongPass!123",
        )
        token = Token.objects.create(user=user)
        api = APIClient()
        api.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

        url = f"{reverse('orders:product_similar_api', args=[self.target_bev.id])}?limit=1"
        self.assertEqual(
            reverse("orders:product_similar_api", args=[self.target_bev.id]),
            f"/orders/api/products/{self.target_bev.id}/similar/",
        )
        res = api.get(url)
        self.assertEqual(res.status_code, 200)
        payload = res.json()
        self.assertTrue(payload["success"])
        self.assertEqual(payload["total"], 1)
        self.assertEqual(len(payload["products"]), 1)
        self.assertNotEqual(payload["products"][0]["id"], self.target_bev.id)
