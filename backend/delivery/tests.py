from django.test import TestCase, Client
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from delivery.models import DeliveryPartner, DeliveryAssignment, OrderStatusHistory
from orders.models import Order, OrderItem
from products.models import Product

User = get_user_model()


class DeliveryPartnerModelTests(TestCase):
    """Unit tests for DeliveryPartner model fields, helper methods, and IDs."""

    def setUp(self):
        self.user = User.objects.create_user(
            username="driver_arun",
            email="arun@tipsycart.com",
            password="DriverPassword123!"
        )
        self.partner = DeliveryPartner.objects.create(
            user=self.user,
            full_name="Arun Kumar",
            phone="9876543210",
            email="arun@tipsycart.com",
            vehicle_type="bike",
            vehicle_number="MH 02 CZ 9988",
            service_pincodes="400001, 400002, 400003",
            availability_status="available",
            is_active=True,
        )

    def test_partner_id_auto_generation(self):
        """Delivery partner should receive an auto-generated partner_id starting with DP-"""
        self.assertTrue(self.partner.partner_id.startswith("DP-"))

    def test_partner_display_name_and_str(self):
        """String representation and display name should prefer full_name over username."""
        self.assertEqual(self.partner.get_display_name(), "Arun Kumar")
        self.assertIn("Arun Kumar", str(self.partner))
        self.assertIn(self.partner.partner_id, str(self.partner))

    def test_serves_pincode_matching(self):
        """Partner should accurately match served PIN codes."""
        self.assertTrue(self.partner.serves_pincode("400001"))
        self.assertTrue(self.partner.serves_pincode("400002"))
        self.assertFalse(self.partner.serves_pincode("400099"))

    def test_serves_pincode_wildcard(self):
        """Partner with empty PIN codes serves all PIN codes."""
        self.partner.service_pincodes = ""
        self.partner.save()
        self.assertTrue(self.partner.serves_pincode("400099"))


class DeliveryPartnerAuthenticationTests(TestCase):
    """Tests for Delivery Partner login, logout, and credential handling."""

    def setUp(self):
        self.client = Client()
        self.driver_user = User.objects.create_user(
            username="driver_vikram",
            email="vikram@tipsycart.com",
            password="DriverPass123!"
        )
        self.partner = DeliveryPartner.objects.create(
            user=self.driver_user,
            full_name="Vikram Singh",
            phone="9876543211",
            is_active=True,
        )

        self.inactive_driver = User.objects.create_user(
            username="driver_inactive",
            email="inactive_driver@tipsycart.com",
            password="DriverPass123!"
        )
        self.inactive_partner = DeliveryPartner.objects.create(
            user=self.inactive_driver,
            full_name="Inactive Driver",
            phone="9876543212",
            is_active=False,
        )

    def test_partner_login_success(self):
        """Valid driver credentials redirect to driver dashboard."""
        response = self.client.post(
            reverse("delivery:login"),
            {"username": "driver_vikram", "password": "DriverPass123!"},
            follow=True
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["user"].is_authenticated)
        self.assertEqual(response.context["user"].username, "driver_vikram")
        self.assertContains(response, "Vikram Singh")
        self.assertContains(response, "Delivery Partner Dashboard")

    def test_partner_login_invalid_password(self):
        """Invalid driver credentials display an error message."""
        response = self.client.post(
            reverse("delivery:login"),
            {"username": "driver_vikram", "password": "WrongPassword!"},
            follow=True
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["user"].is_authenticated)
        self.assertContains(response, "Invalid username or password")

    def test_inactive_partner_login_rejected(self):
        """Deactivated delivery partner is rejected from logging in."""
        response = self.client.post(
            reverse("delivery:login"),
            {"username": "driver_inactive", "password": "DriverPass123!"},
            follow=True
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["user"].is_authenticated)
        self.assertContains(response, "deactivated")

    def test_partner_logout(self):
        """Driver logout clears the session and redirects to driver login."""
        self.client.login(username="driver_vikram", password="DriverPass123!")
        response = self.client.post(reverse("delivery:logout"), follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["user"].is_authenticated)

    def test_partner_registration_success(self):
        """New driver can register, which creates both User and DeliveryPartner and logs them in."""
        response = self.client.post(
            reverse("delivery:register"),
            {
                "full_name": "Suresh Raina",
                "username": "suresh_driver",
                "phone": "9876543299",
                "email": "suresh@tipsycart.com",
                "vehicle_type": "bike",
                "vehicle_number": "MH 02 AA 1111",
                "service_pincodes": "400001, 400005",
                "address": "Bandra Station Road",
                "password": "SureshPassword123!",
                "confirm_password": "SureshPassword123!",
            },
            follow=True
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["user"].is_authenticated)
        self.assertEqual(response.context["user"].username, "suresh_driver")
        self.assertTrue(hasattr(response.context["user"], "delivery_profile"))
        partner = response.context["user"].delivery_profile
        self.assertEqual(partner.full_name, "Suresh Raina")
        self.assertEqual(partner.vehicle_type, "bike")
        self.assertEqual(partner.vehicle_number, "MH 02 AA 1111")
        self.assertTrue(partner.is_active)
        self.assertContains(response, "Suresh Raina")

    def test_partner_registration_mismatched_password(self):
        """Registration fails if passwords do not match."""
        response = self.client.post(
            reverse("delivery:register"),
            {
                "full_name": "Mismatched Pass",
                "username": "mismatch_driver",
                "phone": "9876543298",
                "vehicle_type": "bike",
                "password": "Password123!",
                "confirm_password": "DifferentPassword123!",
            }
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Passwords do not match")
        self.assertFalse(User.objects.filter(username="mismatch_driver").exists())

    def test_partner_registration_duplicate_username(self):
        """Registration fails if username is already taken."""
        response = self.client.post(
            reverse("delivery:register"),
            {
                "full_name": "Vikram Duplicate",
                "username": "driver_vikram",  # already in setUp
                "phone": "9876543297",
                "vehicle_type": "bike",
                "password": "Password123!",
                "confirm_password": "Password123!",
            }
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "already taken")

    def test_login_and_register_pages_contain_eye_toggle(self):
        """Login and register pages render password eye toggle button and togglePasswordVisibility script."""
        login_res = self.client.get(reverse("delivery:login"))
        self.assertEqual(login_res.status_code, 200)
        self.assertContains(login_res, "toggle-password-btn")
        self.assertContains(login_res, "togglePasswordVisibility")
        self.assertContains(login_res, reverse("delivery:register"))

        reg_res = self.client.get(reverse("delivery:register"))
        self.assertEqual(reg_res.status_code, 200)
        self.assertContains(reg_res, "toggle-password-btn")
        self.assertContains(reg_res, "togglePasswordVisibility")
        self.assertContains(reg_res, reverse("delivery:login"))


class RoleBasedAccessControlTests(TestCase):
    """Security tests verifying strict isolation between Customer, Partner, and Admin roles."""

    def setUp(self):
        self.client = Client()
        # Normal Customer
        self.customer = User.objects.create_user(
            username="regular_customer",
            email="cust@example.com",
            password="CustomerPass123!"
        )
        # Driver 1
        self.driver1_user = User.objects.create_user(
            username="driver_one",
            email="d1@tipsycart.com",
            password="DriverPass123!"
        )
        self.partner1 = DeliveryPartner.objects.create(
            user=self.driver1_user,
            full_name="Driver One",
            phone="9876543201",
            is_active=True,
        )
        # Driver 2
        self.driver2_user = User.objects.create_user(
            username="driver_two",
            email="d2@tipsycart.com",
            password="DriverPass123!"
        )
        self.partner2 = DeliveryPartner.objects.create(
            user=self.driver2_user,
            full_name="Driver Two",
            phone="9876543202",
            is_active=True,
        )
        # Order assigned to Driver 1
        self.order1 = Order.objects.create(
            user=self.customer,
            full_name="Customer Test",
            phone="9123456789",
            address="123 Sea View Road",
            city="Mumbai",
            state="Maharashtra",
            pincode="400001",
            total_amount=599.00,
            status="Assigned",
        )
        self.assignment1 = DeliveryAssignment.objects.create(
            order=self.order1,
            partner=self.partner1,
            status="Assigned",
        )

    def test_customer_cannot_access_delivery_dashboard(self):
        """Customer attempting to access /delivery/dashboard/ is redirected to driver login with error."""
        self.client.login(username="regular_customer", password="CustomerPass123!")
        response = self.client.get(reverse("delivery:dashboard"), follow=True)
        self.assertContains(response, "Access denied")
        self.assertTrue(any(path in response.redirect_chain[0][0] for path in ["/delivery/login/", "/driver/login/"]))

    def test_anonymous_user_redirected_to_delivery_login(self):
        """Unauthenticated visitor is redirected to driver login."""
        response = self.client.get(reverse("delivery:dashboard"))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(any(path in response.url for path in ["/delivery/login/", "/driver/login/"]))

    def test_delivery_partner_cannot_access_django_admin(self):
        """Delivery partner (non-staff) cannot access /admin/."""
        self.client.login(username="driver_one", password="DriverPass123!")
        response = self.client.get("/admin/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/admin/login/", response.url)

    def test_partner_cannot_access_another_partners_order(self):
        """Driver 2 cannot view or manipulate Driver 1's assigned order."""
        self.client.login(username="driver_two", password="DriverPass123!")
        # Detail view should return 404
        response = self.client.get(reverse("delivery:order_detail", kwargs={"order_id": self.order1.id}))
        self.assertEqual(response.status_code, 404)
        # Status action on assignment 1 should return 404
        post_response = self.client.post(reverse("delivery:accept_order", kwargs={"assignment_id": self.assignment1.id}))
        self.assertEqual(post_response.status_code, 404)


class AdminOrderAssignmentWorkflowTests(TestCase):
    """Tests for Admin assigning, reassigning, and cancelling delivery assignments."""

    def setUp(self):
        self.client = Client()
        self.admin = User.objects.create_superuser(
            username="superadmin",
            email="admin@tipsycart.com",
            password="AdminPass123!"
        )
        self.driver_user = User.objects.create_user(
            username="driver_ravi",
            email="ravi@tipsycart.com",
            password="DriverPass123!"
        )
        self.partner = DeliveryPartner.objects.create(
            user=self.driver_user,
            full_name="Ravi Shankar",
            phone="9876543220",
            service_pincodes="400001, 400002",
            availability_status="available",
            is_active=True,
        )
        self.order = Order.objects.create(
            full_name="Rajesh Sharma",
            phone="9820012345",
            address="Flat 402, Sunshine Apts",
            city="Mumbai",
            state="Maharashtra",
            pincode="400001",
            total_amount=1250.00,
            status="Confirmed",
        )

    def test_admin_assign_order_workflow(self):
        """Admin cannot assign an unpacked order, and assigns once the order is Packed."""
        self.client.login(username="superadmin", password="AdminPass123!")
        url = reverse("admin:orders_order_assign_delivery", args=[self.order.id])

        # Packing gate: Confirmed order cannot be assigned before Packed
        blocked_res = self.client.get(url)
        self.assertEqual(blocked_res.status_code, 302)

        # Transition order to Packed, then verify GET & POST assignment workflow
        self.order.status = "Packed"
        self.order.save(update_fields=["status"])

        # Check GET shows assign delivery page with available partners
        get_res = self.client.get(url)
        self.assertEqual(get_res.status_code, 200)
        self.assertContains(get_res, "Assign Delivery Partner")
        self.assertContains(get_res, "Ravi Shankar")

        # Post assignment
        post_res = self.client.post(url, {
            "partner_id": self.partner.id,
            "notes": "Fragile items. Handle with care.",
        }, follow=True)

        self.assertEqual(post_res.status_code, 200)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, "Assigned")

        assignment = DeliveryAssignment.objects.get(order=self.order)
        self.assertEqual(assignment.partner, self.partner)
        self.assertEqual(assignment.status, "Assigned")
        self.assertEqual(assignment.notes, "Fragile items. Handle with care.")
        self.assertEqual(assignment.assigned_by, self.admin)

        # Audit history must be recorded
        history = OrderStatusHistory.objects.filter(order=self.order).first()
        self.assertIsNotNone(history)
        self.assertEqual(history.new_status, "Assigned")
        self.assertEqual(history.changed_by, self.admin)

    def test_admin_cancel_assignment(self):
        """Admin can cancel an active delivery assignment."""
        self.client.login(username="superadmin", password="AdminPass123!")
        assignment = DeliveryAssignment.objects.create(
            order=self.order,
            partner=self.partner,
            status="Assigned",
            assigned_by=self.admin,
        )
        self.order.status = "Assigned"
        self.order.save()

        cancel_url = reverse("admin:orders_order_cancel_assignment", args=[self.order.id])
        res = self.client.post(cancel_url, follow=True)
        self.assertEqual(res.status_code, 200)

        self.order.refresh_from_db()
        assignment.refresh_from_db()
        self.assertEqual(self.order.status, "Confirmed")
        self.assertEqual(assignment.status, "Cancelled")


class DeliveryPartnerOrderLifecycleTests(TestCase):
    """Tests the full delivery lifecycle: Assigned -> Accepted -> Picked Up -> Out for Delivery -> Delivered."""

    def setUp(self):
        self.client = Client()
        self.customer = User.objects.create_user(
            username="customer_sunita",
            email="sunita@example.com",
            password="CustomerPass123!"
        )
        self.driver_user = User.objects.create_user(
            username="driver_kiran",
            email="kiran@tipsycart.com",
            password="DriverPass123!"
        )
        self.partner = DeliveryPartner.objects.create(
            user=self.driver_user,
            full_name="Kiran Patel",
            phone="9876543230",
            vehicle_type="scooter",
            vehicle_number="MH 01 AX 7766",
            availability_status="available",
            is_active=True,
        )
        self.product = Product.objects.create(
            name="Organic Cotton Pads",
            price=299.00,
            category="Period Care",
            stock=50,
        )
        self.order = Order.objects.create(
            user=self.customer,
            full_name="Sunita Deshmukh",
            phone="9821123456",
            address="Plot 15, Green Glen Layout",
            city="Mumbai",
            state="Maharashtra",
            pincode="400001",
            total_amount=598.00,
            payment_method="COD",
            status="Assigned",
        )
        OrderItem.objects.create(
            order=self.order,
            product=self.product,
            quantity=2,
            price=299.00,
        )
        self.assignment = DeliveryAssignment.objects.create(
            order=self.order,
            partner=self.partner,
            status="Assigned",
        )
        self.client.login(username="driver_kiran", password="DriverPass123!")

    def test_partner_accept_assignment(self):
        """Driver accepts an assigned order."""
        res = self.client.post(
            reverse("delivery:accept_order", kwargs={"assignment_id": self.assignment.id}),
            follow=True
        )
        self.assertEqual(res.status_code, 200)
        self.assignment.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(self.assignment.status, "Accepted")
        self.assertEqual(self.order.status, "Accepted")
        self.assertIsNotNone(self.assignment.accepted_at)

    def test_partner_pickup_assignment(self):
        """Driver marks order as picked up from the store."""
        self.assignment.status = "Accepted"
        self.assignment.save()

        res = self.client.post(
            reverse("delivery:pickup_order", kwargs={"assignment_id": self.assignment.id}),
            follow=True
        )
        self.assertEqual(res.status_code, 200)
        self.assignment.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(self.assignment.status, "Picked Up")
        self.assertEqual(self.order.status, "Picked Up")
        self.assertIsNotNone(self.assignment.picked_up_at)

    def test_partner_out_for_delivery_assignment(self):
        """Driver marks order as out for delivery."""
        self.assignment.status = "Picked Up"
        self.assignment.save()

        res = self.client.post(
            reverse("delivery:out_for_delivery", kwargs={"assignment_id": self.assignment.id}),
            follow=True
        )
        self.assertEqual(res.status_code, 200)
        self.assignment.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(self.assignment.status, "Out for Delivery")
        self.assertEqual(self.order.status, "Out for Delivery")

    def test_partner_deliver_assignment(self):
        """Driver completes delivery successfully."""
        self.assignment.status = "Out for Delivery"
        self.assignment.save()

        res = self.client.post(
            reverse("delivery:deliver_order", kwargs={"assignment_id": self.assignment.id}),
            follow=True
        )
        self.assertEqual(res.status_code, 200)
        self.assignment.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(self.assignment.status, "Delivered")
        self.assertEqual(self.order.status, "Delivered")
        self.assertIsNotNone(self.assignment.delivered_at)

    def test_customer_dashboard_reflects_tracking(self):
        """Customer dashboard displays assigned driver name, vehicle, and current tracking status."""
        self.assignment.status = "Out for Delivery"
        self.assignment.save()
        self.order.status = "Out for Delivery"
        self.order.save()

        cust_client = Client()
        cust_client.login(username="customer_sunita", password="CustomerPass123!")
        res = cust_client.get(reverse("dashboard"))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Kiran Patel")
        self.assertContains(res, "Scooter")
        self.assertContains(res, "MH 01 AX 7766")
        self.assertContains(res, "Call Driver")


class DeliveryPartnerEdgeCasesTests(TestCase):
    """Tests for rejection, failure handling, and profile updates."""

    def setUp(self):
        self.client = Client()
        self.driver_user = User.objects.create_user(
            username="driver_amit",
            email="amit@tipsycart.com",
            password="DriverPass123!"
        )
        self.partner = DeliveryPartner.objects.create(
            user=self.driver_user,
            full_name="Amit Verma",
            phone="9876543240",
            availability_status="available",
            is_active=True,
        )
        self.order = Order.objects.create(
            full_name="Test Customer",
            phone="9820011223",
            address="12 Park Street",
            city="Mumbai",
            state="Maharashtra",
            pincode="400001",
            total_amount=350.00,
            status="Assigned",
        )
        self.assignment = DeliveryAssignment.objects.create(
            order=self.order,
            partner=self.partner,
            status="Assigned",
        )
        self.client.login(username="driver_amit", password="DriverPass123!")

    def test_partner_rejects_assignment_with_reason(self):
        """Driver rejects an assignment; order returns to Confirmed status for admin reassignment."""
        res = self.client.post(
            reverse("delivery:reject_order", kwargs={"assignment_id": self.assignment.id}),
            {"rejection_reason": "Vehicle puncture, unable to pick up."},
            follow=True
        )
        self.assertEqual(res.status_code, 200)
        self.assignment.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(self.assignment.status, "Rejected")
        self.assertEqual(self.assignment.rejection_reason, "Vehicle puncture, unable to pick up.")
        self.assertEqual(self.order.status, "Confirmed")

    def test_partner_fails_delivery_with_reason(self):
        """Driver marks delivery as failed after pickup."""
        self.assignment.status = "Out for Delivery"
        self.assignment.save()
        self.order.status = "Out for Delivery"
        self.order.save()

        res = self.client.post(
            reverse("delivery:fail_delivery", kwargs={"assignment_id": self.assignment.id}),
            {"failure_reason": "Customer unreachable, house locked."},
            follow=True
        )
        self.assertEqual(res.status_code, 200)
        self.assignment.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(self.assignment.status, "Delivery Failed")
        self.assertEqual(self.assignment.failure_reason, "Customer unreachable, house locked.")
        self.assertEqual(self.order.status, "Delivery Failed")

    def test_partner_profile_update(self):
        """Partner updates availability and vehicle details."""
        res = self.client.post(
            reverse("delivery:profile"),
            {
                "phone": "9876500000",
                "address": "New Hub Location, Andheri West",
                "vehicle_type": "car",
                "vehicle_number": "MH 02 EE 1122",
                "availability_status": "busy",
            },
            follow=True
        )
        self.assertEqual(res.status_code, 200)
        self.partner.refresh_from_db()
        self.assertEqual(self.partner.phone, "9876500000")
        self.assertEqual(self.partner.vehicle_type, "car")
        self.assertEqual(self.partner.vehicle_number, "MH 02 EE 1122")
        self.assertEqual(self.partner.availability_status, "busy")


class DriverPortalSeparationAndSecurityTests(TestCase):
    """
    Comprehensive test suite verifying portal separation, navbar link removal,
    dedicated driver routes, first-time verification, password creation,
    anti-replay tokens, rate limiting, and session security.
    """

    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        self.client = Client()

        self.driver_user = User.objects.create_user(
            username="driver_priya",
            email="priya@tipsycart.in",
            password="DriverSecurePassword123!"
        )
        self.partner = DeliveryPartner.objects.create(
            user=self.driver_user,
            full_name="Priya Verma",
            phone="9876543299",
            email="priya@tipsycart.in",
            vehicle_type="scooter",
            vehicle_number="UP 78 CD 1234",
            is_active=True,
        )

        self.customer = User.objects.create_user(
            username="customer_neha",
            email="neha@tipsycart.in",
            password="CustomerPassword123!"
        )

    def test_homepage_does_not_contain_driver_login_for_public_guests(self):
        """Main storefront navigation does not display Driver Login to public guests."""
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        content = response.content.decode("utf-8")
        self.assertNotIn("Driver Login", content)
        self.assertNotIn("driver:login", content)
        # Verify customer login and cart remain present
        self.assertIn("Cart", content)
        self.assertIn("Login", content)

    def test_customer_login_page_does_not_contain_driver_login_link(self):
        """Customer login page does not display Driver Login link in footer."""
        response = self.client.get("/login/")
        self.assertEqual(response.status_code, 200)
        content = response.content.decode("utf-8")
        self.assertNotIn("Delivery Partner Login", content)
        self.assertNotIn("delivery:login", content)

    def test_dedicated_driver_login_url_accessible(self):
        """Dedicated URL /driver/login/ is directly accessible and renders driver portal login."""
        response = self.client.get("/driver/login/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Delivery Partner Portal")
        self.assertContains(response, "Driver Password Login")

    def test_dedicated_driver_logout_invalidates_session(self):
        """Visiting /driver/logout/ logs out the driver and cleanly flushes the session."""
        self.client.login(username="driver_priya", password="DriverSecurePassword123!")
        response = self.client.get("/driver/logout/", follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["user"].is_authenticated)

    def test_first_time_driver_verification_issues_setup_token(self):
        """Verifying OTP for driver without password issues a single-use password setup token."""
        self.driver_user.set_unusable_password()
        self.driver_user.save()
        from accounts.models import EmailOTP
        otp_record = EmailOTP.objects.create(
            email="priya@tipsycart.in",
            purpose="delivery_login",
            expires_at=timezone.now() + timezone.timedelta(minutes=5),
        )
        otp_record.set_otp("123456")
        otp_record.save()

        response = self.client.post(
            reverse("verify_otp"),
            data='{"email": "priya@tipsycart.in", "otp": "123456", "purpose": "delivery_login"}',
            content_type="application/json"
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data.get("success"))
        self.assertTrue(data.get("requires_password_setup"))
        self.assertTrue(bool(data.get("reset_token")))

    def test_first_time_password_creation_with_setup_token(self):
        """Password created using setup token allows driver password login."""
        from accounts.models import EmailOTP
        from accounts.services.otp_service import create_password_reset_token

        otp_record = EmailOTP.objects.create(
            email="priya@tipsycart.in",
            purpose="delivery_login",
            expires_at=timezone.now() + timezone.timedelta(minutes=5),
            is_used=True,
        )
        token = create_password_reset_token(self.driver_user.id, "priya@tipsycart.in", otp_record.id)

        response = self.client.post(
            reverse("reset_password"),
            data=f'{{"reset_token": "{token}", "new_password": "NewDriverPassword123!", "confirm_password": "NewDriverPassword123!"}}',
            content_type="application/json"
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data.get("success"))

        # Verify driver can now log in with the newly set password
        login_res = self.client.post(
            "/driver/login/",
            {"username": "priya@tipsycart.in", "password": "NewDriverPassword123!"},
            follow=True
        )
        self.assertEqual(login_res.status_code, 200)
        self.assertTrue(login_res.context["user"].is_authenticated)
        self.assertEqual(login_res.context["user"].username, "driver_priya")

    def test_setup_token_anti_replay_single_use(self):
        """Reusing an already consumed password setup token is rejected."""
        from accounts.models import EmailOTP
        from accounts.services.otp_service import create_password_reset_token

        otp_record = EmailOTP.objects.create(
            email="priya@tipsycart.in",
            purpose="delivery_login",
            expires_at=timezone.now() + timezone.timedelta(minutes=5),
            is_used=True,
        )
        token = create_password_reset_token(self.driver_user.id, "priya@tipsycart.in", otp_record.id)

        # First use
        res1 = self.client.post(
            reverse("reset_password"),
            data=f'{{"reset_token": "{token}", "new_password": "NewPasswordOne123!", "confirm_password": "NewPasswordOne123!"}}',
            content_type="application/json"
        )
        self.assertEqual(res1.status_code, 200)

        # Second use (replay attempt)
        res2 = self.client.post(
            reverse("reset_password"),
            data=f'{{"reset_token": "{token}", "new_password": "NewPasswordTwo123!", "confirm_password": "NewPasswordTwo123!"}}',
            content_type="application/json"
        )
        self.assertEqual(res2.status_code, 400)
        self.assertIn("already been used", res2.json().get("error", ""))

    def test_smart_rate_limiting_locks_out_ip_after_5_failures(self):
        """Failed driver password attempts trigger rate limiting for that IP."""
        from django.core.cache import cache
        cache.clear()

        # Submit 5 incorrect password attempts
        for _ in range(5):
            self.client.post(
                "/driver/login/",
                {"username": "driver_priya", "password": "WrongPassword999!"}
            )

        # 6th attempt should trigger 15-minute lockout (HTTP 429)
        lockout_res = self.client.post(
            "/driver/login/",
            {"username": "driver_priya", "password": "WrongPassword999!"}
        )
        self.assertContains(lockout_res, "Too many failed login attempts", status_code=429)

    def test_successful_driver_login_resets_rate_limit_failures(self):
        """A successful password login clears previous failure counter for that IP."""
        from django.core.cache import cache
        cache.clear()

        # 2 failed attempts
        for _ in range(2):
            self.client.post("/driver/login/", {"username": "driver_priya", "password": "WrongPassword!"})

        # Successful attempt
        success_res = self.client.post(
            "/driver/login/",
            {"username": "driver_priya", "password": "DriverSecurePassword123!"},
            follow=True
        )
        self.assertEqual(success_res.status_code, 200)
        self.assertTrue(success_res.context["user"].is_authenticated)

        # Verify cache counter was cleared
        self.assertIsNone(cache.get("driver_login_failures_127.0.0.1"))

    def test_unregistered_driver_email_rejected_cleanly(self):
        """Unregistered email returns clean rejection to prevent unauthorized driver logins."""
        from accounts.services.otp_service import request_otp
        success, message, extra = request_otp("unregistered_attacker@example.com", "delivery_login")
        self.assertFalse(success)
        self.assertIn("No active Delivery Partner account found", message)


class LiveDeliveryTrackingTests(TestCase):
    """End-to-end verification of opt-in driver GPS tracking, road distance/ETA, RBAC, and shutdown."""

    def setUp(self):
        from decimal import Decimal
        from django.core.cache import cache
        cache.clear()

        self.customer = User.objects.create_user(
            username="track_customer",
            email="trackcust@tipsycart.in",
            password="CustStrongPass!2026",
        )
        self.stranger = User.objects.create_user(
            username="track_stranger",
            email="stranger@tipsycart.in",
            password="StrangerPass!2026",
        )
        self.admin_user = User.objects.create_superuser(
            username="track_admin",
            email="trackadmin@tipsycart.in",
            password="AdminStrongPass!2026",
        )
        self.driver_user = User.objects.create_user(
            username="track_driver",
            email="trackdriver@tipsycart.in",
            password="DriverStrongPass!2026",
        )
        self.partner = DeliveryPartner.objects.create(
            user=self.driver_user,
            full_name="Meera Driver",
            phone="9876500111",
            email="trackdriver@tipsycart.in",
            vehicle_type="scooter",
            vehicle_number="UP 78 AB 4321",
            availability_status="available",
            is_active=True,
        )
        self.other_driver_user = User.objects.create_user(
            username="track_other_driver",
            email="otherdriver@tipsycart.in",
            password="OtherDriverPass!2026",
        )
        self.other_partner = DeliveryPartner.objects.create(
            user=self.other_driver_user,
            full_name="Other Driver",
            phone="9876500222",
            email="otherdriver@tipsycart.in",
            vehicle_type="bike",
            availability_status="available",
            is_active=True,
        )
        self.order = Order.objects.create(
            user=self.customer,
            full_name="Riya Gupta",
            phone="9988112233",
            address="45 Swaroop Nagar, Secret House No 7",
            city="Kanpur",
            state="Uttar Pradesh",
            pincode="208002",
            total_amount=Decimal("450.00"),
            payment_method="COD",
            status="Out for Delivery",
            delivery_latitude=Decimal("26.480000"),
            delivery_longitude=Decimal("80.320000"),
        )
        self.assignment = DeliveryAssignment.objects.create(
            order=self.order,
            partner=self.partner,
            status="Out for Delivery",
        )

    def tearDown(self):
        from django.core.cache import cache
        cache.clear()

    def test_idle_or_offline_driver_cannot_share_gps(self):
        # 1. Idle driver (no active assignment) rejected cleanly
        other_client = Client()
        other_client.force_login(self.other_driver_user)
        idle_dash = other_client.get(reverse("delivery:dashboard"))
        self.assertContains(idle_dash, 'data-can-share="false"')

        idle_res = other_client.post(
            reverse("delivery:api_location_update"),
            data='{"latitude": "26.4600", "longitude": "80.3300", "accuracy": 25}',
            content_type="application/json",
        )
        self.assertEqual(idle_res.status_code, 403)
        self.assertFalse(idle_res.json()["success"])

        # 2. Active driver who sets availability Offline is rejected and cleared
        self.partner.availability_status = "offline"
        self.partner.save(update_fields=["availability_status"])
        driver_client = Client()
        driver_client.force_login(self.driver_user)
        offline_res = driver_client.post(
            reverse("delivery:api_location_update"),
            data='{"latitude": "26.4600", "longitude": "80.3300", "accuracy": 20}',
            content_type="application/json",
        )
        self.assertEqual(offline_res.status_code, 403)
        self.partner.refresh_from_db()
        self.assertFalse(self.partner.is_sharing_location)

    def test_live_gps_update_eta_osrm_and_haversine_fallback_with_strict_rbac(self):
        from unittest.mock import MagicMock, patch

        driver_client = Client()
        driver_client.force_login(self.driver_user)

        # Coarse accuracy or out-of-range latitude rejected
        bad_coords = driver_client.post(
            reverse("delivery:api_location_update"),
            data='{"latitude": "120.0", "longitude": "80.33", "accuracy": 20}',
            content_type="application/json",
        )
        self.assertEqual(bad_coords.status_code, 400)

        coarse = driver_client.post(
            reverse("delivery:api_location_update"),
            data='{"latitude": "26.46", "longitude": "80.33", "accuracy": 9500}',
            content_type="application/json",
        )
        self.assertEqual(coarse.status_code, 400)

        # Mocked OSRM response computes exact road distance and ETA
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "code": "Ok",
            "routes": [{"distance": 3250.0, "duration": 480.0}],
        }
        with self.settings(ENABLE_LIVE_OSRM_IN_TESTS=True):
            with patch("delivery.tracking_service.requests.get", return_value=mock_resp):
                ok_res = driver_client.post(
                    reverse("delivery:api_location_update"),
                    data='{"latitude": "26.465000", "longitude": "80.315000", "accuracy": 18}',
                    content_type="application/json",
                )
        self.assertEqual(ok_res.status_code, 200)
        ok_data = ok_res.json()
        self.assertTrue(ok_data["is_sharing_location"])
        self.assertEqual(ok_data["assignments"][0]["distance_km"], "3.25")
        self.assertEqual(ok_data["assignments"][0]["eta_minutes"], 8)
        self.assertEqual(ok_data["assignments"][0]["route_provider"], "osrm")

        # Fallback to Haversine when OSRM fails cleanly
        from django.core.cache import cache
        cache.clear()
        with self.settings(ENABLE_LIVE_OSRM_IN_TESTS=True):
            with patch("delivery.tracking_service.requests.get", side_effect=TimeoutError("OSRM timeout")):
                fb_res = driver_client.post(
                    reverse("delivery:api_location_update"),
                    data='{"latitude": "26.466000", "longitude": "80.316000", "accuracy": 20}',
                    content_type="application/json",
                )
        self.assertEqual(fb_res.status_code, 200)
        self.assertEqual(fb_res.json()["assignments"][0]["route_provider"], "haversine_fallback")

        # Tracking API authorization matrix:
        track_url = reverse("delivery:api_order_track", kwargs={"order_id": self.order.id})
        anon = Client()
        self.assertEqual(anon.get(track_url).status_code, 401)

        stranger_c = Client()
        stranger_c.force_login(self.stranger)
        stranger_res = stranger_c.get(track_url)
        self.assertEqual(stranger_res.status_code, 404)
        self.assertNotIn("9988112233", stranger_res.content.decode("utf-8"))
        self.assertNotIn("Secret House No 7", stranger_res.content.decode("utf-8"))

        unassigned_c = Client()
        unassigned_c.force_login(self.other_driver_user)
        self.assertEqual(unassigned_c.get(track_url).status_code, 404)

        # Customer owner, assigned driver, and admin receive live map payload (no phone leaked)
        cust_c = Client()
        cust_c.force_login(self.customer)
        cust_res = cust_c.get(track_url)
        self.assertEqual(cust_res.status_code, 200)
        payload = cust_res.json()
        self.assertTrue(payload["tracking_active"])
        self.assertIsNotNone(payload["driver_location"])
        self.assertIsNotNone(payload["eta_minutes"])
        self.assertNotIn("9988112233", cust_res.content.decode("utf-8"))

        # Public track-order SSR must also redact PII for unauthorized viewers
        stranger_ssr = stranger_c.get(f"/track-order/?order_id={self.order.id}").content.decode("utf-8")
        self.assertNotIn("Secret House No 7", stranger_ssr)
        self.assertNotIn("tc-live-tracking-root", stranger_ssr)

        owner_ssr = cust_c.get(f"/track-order/?order_id={self.order.id}").content.decode("utf-8")
        self.assertIn("tc-live-tracking-root", owner_ssr)

        admin_c = Client()
        admin_c.force_login(self.admin_user)
        self.assertEqual(admin_c.get(track_url).status_code, 200)

        # Stale coordinates flagged clearly when older than 180s
        self.partner.refresh_from_db()
        self.partner.location_updated_at = timezone.now() - timezone.timedelta(minutes=5)
        self.partner.save(update_fields=["location_updated_at"])
        stale_payload = cust_c.get(track_url).json()
        self.assertTrue(stale_payload["is_stale"])
        self.assertIn("not refreshed recently", stale_payload["status_message"])

        # Completing delivery shuts down live location sharing cleanly
        driver_client.post(reverse("delivery:deliver_order", kwargs={"assignment_id": self.assignment.id}))
        self.partner.refresh_from_db()
        self.assertFalse(self.partner.is_sharing_location)
        self.assertIsNone(self.partner.current_latitude)
        after_done = cust_c.get(track_url).json()
        self.assertFalse(after_done["tracking_active"])
        self.assertTrue(after_done["is_terminal"])
        self.assertIsNone(after_done["driver_location"])
        self.assertIsNone(after_done["eta_minutes"])

    def test_start_delivery_redirects_with_gps_autostart_and_admin_shows_location(self):
        import json

        self.assignment.status = "Picked Up"
        self.assignment.save(update_fields=["status"])
        self.order.status = "Picked Up"
        self.order.save(update_fields=["status"])

        driver_client = Client()
        driver_client.force_login(self.driver_user)
        resp = driver_client.post(
            reverse("delivery:out_for_delivery", kwargs={"assignment_id": self.assignment.id})
        )
        self.assertEqual(resp.status_code, 302)
        self.assertIn("gps_autostart=1", resp["Location"])

        # Update partner location and verify Admin changelists show live GPS & timestamp
        driver_client.post(
            reverse("delivery:api_location_update"),
            data=json.dumps({"latitude": 26.462000, "longitude": 80.321000, "accuracy": 18}),
            content_type="application/json",
        )
        admin_c = Client()
        admin_c.force_login(self.admin_user)
        partner_list = admin_c.get("/admin/delivery/deliverypartner/")
        self.assertEqual(partner_list.status_code, 200)
        self.assertContains(partner_list, "26.462000")
        assign_list = admin_c.get("/admin/delivery/deliveryassignment/")
        self.assertEqual(assign_list.status_code, 200)
        self.assertContains(assign_list, "26.462000")

    def test_end_to_end_customer_address_order_driver_gps_and_completion_flow(self):
        import json
        from decimal import Decimal
        from orders.models import Cart, CartItem

        # Close setup assignment so new_order is the partner's sole active delivery
        self.assignment.status = "Delivered"
        self.assignment.save(update_fields=["status"])

        # 1. Customer saves an address with coordinates
        cust_c = Client()
        cust_c.force_login(self.customer)
        addr_resp = cust_c.post(
            "/api/customer/addresses/",
            data=json.dumps({
                "label": "Home",
                "full_name": "E2E Customer",
                "phone": "9876543210",
                "address_line": "108 Civil Lines",
                "landmark": "Near GPO",
                "city": "Kanpur",
                "state": "Uttar Pradesh",
                "pincode": "208001",
                "latitude": "26.470000",
                "longitude": "80.340000",
            }),
            content_type="application/json",
        )
        self.assertEqual(addr_resp.status_code, 201)
        addr_id = addr_resp.json()["address"]["id"]

        # 2. Customer places a COD test order using saved address
        from products.models import Category
        cat, _ = Category.objects.get_or_create(name="Daily Essentials", defaults={"slug": "daily-essentials", "is_active": True, "approval_status": "approved"})
        test_prod = Product.objects.create(
            name="E2E Test Bottle",
            category=cat.name,
            category_ref=cat,
            price=Decimal("149.00"),
            original_price=Decimal("160.00"),
            stock=10,
            is_active=True,
            approval_status="approved",
        )
        cart, _ = Cart.objects.get_or_create(user=self.customer)
        CartItem.objects.create(cart=cart, product=test_prod, quantity=1)
        order_resp = cust_c.post(
            "/orders/checkout/place-order/",
            data=json.dumps({
                "full_name": "E2E Customer",
                "phone": "9876543210",
                "address": "108 Civil Lines",
                "city": "Kanpur",
                "state": "Uttar Pradesh",
                "pincode": "208001",
                "payment_method": "COD",
                "delivery_address_id": addr_id,
            }),
            content_type="application/json",
        )
        self.assertEqual(order_resp.status_code, 201)
        new_order = Order.objects.get(pk=order_resp.json()["order_id"])

        # 3. Assign order to driver & verify driver sees assigned order on mobile dashboard
        new_assign = DeliveryAssignment.objects.create(
            order=new_order,
            partner=self.partner,
            status="Assigned",
            assigned_by=self.admin_user,
        )
        drv_c = Client()
        drv_c.force_login(self.driver_user)
        dash = drv_c.get(reverse("delivery:dashboard"))
        self.assertEqual(dash.status_code, 200)
        self.assertContains(dash, f"Order #{new_order.id}")
        self.assertContains(dash, "Open Store in Google Maps")
        self.assertNotContains(dash, "9876543210")
        self.assertNotContains(dash, "108 Civil Lines")
        self.assertNotContains(dash, "26.470000")

        dash_new = drv_c.get(f"{reverse('delivery:dashboard')}?tab=new")
        self.assertEqual(dash_new.status_code, 200)
        self.assertContains(dash_new, f"Order #{new_order.id}")
        self.assertNotContains(dash_new, "Call Customer")
        self.assertNotContains(dash_new, "Open in Google Maps")

        detail_resp = drv_c.get(reverse("delivery:order_detail", kwargs={"order_id": new_order.id}))
        self.assertEqual(detail_resp.status_code, 200)
        self.assertContains(detail_resp, "tc-driver-gps-panel")
        self.assertContains(detail_resp, "Open Store in Google Maps")
        self.assertNotContains(detail_resp, "Open Delivery Directions")
        self.assertNotContains(detail_resp, "26.470000")

        # 4. Driver accepts and picks up -> customer PII & directions unlock, then starts delivery -> ?gps_autostart=1
        drv_c.post(reverse("delivery:accept_order", kwargs={"assignment_id": new_assign.id}))
        drv_c.post(reverse("delivery:pickup_order", kwargs={"assignment_id": new_assign.id}))

        dash_picked = drv_c.get(reverse("delivery:dashboard"))
        self.assertEqual(dash_picked.status_code, 200)
        self.assertContains(dash_picked, "Call Customer")
        self.assertContains(dash_picked, "Navigate to Customer")
        self.assertContains(dash_picked, "Open in Google Maps")
        self.assertContains(
            dash_picked,
            "https://www.google.com/maps/search/?api=1&amp;query=",
        )
        self.assertContains(
            dash_picked,
            "https://www.google.com/maps/dir/?api=1&amp;destination=26.470000,80.340000&amp;travelmode=two-wheeler",
        )
        self.assertNotContains(dash_picked, "openstreetmap.org")

        detail_picked = drv_c.get(reverse("delivery:order_detail", kwargs={"order_id": new_order.id}))
        self.assertEqual(detail_picked.status_code, 200)
        self.assertContains(detail_picked, "Call Customer")
        self.assertContains(detail_picked, "Navigate to Customer")
        self.assertContains(detail_picked, "Open in Google Maps")
        self.assertContains(detail_picked, "Open Delivery Directions")
        self.assertContains(
            detail_picked,
            "https://www.google.com/maps/search/?api=1&amp;query=",
        )
        self.assertContains(detail_picked, "26.470000")
        self.assertNotContains(detail_picked, "openstreetmap.org")

        out_resp = drv_c.post(reverse("delivery:out_for_delivery", kwargs={"assignment_id": new_assign.id}))
        self.assertEqual(out_resp.status_code, 302)
        self.assertIn("gps_autostart=1", out_resp["Location"])

        # 5. GPS update sent -> Customer tracking receives location
        gps_resp = drv_c.post(
            reverse("delivery:api_location_update"),
            data=json.dumps({"latitude": 26.465000, "longitude": 80.335000, "accuracy": 15}),
            content_type="application/json",
        )
        self.assertEqual(gps_resp.status_code, 200)
        track_url = reverse("delivery:api_order_track", kwargs={"order_id": new_order.id})
        track_data = cust_c.get(track_url).json()
        self.assertTrue(track_data["tracking_active"])
        self.assertAlmostEqual(track_data["driver_location"]["latitude"], 26.465, places=3)

        # 6. Driver completes delivery -> tracking stops & clears live coords
        drv_c.post(reverse("delivery:deliver_order", kwargs={"assignment_id": new_assign.id}))
        self.partner.refresh_from_db()
        self.assertFalse(self.partner.is_sharing_location)
        self.assertIsNone(self.partner.current_latitude)
        done_track = cust_c.get(track_url).json()
        self.assertFalse(done_track["tracking_active"])
        self.assertTrue(done_track["is_terminal"])


class FulfillmentOpsAndPortalUITests(TestCase):
    """Tests for 1-click availability, standby GPS dispatch, real logo UI, pickup PIN, and customer call-driver data."""

    def setUp(self):
        from decimal import Decimal
        from django.core.cache import cache
        cache.clear()

        self.customer = User.objects.create_user(
            username="ops_cust",
            email="opscust@tipsycart.in",
            password="CustStrongPass!2026",
        )
        self.driver_user = User.objects.create_user(
            username="ops_driver",
            email="opsdriver@tipsycart.in",
            password="DriverStrongPass!2026",
        )
        self.partner = DeliveryPartner.objects.create(
            user=self.driver_user,
            full_name="Rohan Rider",
            phone="9876540011",
            email="opsdriver@tipsycart.in",
            vehicle_type="scooter",
            vehicle_number="UP 78 CD 9001",
            availability_status="available",
            is_active=True,
        )
        self.order = Order.objects.create(
            user=self.customer,
            full_name="Neha Verma",
            phone="9811223344",
            address="18 Kakadeo, Kanpur",
            city="Kanpur",
            state="Uttar Pradesh",
            pincode="208025",
            total_amount=Decimal("299.00"),
            payment_method="COD",
            status="Packed",
            delivery_latitude=Decimal("26.480000"),
            delivery_longitude=Decimal("80.300000"),
        )

    def tearDown(self):
        from django.core.cache import cache
        cache.clear()

    def test_driver_login_and_register_render_real_tipsycart_logo(self):
        login_res = self.client.get(reverse("delivery:login"))
        self.assertEqual(login_res.status_code, 200)
        self.assertContains(login_res, "tipsycart-logo.png")

        reg_res = self.client.get(reverse("delivery:register"))
        self.assertEqual(reg_res.status_code, 200)
        self.assertContains(reg_res, "tipsycart-logo.png")

    def test_dashboard_one_click_availability_api_updates_db_and_stops_gps(self):
        import json

        drv_c = Client()
        drv_c.force_login(self.driver_user)
        dash = drv_c.get(reverse("delivery:dashboard"))
        self.assertEqual(dash.status_code, 200)
        self.assertContains(dash, "tc-driver-status-switcher")

        # Non-driver caller forbidden
        cust_c = Client()
        cust_c.force_login(self.customer)
        cust_res = cust_c.post(
            reverse("delivery:api_availability_update"),
            data=json.dumps({"availability_status": "busy"}),
            content_type="application/json",
        )
        self.assertEqual(cust_res.status_code, 403)

        # Invalid status rejected
        bad_res = drv_c.post(
            reverse("delivery:api_availability_update"),
            data=json.dumps({"availability_status": "on_break"}),
            content_type="application/json",
        )
        self.assertEqual(bad_res.status_code, 400)

        # Switch to busy -> saved directly in DB
        busy_res = drv_c.post(
            reverse("delivery:api_availability_update"),
            data=json.dumps({"availability_status": "busy"}),
            content_type="application/json",
        )
        self.assertEqual(busy_res.status_code, 200)
        self.partner.refresh_from_db()
        self.assertEqual(self.partner.availability_status, "busy")

        # Switch to offline -> clears standby/live GPS
        self.partner.is_sharing_location = True
        self.partner.save(update_fields=["is_sharing_location"])
        off_res = drv_c.post(
            reverse("delivery:api_availability_update"),
            data=json.dumps({"availability_status": "offline"}),
            content_type="application/json",
        )
        self.assertEqual(off_res.status_code, 200)
        self.partner.refresh_from_db()
        self.assertEqual(self.partner.availability_status, "offline")
        self.assertFalse(self.partner.is_sharing_location)

    def test_idle_driver_standby_gps_enables_nearby_dispatch_while_preserving_privacy(self):
        import json
        from delivery.dispatch_service import dispatch_nearby_drivers, get_active_offers_for_partner

        drv_c = Client()
        drv_c.force_login(self.driver_user)

        # Standby check-in works when idle & available
        with self.settings(STORE_LATITUDE="26.483057", STORE_LONGITUDE="80.288212", DRIVER_DISPATCH_RADIUS_KM=5.0):
            standby_res = drv_c.post(
                reverse("delivery:api_standby_location_update"),
                data=json.dumps({"latitude": "26.483500", "longitude": "80.289000", "accuracy": 20}),
                content_type="application/json",
            )
            self.assertEqual(standby_res.status_code, 200)
            self.assertTrue(standby_res.json()["standby_active"])

            # Live customer tracking GPS still strictly rejects idle drivers
            live_res = drv_c.post(
                reverse("delivery:api_location_update"),
                data=json.dumps({"latitude": "26.483500", "longitude": "80.289000", "accuracy": 20}),
                content_type="application/json",
            )
            self.assertEqual(live_res.status_code, 403)
            self.partner.refresh_from_db()
            self.assertIsNone(self.partner.current_latitude)

            # Nearby auto-dispatch discovers driver via standby GPS
            disp = dispatch_nearby_drivers(self.order)
            self.assertEqual(disp["status"], "offered")
            self.assertEqual(disp["offered_count"], 1)
            offers = get_active_offers_for_partner(self.partner)
            self.assertEqual(len(offers), 1)
            self.assertEqual(offers[0]["order_id"], self.order.id)

    def test_order_tracking_api_exposes_driver_phone_only_while_active_and_pickup_pin(self):
        from delivery.dispatch_service import get_order_handover_pin

        assignment = DeliveryAssignment.objects.create(
            order=self.order,
            partner=self.partner,
            status="Accepted",
        )
        self.order.status = "Accepted"
        self.order.save(update_fields=["status"])

        drv_c = Client()
        drv_c.force_login(self.driver_user)

        # Wrong pickup PIN rejected
        bad_pick = drv_c.post(
            reverse("delivery:pickup_order", kwargs={"assignment_id": assignment.id}),
            {"pickup_pin": "0000"},
        )
        self.assertEqual(bad_pick.status_code, 302)
        assignment.refresh_from_db()
        self.assertEqual(assignment.status, "Accepted")

        # Valid pickup PIN succeeds
        pin = get_order_handover_pin(self.order)
        ok_pick = drv_c.post(
            reverse("delivery:pickup_order", kwargs={"assignment_id": assignment.id}),
            {"pickup_pin": pin},
        )
        self.assertEqual(ok_pick.status_code, 302)
        assignment.refresh_from_db()
        self.assertEqual(assignment.status, "Picked Up")

        # Out for Delivery -> customer sees driver phone in tracking API
        drv_c.post(reverse("delivery:out_for_delivery", kwargs={"assignment_id": assignment.id}))
        cust_c = Client()
        cust_c.force_login(self.customer)
        track_url = reverse("delivery:api_order_track", kwargs={"order_id": self.order.id})
        active_payload = cust_c.get(track_url).json()
        self.assertEqual(active_payload["driver"]["phone"], "9876540011")

        # Delivered -> terminal tracking hides driver details
        drv_c.post(reverse("delivery:deliver_order", kwargs={"assignment_id": assignment.id}))
        done_payload = cust_c.get(track_url).json()
        self.assertTrue(done_payload["is_terminal"])
        self.assertIsNone(done_payload["driver"])


class DriverUniquenessAndPortalTests(TestCase):
    def setUp(self):
        from delivery.forms import DeliveryPartnerRegistrationForm
        self.Form = DeliveryPartnerRegistrationForm
        self.existing_customer = User.objects.create_user(
            username="existing_cust_user",
            email="existingcust@tipsycart.in",
            password="StrongPassword!123",
        )

    def test_driver_registration_rejects_duplicate_phone_and_email(self):
        base_payload = {
            "full_name": "Deepak Yadav",
            "username": "driver_deepak1",
            "phone": "9876548899",
            "email": "unique.driver@tipsycart.in",
            "vehicle_type": "bike",
            "vehicle_number": "UP 78 AB 1234",
            "service_pincodes": "208025",
            "address": "Geeta Nagar, Kanpur",
            "password": "StrongDriver!2026",
            "confirm_password": "StrongDriver!2026",
        }
        form1 = self.Form(base_payload)
        self.assertTrue(form1.is_valid(), form1.errors)
        form1.save()

        # Duplicate normalized phone rejected
        dup_phone = dict(base_payload, username="driver_deepak2", phone="+91 98765-48899", email="other.driver@tipsycart.in")
        form2 = self.Form(dup_phone)
        self.assertFalse(form2.is_valid())
        self.assertIn("phone", form2.errors)

        # Duplicate driver email rejected (case-insensitive)
        dup_email = dict(base_payload, username="driver_deepak3", phone="9876548800", email="UNIQUE.DRIVER@tipsycart.in")
        form3 = self.Form(dup_email)
        self.assertFalse(form3.is_valid())
        self.assertIn("email", form3.errors)

        # Existing customer email rejected instead of creating duplicate User rows
        existing_user_email = dict(base_payload, username="driver_deepak4", phone="9876548801", email="existingcust@tipsycart.in")
        form4 = self.Form(existing_user_email)
        self.assertFalse(form4.is_valid())
        self.assertIn("email", form4.errors)

    def test_driver_phone_login_requires_exact_last_10_digits(self):
        from django.contrib.auth import authenticate
        user = User.objects.create_user(
            username="phone_driver",
            email="phonedriver@tipsycart.in",
            password="StrongDriver!2026",
        )
        DeliveryPartner.objects.create(
            user=user,
            full_name="Phone Driver",
            phone="+919988776655",
            is_active=True,
        )
        self.assertEqual(authenticate(username="9988776655", password="StrongDriver!2026"), user)
        self.assertIsNone(authenticate(username="1998877665", password="StrongDriver!2026"))
