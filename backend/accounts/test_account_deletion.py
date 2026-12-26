import json
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from datetime import timedelta
from rest_framework.authtoken.models import Token

from accounts.models import (
    AccountDeletionRequest,
    CustomerAddress,
    EmailOTP,
    PushDevice,
    WishlistItem,
)
from delivery.models import DeliveryPartner
from orders.models import (
    Cart,
    CartItem,
    Order,
    OrderBuildingPhotoUpload,
    OrderItem,
    PortalNotification,
    RazorpayPaymentIntent,
)
from products.models import Category, Product

User = get_user_model()


class AccountDeletionWorkflowTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = Client(SERVER_NAME="127.0.0.1")
        self.category, _ = Category.objects.get_or_create(
            slug="del-test-groceries",
            defaults={"name": "Deletion Test Groceries", "is_active": True, "approval_status": "approved"},
        )
        self.product = Product.objects.create(
            name="Deletion Test Rice 1kg",
            category="Deletion Test Groceries",
            category_ref=self.category,
            price=Decimal("85.00"),
            original_price=Decimal("100.00"),
            stock=25,
            is_active=True,
            is_available=True,
            approval_status="approved",
        )
        self.customer_email = "delete.me.customer@example.com"
        self.customer_phone = "9876501234"
        self.customer = User.objects.create_user(
            username=self.customer_email,
            email=self.customer_email,
            first_name="Aarav",
            last_name="Verma",
        )
        self.customer.set_unusable_password()
        self.customer.save()

        self.address = CustomerAddress.objects.create(
            user=self.customer,
            label="home",
            full_name="Aarav Verma",
            phone=self.customer_phone,
            house_flat_number="117/426",
            floor_number="1st Floor",
            building_street="Geeta Nagar",
            area_locality="Geeta Nagar",
            address_line="117/426 Geeta Nagar, Kanpur",
            city="Kanpur",
            state="Uttar Pradesh",
            pincode="208025",
            landmark="Near Chhapera Pulia",
            is_default=True,
        )
        self.wishlist = WishlistItem.objects.create(user=self.customer, product=self.product)
        self.push_device = PushDevice.objects.create(
            user=self.customer,
            expo_push_token="ExponentPushToken[delete-test-token-123]",
            platform="android",
        )
        self.cart = Cart.objects.create(user=self.customer)
        CartItem.objects.create(cart=self.cart, product=self.product, quantity=2)
        self.notification = PortalNotification.objects.create(
            recipient=self.customer,
            role="customer",
            event_type="order_status",
            event_key="del-test-notif-1",
            title="Order Delivered",
            message="Your order was delivered.",
        )
        self.auth_token = Token.objects.create(user=self.customer)

    def tearDown(self):
        cache.clear()

    def _create_delivered_order_and_intent(self):
        order = Order.objects.create(
            user=self.customer,
            full_name="Aarav Verma",
            phone=self.customer_phone,
            address_label="home",
            house_flat_number="117/426",
            floor_number="1st Floor",
            building_street="Geeta Nagar",
            area_locality="Geeta Nagar",
            delivery_instructions="Call on arrival",
            address="117/426 Geeta Nagar, Near Park, Kanpur",
            city="Kanpur",
            state="Uttar Pradesh",
            pincode="208025",
            item_total=Decimal("170.00"),
            delivery_fee=Decimal("0.00"),
            total_amount=Decimal("170.00"),
            payment_method="COD",
            status="Delivered",
        )
        OrderItem.objects.create(
            order=order,
            product=self.product,
            product_name=self.product.name,
            quantity=2,
            price=Decimal("85.00"),
        )
        intent = RazorpayPaymentIntent.objects.create(
            user=self.customer,
            razorpay_order_id="order_del_test_12345",
            amount_paise=17000,
            subtotal=Decimal("170.00"),
            status="paid",
            delivery_payload={"full_name": "Aarav Verma", "phone": self.customer_phone, "pincode": "208025"},
            expires_at=timezone.now() + timedelta(hours=1),
        )
        return order, intent

    def test_public_delete_account_page_footer_link_and_robots_txt(self):
        resp = self.client.get(reverse("delete_account"))
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode("utf-8")
        self.assertIn("Delete Your", html)
        self.assertIn("TipsyCart", html)
        self.assertIn("support@tipsycart.in", html)
        self.assertIn("tc-delete-request-form", html)
        self.assertIn("tc-delete-otp-form", html)
        self.assertIn("Data Deleted Immediately", html)
        self.assertIn("Data Retained &amp; Anonymized", html)
        self.assertIn("/privacy-policy/", html)

        for route in ("/", "/privacy-policy/", "/contact-us/"):
            page = self.client.get(route)
            self.assertEqual(page.status_code, 200)
            self.assertIn('href="/delete-account/"', page.content.decode("utf-8"))

        robots = self.client.get("/robots.txt")
        self.assertEqual(robots.status_code, 200)
        self.assertIn("Allow: /delete-account/", robots.content.decode("utf-8"))

    def test_unverified_and_mismatched_requests_never_delete_account(self):
        # Missing acknowledgement -> 400
        resp = self.client.post(
            reverse("delete_account_request_otp"),
            data=json.dumps({"email": self.customer_email, "phone": self.customer_phone, "acknowledged": False}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 400)
        self.assertTrue(User.objects.filter(pk=self.customer.pk).exists())

        # Phone mismatch -> 400
        resp = self.client.post(
            reverse("delete_account_request_otp"),
            data=json.dumps({"email": self.customer_email, "phone": "9999999999", "acknowledged": True}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 400)
        self.assertFalse(EmailOTP.objects.filter(email__iexact=self.customer_email, purpose="account_deletion").exists())
        self.assertTrue(User.objects.filter(pk=self.customer.pk).exists())

        # Direct verify call without OTP verification token -> 400
        resp = self.client.post(
            reverse("delete_account_verify"),
            data=json.dumps({"email": self.customer_email, "phone": self.customer_phone, "otp": "123456"}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 400)
        self.assertTrue(User.objects.filter(pk=self.customer.pk).exists())

    def test_active_order_and_privileged_or_reviewer_accounts_blocked(self):
        # Active in-progress order blocks deletion (409)
        active_order = Order.objects.create(
            user=self.customer,
            full_name="Aarav Verma",
            phone=self.customer_phone,
            address="117/426 Geeta Nagar, Kanpur",
            city="Kanpur",
            state="Uttar Pradesh",
            pincode="208025",
            item_total=Decimal("85.00"),
            delivery_fee=Decimal("0.00"),
            total_amount=Decimal("85.00"),
            payment_method="COD",
            status="Pending",
        )
        resp = self.client.post(
            reverse("delete_account_request_otp"),
            data=json.dumps({"email": self.customer_email, "phone": self.customer_phone, "acknowledged": True}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 409)
        self.assertTrue(User.objects.filter(pk=self.customer.pk).exists())
        active_order.delete()

        # Driver account cannot be self-deleted (403)
        driver_email = "driver.nodelete@example.com"
        driver_user = User.objects.create_user(username=driver_email, email=driver_email)
        DeliveryPartner.objects.create(user=driver_user, full_name="Driver Test", phone="9111122222")
        resp = self.client.post(
            reverse("delete_account_request_otp"),
            data=json.dumps({"email": driver_email, "phone": "9111122222", "acknowledged": True}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 403)
        self.assertTrue(User.objects.filter(pk=driver_user.pk).exists())

        # Play Reviewer account cannot be self-deleted when active (403)
        reviewer_email = "playreview-del@tipsycart.in"
        User.objects.create_user(username=reviewer_email, email=reviewer_email)
        with override_settings(PLAY_REVIEW_ENABLED=True, PLAY_REVIEW_EMAIL=reviewer_email, PLAY_REVIEW_OTP="445566"):
            resp = self.client.post(
                reverse("delete_account_request_otp"),
                data=json.dumps({"email": reviewer_email, "phone": "9000011111", "acknowledged": True}),
                content_type="application/json",
            )
            self.assertEqual(resp.status_code, 403)
            self.assertTrue(User.objects.filter(email=reviewer_email).exists())

    @patch("accounts.services.deletion_service.send_account_deletion_confirmation_email", return_value=True)
    @patch("accounts.services.otp_service.send_otp_email", return_value=(True, "sent"))
    def test_otp_verified_deletion_erases_pii_and_anonymizes_financial_records(self, mock_send_otp, mock_send_confirm):
        order, intent = self._create_delivered_order_and_intent()

        storage_key = "order_building_photos/test_delete_photo.jpg"
        saved_key = default_storage.save(storage_key, ContentFile(b"fake-jpg-bytes"))
        photo = OrderBuildingPhotoUpload.objects.create(
            user=self.customer,
            attached_order=order,
            upload_token="del-test-upload-token-1",
            file_path=saved_key,
            original_name="gate.jpg",
            content_type="image/jpeg",
            size_bytes=14,
            expires_at=timezone.now() + timedelta(days=7),
        )

        # Step 1: Request deletion OTP
        req_resp = self.client.post(
            reverse("delete_account_request_otp"),
            data=json.dumps({
                "email": self.customer_email,
                "phone": f"+91 {self.customer_phone}",
                "reason": "no_longer_needed",
                "acknowledged": True,
            }),
            content_type="application/json",
        )
        self.assertEqual(req_resp.status_code, 200)
        req_data = req_resp.json()
        self.assertTrue(req_data["success"])
        self.assertEqual(req_data["status"], "pending_verification")
        self.assertTrue(req_data["reference_code"].startswith("DEL-"))
        self.assertTrue(req_data["deletion_token"])
        self.assertTrue(mock_send_otp.called)

        otp_row = EmailOTP.objects.filter(email__iexact=self.customer_email, purpose="account_deletion").latest("created_at")
        self.assertTrue(otp_row.otp_hash.startswith("pbkdf2_sha256$"))
        sent_otp = mock_send_otp.call_args.kwargs.get("otp_code") or mock_send_otp.call_args.args[1]

        # Wrong OTP is rejected cleanly and keeps user intact
        bad_verify = self.client.post(
            reverse("delete_account_verify"),
            data=json.dumps({
                "email": self.customer_email,
                "phone": self.customer_phone,
                "otp": "000000" if sent_otp != "000000" else "999999",
                "deletion_token": req_data["deletion_token"],
            }),
            content_type="application/json",
        )
        self.assertEqual(bad_verify.status_code, 400)
        self.assertTrue(User.objects.filter(pk=self.customer.pk).exists())

        # Valid OTP confirms and executes permanent deletion
        good_verify = self.client.post(
            reverse("delete_account_verify"),
            data=json.dumps({
                "email": self.customer_email,
                "phone": self.customer_phone,
                "otp": sent_otp,
                "deletion_token": req_data["deletion_token"],
            }),
            content_type="application/json",
        )
        self.assertEqual(good_verify.status_code, 200)
        verify_data = good_verify.json()
        self.assertTrue(verify_data["success"])
        self.assertEqual(verify_data["status"], "completed")
        self.assertEqual(verify_data["reference_code"], req_data["reference_code"])
        self.assertTrue(mock_send_confirm.called)

        # Personal data completely erased
        self.assertFalse(User.objects.filter(pk=self.customer.pk).exists())
        self.assertFalse(CustomerAddress.objects.filter(pk=self.address.pk).exists())
        self.assertFalse(WishlistItem.objects.filter(pk=self.wishlist.pk).exists())
        self.assertFalse(PushDevice.objects.filter(pk=self.push_device.pk).exists())
        self.assertFalse(Cart.objects.filter(pk=self.cart.pk).exists())
        self.assertFalse(PortalNotification.objects.filter(pk=self.notification.pk).exists())
        self.assertFalse(EmailOTP.objects.filter(email__iexact=self.customer_email).exists())
        self.assertFalse(Token.objects.filter(key=self.auth_token.key).exists())
        self.assertFalse(OrderBuildingPhotoUpload.objects.filter(pk=photo.pk).exists())
        self.assertFalse(default_storage.exists(saved_key))

        # Financial & order records preserved and anonymized
        order.refresh_from_db()
        self.assertIsNone(order.user)
        self.assertEqual(order.full_name, "Deleted Customer")
        self.assertEqual(order.phone, "0000000000")
        self.assertEqual(order.address, "[Deleted / Anonymized]")
        self.assertEqual(order.total_amount, Decimal("170.00"))
        self.assertEqual(order.items.count(), 1)

        intent.refresh_from_db()
        self.assertIsNone(intent.user)
        self.assertEqual(intent.amount_paise, 17000)
        self.assertEqual(intent.delivery_payload, {"anonymized": True, "full_name": "Deleted Customer"})

        # Privacy-preserving audit trail stored without raw PII
        audit = AccountDeletionRequest.objects.get(reference_code=req_data["reference_code"])
        self.assertEqual(audit.status, "completed")
        self.assertEqual(audit.phone_last4, self.customer_phone[-4:])
        self.assertIsNotNone(audit.completed_at)
        self.assertNotIn(self.customer_email, audit.email_sha256)
        self.assertEqual(audit.summary["orders_anonymized"], 1)
