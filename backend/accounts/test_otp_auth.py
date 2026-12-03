import json
from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase, Client
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from accounts.models import EmailOTP
from delivery.models import DeliveryPartner

User = get_user_model()


class EmailOTPAuthenticationTests(TestCase):

    def setUp(self):
        self.client = Client(SERVER_NAME="127.0.0.1")

        # 1. Active Customer
        self.customer = User.objects.create_user(
            username="Anya Sharma",
            email="anya@tipsycart.in",
            password="AnyaCustomerPass123!"
        )

        # 2. Active Delivery Partner
        self.driver_user = User.objects.create_user(
            username="priya_driver",
            email="priya@tipsycart.in",
            password="PriyaDriverPass123!"
        )
        self.delivery_partner = DeliveryPartner.objects.create(
            user=self.driver_user,
            full_name="Priya Singh",
            phone="9876501234",
            email="priya@tipsycart.in",
            vehicle_type="scooter",
            is_active=True
        )

        # 3. Inactive Delivery Partner
        self.inactive_driver_user = User.objects.create_user(
            username="inactive_driver",
            email="inactive_driver@tipsycart.in",
            password="InactiveDriverPass123!"
        )
        self.inactive_delivery_partner = DeliveryPartner.objects.create(
            user=self.inactive_driver_user,
            full_name="Inactive Driver",
            phone="9876509999",
            email="inactive_driver@tipsycart.in",
            vehicle_type="scooter",
            is_active=False
        )

        # 4. Superuser Admin (auto-created by post_migrate)
        self.admin_user, _ = User.objects.get_or_create(
            username="admin",
            defaults={
                "email": "admin@tipsycart.in",
                "is_staff": True,
                "is_superuser": True,
                "is_active": True,
            }
        )
        self.admin_user.set_password("AKASH1234")
        self.admin_user.save()

    # -------------------------------------------------------------
    # 1. Customer requests OTP & 2. Resend successfully sends email
    # -------------------------------------------------------------
    @patch("accounts.services.otp_service.send_otp_email")
    def test_01_customer_requests_otp_and_resend_sends_email(self, mock_send):
        mock_send.return_value = (True, "mock-resend-msg-id-1234")

        response = self.client.post(
            reverse("send_otp"),
            data=json.dumps({"email": "anya@tipsycart.in", "purpose": "customer_login"}),
            content_type="application/json"
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["success"])
        self.assertIn("6-digit verification code has been sent", data["message"])
        self.assertTrue(mock_send.called)

        # Check that OTP record was stored in DB
        otp_record = EmailOTP.objects.filter(email="anya@tipsycart.in", purpose="customer_login", is_used=False).first()
        self.assertIsNotNone(otp_record)
        # Ensure raw OTP is not stored plain-text in DB
        self.assertTrue(otp_record.otp_hash.startswith("pbkdf2_sha256$"))

    # -------------------------------------------------------------
    # 3. Customer enters correct OTP & 4. Logged in and redirected to dashboard
    # -------------------------------------------------------------
    @patch("accounts.services.otp_service.send_otp_email")
    def test_03_04_customer_enters_correct_otp_and_redirects(self, mock_send):
        mock_send.return_value = (True, "msg-id-123")

        # 1. Request OTP
        self.client.post(
            reverse("send_otp"),
            data=json.dumps({"email": "anya@tipsycart.in", "purpose": "customer_login"}),
            content_type="application/json"
        )
        otp_record = EmailOTP.objects.filter(email="anya@tipsycart.in", is_used=False).first()
        otp_record.set_otp("123456")
        otp_record.save()

        # 2. Verify OTP
        response = self.client.post(
            reverse("verify_otp"),
            data=json.dumps({"email": "anya@tipsycart.in", "otp": "123456", "purpose": "customer_login"}),
            content_type="application/json"
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["success"])
        self.assertEqual(data["redirect_url"], "/dashboard/")

        # 3. Check customer session is active
        dashboard_res = self.client.get(reverse("dashboard"))
        self.assertEqual(dashboard_res.status_code, 200)
        self.assertEqual(dashboard_res.context["user"], self.customer)

    # -------------------------------------------------------------
    # 5. Incorrect OTP is rejected
    # -------------------------------------------------------------
    @patch("accounts.services.otp_service.send_otp_email")
    def test_05_incorrect_otp_rejected(self, mock_send):
        mock_send.return_value = (True, "msg-id-123")

        self.client.post(
            reverse("send_otp"),
            data=json.dumps({"email": "anya@tipsycart.in", "purpose": "customer_login"}),
            content_type="application/json"
        )
        otp_record = EmailOTP.objects.filter(email="anya@tipsycart.in", is_used=False).first()
        otp_record.set_otp("888999")
        otp_record.save()

        # Submit wrong OTP
        response = self.client.post(
            reverse("verify_otp"),
            data=json.dumps({"email": "anya@tipsycart.in", "otp": "000000", "purpose": "customer_login"}),
            content_type="application/json"
        )
        self.assertEqual(response.status_code, 400)
        data = response.json()
        self.assertFalse(data["success"])
        self.assertIn("Invalid verification code", data["error"])

        # Check attempts counter incremented
        otp_record.refresh_from_db()
        self.assertEqual(otp_record.attempts, 1)

    # -------------------------------------------------------------
    # 6. Expired OTP is rejected
    # -------------------------------------------------------------
    def test_06_expired_otp_rejected(self):
        otp_record = EmailOTP.objects.create(
            email="anya@tipsycart.in",
            purpose="customer_login",
            expires_at=timezone.now() - timedelta(minutes=1),
            is_used=False
        )
        otp_record.set_otp("654321")
        otp_record.save()

        response = self.client.post(
            reverse("verify_otp"),
            data=json.dumps({"email": "anya@tipsycart.in", "otp": "654321", "purpose": "customer_login"}),
            content_type="application/json"
        )
        self.assertEqual(response.status_code, 400)
        data = response.json()
        self.assertFalse(data["success"])
        self.assertIn("expired", data["error"].lower())

    # -------------------------------------------------------------
    # 7. Reused OTP is rejected
    # -------------------------------------------------------------
    def test_07_reused_otp_rejected(self):
        otp_record = EmailOTP.objects.create(
            email="anya@tipsycart.in",
            purpose="customer_login",
            expires_at=timezone.now() + timedelta(minutes=5),
            is_used=True  # Already used
        )
        otp_record.set_otp("112233")
        otp_record.save()

        response = self.client.post(
            reverse("verify_otp"),
            data=json.dumps({"email": "anya@tipsycart.in", "otp": "112233", "purpose": "customer_login"}),
            content_type="application/json"
        )
        self.assertEqual(response.status_code, 400)
        data = response.json()
        self.assertFalse(data["success"])
        self.assertIn("No active verification code found", data["error"])

    # -------------------------------------------------------------
    # 8. Resend cooldown and attempt limits work
    # -------------------------------------------------------------
    @patch("accounts.services.otp_service.send_otp_email")
    def test_08_resend_cooldown_and_max_attempts(self, mock_send):
        mock_send.return_value = (True, "msg-id-123")

        # 8a. Send first OTP
        res1 = self.client.post(
            reverse("send_otp"),
            data=json.dumps({"email": "anya@tipsycart.in", "purpose": "customer_login"}),
            content_type="application/json"
        )
        self.assertEqual(res1.status_code, 200)

        # 8b. Attempt immediate second send -> Should trigger cooldown rejection
        res2 = self.client.post(
            reverse("send_otp"),
            data=json.dumps({"email": "anya@tipsycart.in", "purpose": "customer_login"}),
            content_type="application/json"
        )
        self.assertEqual(res2.status_code, 400)
        data2 = res2.json()
        self.assertFalse(data2["success"])
        self.assertIn("Please wait", data2["error"])

        # 8c. Test 5 failed attempts locks OTP
        otp_record = EmailOTP.objects.filter(email="anya@tipsycart.in", is_used=False).first()
        otp_record.set_otp("999999")
        otp_record.save()

        for i in range(1, 5):
            res = self.client.post(
                reverse("verify_otp"),
                data=json.dumps({"email": "anya@tipsycart.in", "otp": "000000", "purpose": "customer_login"}),
                content_type="application/json"
            )
            self.assertEqual(res.status_code, 400)

        # 5th failed attempt -> locks the OTP
        res5 = self.client.post(
            reverse("verify_otp"),
            data=json.dumps({"email": "anya@tipsycart.in", "otp": "000000", "purpose": "customer_login"}),
            content_type="application/json"
        )
        self.assertEqual(res5.status_code, 400)
        self.assertIn("Maximum attempts reached", res5.json()["error"])

        otp_record.refresh_from_db()
        self.assertTrue(otp_record.is_used)

    # -------------------------------------------------------------
    # 9. Customer cannot access Delivery Partner or Admin pages
    # -------------------------------------------------------------
    def test_09_customer_cannot_access_delivery_or_admin_pages(self):
        self.client.force_login(self.customer)

        # Try to access Delivery Dashboard
        driver_res = self.client.get(reverse("delivery:dashboard"))
        # Should be redirected to delivery login
        self.assertEqual(driver_res.status_code, 302)
        self.assertIn("/delivery/login/", driver_res.url)

        # Try to access Admin Portal
        admin_res = self.client.get("/admin/", follow=True)
        # Should not show Site administration
        self.assertNotContains(admin_res, "Site administration")
        self.assertContains(admin_res, "not authorized to access this page")

    # -------------------------------------------------------------
    # 10. Delivery Partner can log in and access only their own authorized dashboard
    # -------------------------------------------------------------
    @patch("accounts.services.otp_service.send_otp_email")
    def test_10_delivery_partner_login_and_dashboard(self, mock_send):
        mock_send.return_value = (True, "msg-id-123")

        # 1. Driver requests OTP
        send_res = self.client.post(
            reverse("send_otp"),
            data=json.dumps({"email": "priya@tipsycart.in", "purpose": "delivery_login"}),
            content_type="application/json"
        )
        self.assertEqual(send_res.status_code, 200)

        otp_record = EmailOTP.objects.filter(email="priya@tipsycart.in", is_used=False).first()
        otp_record.set_otp("445566")
        otp_record.save()

        # 2. Driver verifies OTP
        verify_res = self.client.post(
            reverse("verify_otp"),
            data=json.dumps({"email": "priya@tipsycart.in", "otp": "445566", "purpose": "delivery_login"}),
            content_type="application/json"
        )
        self.assertEqual(verify_res.status_code, 200)
        self.assertEqual(verify_res.json()["redirect_url"], "/delivery/dashboard/")

        # 3. Driver opens dashboard
        dash_res = self.client.get(reverse("delivery:dashboard"))
        self.assertEqual(dash_res.status_code, 200)
        self.assertContains(dash_res, "Priya Singh")

    # -------------------------------------------------------------
    # 11. Inactive or unauthorized delivery partner cannot log in
    # -------------------------------------------------------------
    @patch("accounts.services.otp_service.send_otp_email")
    def test_11_inactive_or_unauthorized_driver_rejected(self, mock_send):
        # 11a. Inactive driver requests OTP
        res1 = self.client.post(
            reverse("send_otp"),
            data=json.dumps({"email": "inactive_driver@tipsycart.in", "purpose": "delivery_login"}),
            content_type="application/json"
        )
        self.assertEqual(res1.status_code, 400)
        self.assertIn("deactivated", res1.json()["error"].lower())

        # 11b. Non-driver customer attempts delivery_login
        res2 = self.client.post(
            reverse("send_otp"),
            data=json.dumps({"email": "anya@tipsycart.in", "purpose": "delivery_login"}),
            content_type="application/json"
        )
        self.assertEqual(res2.status_code, 400)
        self.assertIn("No active Delivery Partner account found", res2.json()["error"])

    # -------------------------------------------------------------
    # 12. Forgot Password OTP works and allows a secure password update
    # 13. Old password no longer works after password reset
    # -------------------------------------------------------------
    @patch("accounts.services.otp_service.send_otp_email")
    def test_12_13_forgot_password_flow_and_old_password_invalidation(self, mock_send):
        mock_send.return_value = (True, "msg-id-123")

        # Step 1: Send forgot password OTP
        send_res = self.client.post(
            reverse("send_otp"),
            data=json.dumps({"email": "anya@tipsycart.in", "purpose": "forgot_password"}),
            content_type="application/json"
        )
        self.assertEqual(send_res.status_code, 200)

        otp_record = EmailOTP.objects.filter(email="anya@tipsycart.in", purpose="forgot_password", is_used=False).first()
        otp_record.set_otp("778899")
        otp_record.save()

        # Step 2: Verify reset OTP -> returns signed reset token
        verify_res = self.client.post(
            reverse("verify_otp"),
            data=json.dumps({"email": "anya@tipsycart.in", "otp": "778899", "purpose": "forgot_password"}),
            content_type="application/json"
        )
        self.assertEqual(verify_res.status_code, 200)
        reset_token = verify_res.json()["reset_token"]
        self.assertTrue(len(reset_token) > 20)

        # Step 3: Apply new password
        reset_res = self.client.post(
            reverse("reset_password"),
            data=json.dumps({
                "reset_token": reset_token,
                "new_password": "BrandNewPassword2026!",
                "confirm_password": "BrandNewPassword2026!"
            }),
            content_type="application/json"
        )
        self.assertEqual(reset_res.status_code, 200)
        self.assertTrue(reset_res.json()["success"])

        # Step 4: Verify old password fails
        self.customer.refresh_from_db()
        self.assertFalse(self.customer.check_password("AnyaCustomerPass123!"))

        # Step 5: Verify new password succeeds
        self.assertTrue(self.customer.check_password("BrandNewPassword2026!"))

    # -------------------------------------------------------------
    # 14. Admin login remains unchanged and fully functional
    # -------------------------------------------------------------
    def test_14_admin_login_unchanged_and_functional(self):
        admin_login_res = self.client.post(
            "/admin/login/",
            {"username": "admin", "password": "AKASH1234"},
            follow=True
        )
        self.assertEqual(admin_login_res.status_code, 200)
        self.assertTrue(admin_login_res.context["user"].is_authenticated)
        self.assertTrue(admin_login_res.context["user"].is_staff)
        self.assertContains(admin_login_res, "Site administration")

    # -------------------------------------------------------------
    # 15. Logout and session behavior work correctly
    # -------------------------------------------------------------
    def test_15_logout_and_session_cleared(self):
        self.client.force_login(self.customer)
        self.assertTrue(self.client.get(reverse("dashboard")).context["user"].is_authenticated)

        # Customer logs out
        logout_res = self.client.post(reverse("logout"), follow=True)
        self.assertEqual(logout_res.status_code, 200)
        self.assertFalse(logout_res.context["user"].is_authenticated)

    # -------------------------------------------------------------
    # 16. New customer passwordless sign-up via OTP (no name or password asked)
    # -------------------------------------------------------------
    @patch("accounts.services.otp_service.send_otp_email")
    def test_16_new_customer_passwordless_signup_via_otp(self, mock_send):
        mock_send.return_value = (True, "new-user-msg-id-123")
        new_email = "pooja.verma@example.com"

        # Verify user does not exist initially
        self.assertFalse(User.objects.filter(email__iexact=new_email).exists())

        # 1. Request OTP for brand new email
        send_res = self.client.post(
            reverse("send_otp"),
            data=json.dumps({"email": new_email, "purpose": "customer_login"}),
            content_type="application/json"
        )
        self.assertEqual(send_res.status_code, 200)
        self.assertTrue(send_res.json()["success"])

        otp_record = EmailOTP.objects.filter(email=new_email, is_used=False).first()
        otp_record.set_otp("654987")
        otp_record.save()

        # 2. Verify OTP -> User is automatically created without password/name prompt!
        verify_res = self.client.post(
            reverse("verify_otp"),
            data=json.dumps({"email": new_email, "otp": "654987", "purpose": "customer_login"}),
            content_type="application/json"
        )
        self.assertEqual(verify_res.status_code, 200)
        self.assertTrue(verify_res.json()["success"])

        # 3. Check created user in database
        created_user = User.objects.filter(email__iexact=new_email).first()
        self.assertIsNotNone(created_user)
        self.assertTrue(created_user.is_active)
        self.assertFalse(created_user.has_usable_password())

        # 4. Check session is authenticated
        dash_res = self.client.get(reverse("dashboard"))
        self.assertEqual(dash_res.status_code, 200)
        self.assertEqual(dash_res.context["user"], created_user)

    # -------------------------------------------------------------
    # 17. Register URL redirects cleanly to OTP login
    # -------------------------------------------------------------
    def test_17_register_url_redirects_to_otp_login(self):
        res = self.client.get(reverse("register"))
        self.assertEqual(res.status_code, 302)
        self.assertEqual(res.url, reverse("login"))


class EmailIntegrationAndPortalAuthRegressionTests(TestCase):
    """
    Independent regression tests for email integration (OTP, Invitations, Password Reset)
    and isolation across Customer, Admin, Driver, Staff, and Vendor logins.
    """

    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        self.client = Client(SERVER_NAME="127.0.0.1")

        self.customer = User.objects.create_user(
            username="cust_reg",
            email="cust.reg@tipsycart.in",
            password="CustRegPass123!",
        )
        self.driver_user = User.objects.create_user(
            username="driver_reg",
            email="driver.reg@tipsycart.in",
            password="DriverRegPass123!",
        )
        self.driver = DeliveryPartner.objects.create(
            user=self.driver_user,
            full_name="Driver Reg",
            phone="9876540001",
            email="driver.reg@tipsycart.in",
            vehicle_type="bike",
            is_active=True,
        )
        self.admin_user, _ = User.objects.get_or_create(
            username="admin",
            defaults={
                "email": "admin@tipsycart.in",
                "is_staff": True,
                "is_superuser": True,
                "is_active": True,
            },
        )
        self.admin_user.set_password("AKASH1234")
        self.admin_user.save()

    def tearDown(self):
        from django.core.cache import cache
        cache.clear()

    def test_18_verified_sender_and_support_configuration_no_sandbox_fallback(self):
        from django.conf import settings
        from accounts.services.email_service import _get_from_email, _get_support_email

        self.assertIn("noreply@tipsycart.in", _get_from_email())
        self.assertNotIn("onboarding@resend.dev", _get_from_email())
        self.assertEqual(_get_support_email(), "support@tipsycart.in")
        self.assertEqual(settings.SUPPORT_EMAIL, "support@tipsycart.in")

    @patch("accounts.services.email_service.resend.Emails.send")
    def test_19_real_email_dispatch_is_suppressed_by_default_during_tests(self, mock_send):
        from accounts.services.email_service import (
            send_contact_support_email,
            send_otp_email,
            send_portal_invitation_email,
        )

        ok1, info1 = send_otp_email("cust.reg@tipsycart.in", "123456", "customer_login")
        ok2, info2 = send_portal_invitation_email("staff@tipsycart.in", "Staff", "staff", "https://tipsycart.in/staff/setup-password/abc/")
        ok3, info3 = send_contact_support_email("Ria", "ria@example.com", "other", "Hello TipsyCart support team!")
        self.assertTrue(ok1 and ok2 and ok3)
        self.assertEqual(info1, "test-suppressed")
        self.assertEqual(info2, "test-suppressed")
        self.assertEqual(info3, "test-suppressed")
        mock_send.assert_not_called()

    def test_20_otp_and_resend_failure_never_expose_raw_exception_or_personal_email(self):
        from django.test import override_settings
        from accounts.services.email_service import send_otp_email

        with override_settings(SUPPRESS_TEST_EMAILS=False, RESEND_API_KEY="re_hidden_secret_key"):
            with patch(
                "accounts.services.email_service.resend.Emails.send",
                side_effect=Exception("Resend test restriction re_hidden_secret_key"),
            ) as mock_send:
                ok, msg = send_otp_email("cust.reg@tipsycart.in", "123456", "forgot_password")
                self.assertFalse(ok)
                self.assertNotIn("aadityak09771@gmail.com", msg)
                self.assertNotIn("re_hidden_secret_key", msg)
                self.assertNotIn("Resend test restriction", msg)
                self.assertIn("support@tipsycart.in", msg)

                sent_params = mock_send.call_args[0][0]
                self.assertEqual(sent_params["from"], "TipsyCart <noreply@tipsycart.in>")
                self.assertEqual(sent_params["reply_to"], ["support@tipsycart.in"])

    @patch("accounts.services.otp_service.send_otp_email")
    def test_21_password_reset_revokes_drf_token_and_driver_reset_works(self, mock_send):
        from rest_framework.authtoken.models import Token
        mock_send.return_value = (True, "mock-id-driver-reset")

        driver_token = Token.objects.create(user=self.driver_user)
        send_res = self.client.post(
            reverse("send_otp"),
            data=json.dumps({"email": "driver.reg@tipsycart.in", "purpose": "forgot_password"}),
            content_type="application/json",
        )
        self.assertEqual(send_res.status_code, 200)

        otp_record = EmailOTP.objects.filter(email="driver.reg@tipsycart.in", purpose="forgot_password", is_used=False).first()
        otp_record.set_otp("332211")
        otp_record.save()

        verify_res = self.client.post(
            reverse("verify_otp"),
            data=json.dumps({"email": "driver.reg@tipsycart.in", "otp": "332211", "purpose": "forgot_password"}),
            content_type="application/json",
        )
        self.assertEqual(verify_res.status_code, 200)
        reset_token = verify_res.json()["reset_token"]

        reset_res = self.client.post(
            reverse("reset_password"),
            data=json.dumps({
                "reset_token": reset_token,
                "new_password": "DriverNewPassword!2026",
                "confirm_password": "DriverNewPassword!2026",
            }),
            content_type="application/json",
        )
        self.assertEqual(reset_res.status_code, 200)
        self.assertFalse(Token.objects.filter(pk=driver_token.pk).exists())

        # Verify driver can log in at /driver/login/ with new password & access /driver/dashboard/, then logout
        login_res = self.client.post(
            "/driver/login/",
            {"username": "driver_reg", "password": "DriverNewPassword!2026"},
            follow=True,
        )
        self.assertEqual(login_res.status_code, 200)
        self.assertTrue(login_res.context["user"].is_authenticated)
        self.assertEqual(self.client.get("/driver/dashboard/").status_code, 200)
        self.client.post("/driver/logout/", follow=True)
        self.assertFalse(self.client.get("/driver/dashboard/", follow=False).status_code == 200)

    def test_22_staff_and_vendor_invitation_email_and_portal_isolation(self):
        from django.test import override_settings
        from staff_portal.admin import StaffProfileAdminForm
        from vendors.admin import VendorProfileAdminForm
        from vendors.models import Shop
        from accounts.services.email_service import send_portal_invitation_email
        from accounts.services.portal_auth import create_portal_invitation_token

        staff_form = StaffProfileAdminForm(data={
            "username": "staff_email_reg",
            "password": "StaffInitPass!234",
            "full_name": "Staff Reg",
            "email": "staff.reg@tipsycart.in",
            "phone": "9876540002",
            "role": "order_manager",
            "is_active": True,
        })
        self.assertTrue(staff_form.is_valid(), staff_form.errors)
        staff = staff_form.save()

        shop = Shop.objects.create(name="Kanpur Reg Mart", city="Kanpur", pincode="208001")
        vendor_form = VendorProfileAdminForm(data={
            "username": "vendor_email_reg",
            "password": "VendorInitPass!234",
            "full_name": "Vendor Reg",
            "phone": "9876540003",
            "email": "vendor.reg@tipsycart.in",
            "shop": shop.id,
            "status": "active",
            "can_publish_directly": False,
        })
        self.assertTrue(vendor_form.is_valid(), vendor_form.errors)
        vendor = vendor_form.save()

        staff_token = create_portal_invitation_token("staff", staff)
        vendor_token = create_portal_invitation_token("vendor", vendor)

        with override_settings(SUPPRESS_TEST_EMAILS=False, RESEND_API_KEY="re_mock_only_test_key"):
            with patch("accounts.services.email_service.resend.Emails.send", return_value={"id": "inv-1"}) as mock_send:
                ok_s, _ = send_portal_invitation_email(
                    to_email=staff.email,
                    recipient_name=staff.full_name,
                    portal_type="staff",
                    setup_url=f"https://tipsycart.in/staff/setup-password/{staff_token}/",
                    role_or_shop=staff.get_role_display(),
                )
                ok_v, _ = send_portal_invitation_email(
                    to_email=vendor.email,
                    recipient_name=vendor.full_name,
                    portal_type="vendor",
                    setup_url=f"https://tipsycart.in/vendor/setup-password/{vendor_token}/",
                    role_or_shop=vendor.shop.name,
                )
                self.assertTrue(ok_s and ok_v)
                self.assertEqual(mock_send.call_count, 2)
                for call_args in mock_send.call_args_list:
                    params = call_args[0][0]
                    self.assertEqual(params["from"], "TipsyCart <noreply@tipsycart.in>")
                    self.assertEqual(params["reply_to"], ["support@tipsycart.in"])

        # Staff password setup, login, cross-portal rejection, logout
        setup_s = self.client.post(
            reverse("staff_portal:setup_password", kwargs={"token": staff_token}),
            {"password": "StaffFinalPass!2026", "confirm_password": "StaffFinalPass!2026"},
        )
        self.assertEqual(setup_s.status_code, 302)
        self.assertEqual(self.client.post("/staff/login/", {"username": "staff_email_reg", "password": "StaffFinalPass!2026"}).status_code, 302)
        self.assertEqual(self.client.get("/staff/dashboard/").status_code, 200)
        self.assertNotEqual(self.client.get("/admin/", follow=False).status_code, 200)
        self.assertIn(self.client.get("/vendor/dashboard/", follow=False).status_code, (302, 403))
        self.client.post("/staff/logout/")

        # Vendor password setup, login, cross-portal rejection, logout
        setup_v = self.client.post(
            reverse("vendors:setup_password", kwargs={"token": vendor_token}),
            {"password": "VendorFinalPass!2026", "confirm_password": "VendorFinalPass!2026"},
        )
        self.assertEqual(setup_v.status_code, 302)
        self.assertEqual(self.client.post("/vendor/login/", {"username": "vendor_email_reg", "password": "VendorFinalPass!2026"}).status_code, 302)
        self.assertEqual(self.client.get("/vendor/dashboard/").status_code, 200)
        self.assertNotEqual(self.client.get("/admin/", follow=False).status_code, 200)
        self.assertIn(self.client.get("/staff/dashboard/", follow=False).status_code, (302, 403))
        self.client.post("/vendor/logout/")

        # Customer cannot access Admin, Driver, Staff, or Vendor dashboards
        self.client.force_login(self.customer)
        self.assertNotEqual(self.client.get("/admin/", follow=False).status_code, 200)
        self.assertIn(self.client.get("/driver/dashboard/", follow=False).status_code, (302, 403))
        self.assertIn(self.client.get("/staff/dashboard/", follow=False).status_code, (302, 403))
        self.assertIn(self.client.get("/vendor/dashboard/", follow=False).status_code, (302, 403))


class Phase3And4SecurityAndAdminMFATests(TestCase):
    """
    Comprehensive tests for Phase 3 & Phase 4 security:
    - 12+ char strong password complexity + backward-compatible existing hashes
    - Eye toggle rendering across all portals
    - Escalating IP + account cooldowns + CAPTCHA challenge after suspicious retries
    - Backward-compatible Admin email login + TOTP MFA + Email OTP MFA + single-use recovery backup codes
    """

    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        self.client = Client(SERVER_NAME="127.0.0.1")
        self.admin_user, _ = User.objects.get_or_create(
            username="admin_mfa_super",
            defaults={
                "email": "supermfa@tipsycart.in",
                "is_staff": True,
                "is_superuser": True,
                "is_active": True,
            },
        )
        self.admin_user.set_password("SuperAdminPass!2026")
        self.admin_user.save()

    def tearDown(self):
        from django.core.cache import cache
        cache.clear()

    def test_23_strong_password_policy_and_legacy_hash_compatibility(self):
        from django.contrib.auth.password_validation import validate_password
        from django.core.exceptions import ValidationError
        from accounts.services.otp_service import create_password_reset_token

        # Legacy 8-char hash created previously still authenticates cleanly without resetting users
        legacy_user = User.objects.create_user(
            username="legacy_hash_user",
            email="legacy@tipsycart.in",
            password="Old8Char!",
        )
        self.assertTrue(legacy_user.check_password("Old8Char!"))

        # New passwords must satisfy >=12 chars, upper, lower, digit, special, non-common
        for weak in ("Short!1a", "alllowercase12!", "ALLUPPERCASE12!", "NoSpecialChar123", "Password@123"):
            with self.assertRaises(ValidationError):
                validate_password(weak, user=legacy_user)

        validate_password("StrongTipsyPass!2026", user=legacy_user)

        # Password reset endpoint rejects < 12 chars or weak password
        otp = EmailOTP.objects.create(
            email="legacy@tipsycart.in",
            purpose="forgot_password",
            expires_at=timezone.now() + timedelta(minutes=5),
            is_used=True,
        )
        tok = create_password_reset_token(legacy_user.id, "legacy@tipsycart.in", otp.id)
        weak_reset = self.client.post(
            reverse("reset_password"),
            data=json.dumps({"reset_token": tok, "new_password": "Weak12!", "confirm_password": "Weak12!"}),
            content_type="application/json",
        )
        self.assertEqual(weak_reset.status_code, 400)
        self.assertIn("12", weak_reset.json()["error"])

    def test_24_password_eye_toggle_script_present_on_all_auth_portals(self):
        from staff_portal.admin import StaffProfileAdminForm
        from vendors.admin import VendorProfileAdminForm
        from vendors.models import Shop
        from accounts.services.portal_auth import create_portal_invitation_token

        staff_form = StaffProfileAdminForm(data={
            "username": "eye_staff", "full_name": "Eye Staff",
            "email": "eyestaff@tipsycart.in", "role": "order_manager",
            "send_invitation_email": True, "is_active": True,
        })
        self.assertTrue(staff_form.is_valid(), staff_form.errors)
        staff = staff_form.save()
        shop = Shop.objects.create(name="Eye Shop", city="Kanpur", pincode="208001")
        vendor_form = VendorProfileAdminForm(data={
            "username": "eye_vendor", "full_name": "Eye Vendor", "phone": "9876543219",
            "email": "eyevendor@tipsycart.in", "shop": shop.id, "status": "active",
            "send_invitation_email": True,
        })
        self.assertTrue(vendor_form.is_valid(), vendor_form.errors)
        vendor = vendor_form.save()
        s_tok = create_portal_invitation_token("staff", staff)
        v_tok = create_portal_invitation_token("vendor", vendor)

        for url in [
            "/admin/login/",
            "/staff/login/",
            f"/staff/setup-password/{s_tok}/",
            "/vendor/login/",
            f"/vendor/setup-password/{v_tok}/",
            "/accounts/login/",
        ]:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200, f"Failed GET {url}")
            self.assertContains(resp, "password_toggle.js")

        for d_url in ["/driver/login/", "/delivery/register/"]:
            resp = self.client.get(d_url)
            self.assertEqual(resp.status_code, 200)
            self.assertContains(resp, "toggle-password-btn")

    def test_25_admin_login_captcha_after_retries_and_escalating_cooldown_without_permanent_lockout(self):
        # 3 failed attempts trigger security challenge CAPTCHA
        for _ in range(3):
            res = self.client.post("/admin/login/", {"username": "supermfa@tipsycart.in", "password": "WrongPassword!"})
        self.assertContains(res, "Security Check:")

        # Correct password WITHOUT solving CAPTCHA is rejected cleanly
        missing_cap = self.client.post(
            "/admin/login/",
            {"username": "supermfa@tipsycart.in", "password": "SuperAdminPass!2026"},
        )
        self.assertEqual(missing_cap.status_code, 400)
        self.assertContains(missing_cap, "security challenge", status_code=400)

        # 5 total failures hit 15-minute cooldown (HTTP 429), yet user.is_active stays True (no permanent DoS)
        res_5 = self.client.post("/admin/login/", {"username": "supermfa@tipsycart.in", "password": "WrongPassword!"})
        self.assertEqual(res_5.status_code, 429)
        self.admin_user.refresh_from_db()
        self.assertTrue(self.admin_user.is_active)

        # Escalating window on second abuse streak (30 min = 1800s) from same IP
        from accounts.services.auth_security import record_login_failure
        from django.core.cache import cache
        req = self.client.get("/admin/login/").wsgi_request
        cache.delete_many([k for k in list(cache._cache.keys())] if hasattr(cache, "_cache") else [])
        for i in range(5):
            st1 = record_login_failure("staff", req, "target_user")
        self.assertEqual(st1["cooldown_seconds"], 900)
        # Simulate cooldown expiry while streak persists -> next lockout escalates to 1800s
        from accounts.services.auth_security import _cache_keys
        keys = _cache_keys("staff", req, "target_user")
        cache.delete(keys["ip_fail"])
        cache.delete(keys["pair_fail"])
        cache.delete(keys["ip_lock"])
        cache.delete(keys["pair_lock"])
        for i in range(5):
            st2 = record_login_failure("staff", req, "target_user")
        self.assertEqual(st2["cooldown_seconds"], 1800)

    @patch("accounts.services.otp_service.send_otp_email")
    def test_26_admin_email_login_mfa_totp_email_otp_and_single_use_backup_recovery(self, mock_send):
        from accounts.models import AdminMFASettings
        from accounts.services.mfa_service import compute_totp
        mock_send.return_value = (True, "mock-admin-mfa-id")

        # 1. Existing un-enrolled superuser logs in seamlessly with Email + Password (backward-compatible)
        login_res = self.client.post(
            "/admin/login/",
            {"username": "supermfa@tipsycart.in", "password": "SuperAdminPass!2026"},
            follow=True,
        )
        self.assertEqual(login_res.status_code, 200)
        self.assertTrue(login_res.context["user"].is_authenticated)
        self.assertContains(login_res, "Site administration")
        self.assertContains(login_res, "/admin/mfa/setup/")

        # 2. Admin visits /admin/mfa/setup/, confirms valid TOTP, enables MFA, receives 8 recovery codes
        setup_get = self.client.get("/admin/mfa/setup/")
        self.assertEqual(setup_get.status_code, 200)
        mfa_cfg = AdminMFASettings.objects.get(user=self.admin_user)
        valid_code = compute_totp(mfa_cfg.totp_secret)

        enable_res = self.client.post(
            "/admin/mfa/setup/",
            {"action": "enable", "totp_code": valid_code},
        )
        self.assertEqual(enable_res.status_code, 200)
        mfa_cfg.refresh_from_db()
        self.assertTrue(mfa_cfg.is_enabled)
        self.assertEqual(len(mfa_cfg.backup_codes_hashes), 8)

        # Regenerate codes cleanly to capture a known single-use backup code from template context
        regen_res = self.client.post("/admin/mfa/setup/", {"action": "regenerate_codes"})
        self.assertEqual(regen_res.status_code, 200)
        backup_codes = regen_res.context["generated_codes"]
        self.assertEqual(len(backup_codes), 8)

        # 3. Logout clears MFA session -> Fresh email login requires MFA before /admin/ opens
        self.client.get("/admin/logout/")
        step1 = self.client.post(
            "/admin/login/",
            {"username": "supermfa@tipsycart.in", "password": "SuperAdminPass!2026"},
        )
        self.assertEqual(step1.status_code, 302)
        self.assertIn("/admin/mfa/verify/", step1.url)
        # /admin/ blocked until MFA complete
        blocked = self.client.get("/admin/", follow=False)
        self.assertEqual(blocked.status_code, 302)
        self.assertIn("/admin/mfa/verify/", blocked.url)

        # Wrong MFA code rejected
        bad_mfa = self.client.post("/admin/mfa/verify/", {"action": "verify_code", "mfa_code": "000000"})
        self.assertEqual(bad_mfa.status_code, 400)

        # Valid TOTP unlocks /admin/
        ok_totp = compute_totp(mfa_cfg.totp_secret)
        mfa_ok = self.client.post(
            "/admin/mfa/verify/",
            {"action": "verify_code", "mfa_code": ok_totp},
            follow=True,
        )
        self.assertEqual(mfa_ok.status_code, 200)
        self.assertContains(mfa_ok, "Site administration")

        # 4. Single-use Recovery Backup Code works once and cannot be replayed
        self.client.get("/admin/logout/")
        self.client.post("/admin/login/", {"username": "supermfa@tipsycart.in", "password": "SuperAdminPass!2026"})
        first_recovery = self.client.post(
            "/admin/mfa/verify/",
            {"action": "verify_code", "mfa_code": backup_codes[0]},
            follow=True,
        )
        self.assertEqual(first_recovery.status_code, 200)
        self.assertContains(first_recovery, "Site administration")

        self.client.get("/admin/logout/")
        self.client.post("/admin/login/", {"username": "supermfa@tipsycart.in", "password": "SuperAdminPass!2026"})
        replay_recovery = self.client.post(
            "/admin/mfa/verify/",
            {"action": "verify_code", "mfa_code": backup_codes[0]},
        )
        self.assertEqual(replay_recovery.status_code, 400)

        # 5. Email OTP fallback works on /admin/mfa/verify/
        send_email_res = self.client.post("/admin/mfa/verify/", {"action": "send_email_otp"})
        self.assertEqual(send_email_res.status_code, 200)
        self.assertTrue(mock_send.called)
        otp_rec = EmailOTP.objects.filter(email="supermfa@tipsycart.in", purpose="admin_mfa", is_used=False).first()
        otp_rec.set_otp("654123")
        otp_rec.save()
        email_mfa_ok = self.client.post(
            "/admin/mfa/verify/",
            {"action": "verify_code", "mfa_code": "654123"},
            follow=True,
        )
        self.assertEqual(email_mfa_ok.status_code, 200)
        self.assertContains(email_mfa_ok, "Site administration")

