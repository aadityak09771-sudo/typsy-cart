import json
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from accounts.models import EmailOTP
from delivery.models import DeliveryPartner

User = get_user_model()

TEST_REVIEW_EMAIL = "playreview-test@tipsycart.in"
TEST_REVIEW_OTP = "739204"


@override_settings(
    PLAY_REVIEW_ENABLED=True,
    PLAY_REVIEW_EMAIL=TEST_REVIEW_EMAIL,
    PLAY_REVIEW_OTP=TEST_REVIEW_OTP,
    OTP_MAX_ATTEMPTS=5,
)
class GooglePlayReviewerOTPTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = Client(SERVER_NAME="127.0.0.1")
        self.api_client = APIClient()

    def tearDown(self):
        cache.clear()

    @patch("accounts.services.otp_service.send_otp_email")
    def test_reviewer_email_and_reusable_otp_succeed_repeatedly_without_sending_email(self, mock_send):
        # Step 1: Send OTP succeeds cleanly without calling Resend or exposing OTP
        send_resp = self.api_client.post(
            reverse("api_send_otp"),
            {"email": "  PlayReview-Test@TipsyCart.in  "},
            format="json",
        )
        self.assertEqual(send_resp.status_code, 200)
        send_data = send_resp.json()
        self.assertTrue(send_data["success"])
        self.assertFalse(mock_send.called)
        self.assertNotIn(TEST_REVIEW_OTP, send_resp.content.decode("utf-8"))

        # Step 2: Verify OTP via mobile API creates dedicated non-privileged customer account & token
        with self.assertLogs("accounts.services.otp_service", level="INFO") as logs:
            verify_resp = self.api_client.post(
                reverse("api_verify_otp"),
                {"email": TEST_REVIEW_EMAIL, "otp": TEST_REVIEW_OTP},
                format="json",
            )
        self.assertEqual(verify_resp.status_code, 200)
        verify_data = verify_resp.json()
        self.assertTrue(verify_data["success"])
        self.assertTrue(verify_data["token"])
        self.assertEqual(verify_data["user"]["email"], TEST_REVIEW_EMAIL)
        self.assertNotIn(TEST_REVIEW_OTP, verify_resp.content.decode("utf-8"))
        self.assertFalse(any(TEST_REVIEW_OTP in entry for entry in logs.output))

        reviewer = User.objects.get(email=TEST_REVIEW_EMAIL)
        self.assertFalse(reviewer.is_staff)
        self.assertFalse(reviewer.is_superuser)
        self.assertFalse(reviewer.has_usable_password())

        # Step 3: Reusable OTP works on a second login too
        verify_again = self.api_client.post(
            reverse("api_verify_otp"),
            {"email": TEST_REVIEW_EMAIL, "otp": TEST_REVIEW_OTP},
            format="json",
        )
        self.assertEqual(verify_again.status_code, 200)
        self.assertEqual(verify_again.json()["token"], verify_data["token"])

        # Website OTP endpoint also works cleanly for the reviewer
        web_verify = self.client.post(
            reverse("verify_otp"),
            data=json.dumps({"email": TEST_REVIEW_EMAIL, "otp": TEST_REVIEW_OTP, "purpose": "customer_login"}),
            content_type="application/json",
        )
        self.assertEqual(web_verify.status_code, 200)
        self.assertTrue(web_verify.json()["success"])

    def test_reviewer_wrong_otp_fails_and_triggers_rate_limit(self):
        for idx in range(4):
            resp = self.api_client.post(
                reverse("api_verify_otp"),
                {"email": TEST_REVIEW_EMAIL, "otp": "000000"},
                format="json",
            )
            self.assertEqual(resp.status_code, 400, f"Attempt {idx + 1} expected 400")

        # 5th failed attempt reaches max_attempts lockout (429)
        locked_resp = self.api_client.post(
            reverse("api_verify_otp"),
            {"email": TEST_REVIEW_EMAIL, "otp": "000000"},
            format="json",
        )
        self.assertEqual(locked_resp.status_code, 429)

        # Even correct OTP is rejected while locked out
        blocked_ok = self.api_client.post(
            reverse("api_verify_otp"),
            {"email": TEST_REVIEW_EMAIL, "otp": TEST_REVIEW_OTP},
            format="json",
        )
        self.assertEqual(blocked_ok.status_code, 429)

    @patch("accounts.services.otp_service.send_otp_email")
    def test_other_email_cannot_use_reviewer_otp(self, mock_send):
        mock_send.return_value = (True, "msg-other-1")
        other_email = "normal.shopper@tipsycart.in"

        self.api_client.post(reverse("api_send_otp"), {"email": other_email}, format="json")
        resp = self.api_client.post(
            reverse("api_verify_otp"),
            {"email": other_email, "otp": TEST_REVIEW_OTP},
            format="json",
        )
        self.assertEqual(resp.status_code, 400)
        self.assertFalse(resp.json()["success"])

    @override_settings(PLAY_REVIEW_ENABLED=False)
    @patch("accounts.services.otp_service.send_otp_email")
    def test_disabled_reviewer_flag_rejects_reusable_otp_bypass(self, mock_send):
        mock_send.return_value = (True, "msg-disabled-1")
        self.api_client.post(reverse("api_send_otp"), {"email": TEST_REVIEW_EMAIL}, format="json")
        # EmailOTP created normally with random 6-digit OTP; reviewer OTP must not succeed
        resp = self.api_client.post(
            reverse("api_verify_otp"),
            {"email": TEST_REVIEW_EMAIL, "otp": TEST_REVIEW_OTP},
            format="json",
        )
        self.assertEqual(resp.status_code, 400)

    @override_settings(PLAY_REVIEW_ENABLED=True, PLAY_REVIEW_EMAIL=TEST_REVIEW_EMAIL, PLAY_REVIEW_OTP="")
    @patch("accounts.services.otp_service.send_otp_email")
    def test_missing_reviewer_otp_config_disables_bypass(self, mock_send):
        mock_send.return_value = (True, "msg-empty-otp")
        resp = self.api_client.post(
            reverse("api_verify_otp"),
            {"email": TEST_REVIEW_EMAIL, "otp": TEST_REVIEW_OTP},
            format="json",
        )
        self.assertEqual(resp.status_code, 400)

    @patch("accounts.services.otp_service.send_otp_email")
    def test_normal_customer_otp_continues_working(self, mock_send):
        mock_send.return_value = (True, "msg-normal-1")
        normal_email = "regular.user@tipsycart.in"

        send_resp = self.api_client.post(
            reverse("api_send_otp"),
            {"email": normal_email},
            format="json",
        )
        self.assertEqual(send_resp.status_code, 200)
        self.assertTrue(mock_send.called)

        otp_record = EmailOTP.objects.filter(email=normal_email, is_used=False).first()
        self.assertIsNotNone(otp_record)
        otp_record.set_otp("654321")
        otp_record.save()

        verify_resp = self.api_client.post(
            reverse("api_verify_otp"),
            {"email": normal_email, "otp": "654321"},
            format="json",
        )
        self.assertEqual(verify_resp.status_code, 200)
        self.assertTrue(verify_resp.json()["success"])
        self.assertTrue(verify_resp.json()["token"])

        # Standard OTP remains one-time use
        replay_resp = self.api_client.post(
            reverse("api_verify_otp"),
            {"email": normal_email, "otp": "654321"},
            format="json",
        )
        self.assertEqual(replay_resp.status_code, 400)

    def test_privileged_or_driver_email_and_non_customer_purposes_cannot_use_bypass(self):
        driver_user = User.objects.create_user(
            username="driver_rev_check",
            email=TEST_REVIEW_EMAIL,
            password="StrongPassword!123",
        )
        DeliveryPartner.objects.create(
            user=driver_user,
            full_name="Driver Guard",
            phone="9876543210",
            email=TEST_REVIEW_EMAIL,
            is_active=True,
        )
        send_resp = self.api_client.post(
            reverse("api_send_otp"),
            {"email": TEST_REVIEW_EMAIL},
            format="json",
        )
        self.assertEqual(send_resp.status_code, 400)

        forgot_resp = self.client.post(
            reverse("verify_otp"),
            data=json.dumps({"email": TEST_REVIEW_EMAIL, "otp": TEST_REVIEW_OTP, "purpose": "forgot_password"}),
            content_type="application/json",
        )
        self.assertEqual(forgot_resp.status_code, 400)

    @override_settings(RAZORPAY_KEY_ID="rzp_test_dummy", RAZORPAY_KEY_SECRET="dummy_secret")
    def test_reviewer_account_cannot_initiate_real_razorpay_online_payment(self):
        verify_resp = self.api_client.post(
            reverse("api_verify_otp"),
            {"email": TEST_REVIEW_EMAIL, "otp": TEST_REVIEW_OTP},
            format="json",
        )
        self.assertEqual(verify_resp.status_code, 200)
        token_key = verify_resp.json()["token"]
        self.assertTrue(Token.objects.filter(key=token_key).exists())

        rp_client = APIClient()
        rp_client.credentials(HTTP_AUTHORIZATION=f"Token {token_key}")
        res = rp_client.post(reverse("orders:razorpay_create_order_api"), {}, format="json")
        self.assertEqual(res.status_code, 403)
        self.assertEqual(res.json()["code"], "review_account_payment_restricted")
