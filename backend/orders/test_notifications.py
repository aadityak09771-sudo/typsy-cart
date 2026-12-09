from decimal import Decimal

from django.contrib.admin.sites import AdminSite
from django.contrib.auth import get_user_model
from django.test import RequestFactory, TestCase

from delivery.models import DeliveryAssignment, DeliveryPartner
from orders.admin import OrderAdmin
from orders.models import Order, OrderItem, PortalNotification
from orders.notifications import (
    notify_driver_assigned,
    notify_driver_nearby,
    notify_low_stock_for_order,
    notify_order_placed,
    notify_order_status_change,
)
from products.models import Category, Product
from staff_portal.models import StaffProfile

User = get_user_model()


class PortalNotificationTests(TestCase):
    def setUp(self):
        self.admin_user = User.objects.create_superuser(
            username="notif_admin",
            email="notif_admin@example.com",
            password="AdminPass!123",
        )
        self.customer_a = User.objects.create_user(
            username="cust_a",
            email="cust_a@example.com",
            password="CustPass!123",
            first_name="Aarav",
        )
        self.customer_b = User.objects.create_user(
            username="cust_b",
            email="cust_b@example.com",
            password="CustPass!123",
            first_name="Bhavna",
        )

        self.driver_user_a = User.objects.create_user(
            username="driver_a",
            email="driver_a@example.com",
            password="DriverPass!123",
        )
        self.partner_a = DeliveryPartner.objects.create(
            user=self.driver_user_a,
            full_name="Driver Alpha",
            phone="9876543210",
            is_active=True,
            availability_status="available",
        )

        self.driver_user_b = User.objects.create_user(
            username="driver_b",
            email="driver_b@example.com",
            password="DriverPass!123",
        )
        self.partner_b = DeliveryPartner.objects.create(
            user=self.driver_user_b,
            full_name="Driver Beta",
            phone="9876543211",
            is_active=True,
            availability_status="available",
        )

        self.order_staff_user = User.objects.create_user(
            username="order_staff",
            email="order_staff@example.com",
            password="StaffPass!123",
        )
        self.order_staff_profile = StaffProfile.objects.create(
            user=self.order_staff_user,
            full_name="Order Staff",
            email="order_staff@example.com",
            role="order_manager",
            can_view_orders=True,
            can_process_orders=True,
            is_active=True,
        )

        self.inv_staff_user = User.objects.create_user(
            username="inv_staff",
            email="inv_staff@example.com",
            password="StaffPass!123",
        )
        self.inv_staff_profile = StaffProfile.objects.create(
            user=self.inv_staff_user,
            full_name="Inventory Staff",
            email="inv_staff@example.com",
            role="inventory_manager",
            can_view_products=True,
            can_manage_inventory=True,
            can_view_orders=False,
            can_process_orders=False,
            can_pack_orders=True,
            is_active=True,
        )

        self.prod_staff_user = User.objects.create_user(
            username="prod_staff",
            email="prod_staff@example.com",
            password="StaffPass!123",
        )
        self.prod_staff_profile = StaffProfile.objects.create(
            user=self.prod_staff_user,
            full_name="Product Staff",
            email="prod_staff@example.com",
            role="product_manager",
            can_view_products=True,
            can_add_products=True,
            can_edit_products=True,
            can_pack_orders=False,
            is_active=True,
        )

        cat = Category.objects.create(name="Snacks", slug="snacks-notif")
        self.product = Product.objects.create(
            name="Chips Pack",
            category=cat,
            price=Decimal("100.00"),
            stock=25,
        )

        self.order = Order.objects.create(
            user=self.customer_a,
            full_name="Aarav Sharma",
            phone="9988776655",
            address="12 Mall Road",
            city="Kanpur",
            state="UP",
            pincode="208001",
            total_amount=Decimal("200.00"),
            payment_method="COD",
            status="Pending",
        )
        OrderItem.objects.create(
            order=self.order,
            product=self.product,
            product_name=self.product.name,
            price=Decimal("100.00"),
            quantity=2,
        )

    def test_authentication_and_role_authorization(self):
        res = self.client.get("/api/notifications/")
        self.assertEqual(res.status_code, 401)

        self.client.force_login(self.customer_a)
        self.assertEqual(self.client.get("/api/notifications/?role=admin").status_code, 403)
        self.assertEqual(self.client.get("/api/notifications/?role=driver").status_code, 403)
        self.assertEqual(self.client.get("/api/notifications/?role=staff").status_code, 403)
        self.assertEqual(self.client.get("/api/notifications/?role=customer").status_code, 200)

    def test_new_order_notifies_admin_and_authorized_staff_idempotently(self):
        notify_order_placed(self.order)
        # Calling a second time must not create duplicates
        notify_order_placed(self.order)

        admin_notifs = PortalNotification.objects.filter(recipient=self.admin_user, role="admin")
        self.assertEqual(admin_notifs.count(), 1)
        n = admin_notifs.first()
        self.assertEqual(n.title, "New Order Received!")
        self.assertIn(f"#{self.order.id}", n.message)
        self.assertIn("2 item(s)", n.message)
        self.assertEqual(n.action_url, f"/admin/orders/order/{self.order.id}/change/")

        # Order staff gets notified without customer phone
        staff_notifs = PortalNotification.objects.filter(recipient=self.order_staff_user, role="staff")
        self.assertEqual(staff_notifs.count(), 1)
        self.assertNotIn("9988776655", staff_notifs.first().message)

        # Inventory manager with can_pack_orders receives packing notification only (no phone/total)
        inv_notifs = PortalNotification.objects.filter(recipient=self.inv_staff_user, role="staff")
        self.assertEqual(inv_notifs.count(), 1)
        inv_n = inv_notifs.first()
        self.assertEqual(inv_n.title, "New Order – Items Ready for Packing")
        self.assertEqual(inv_n.action_url, "/staff/packing/")
        self.assertIn("Chips Pack x 2", inv_n.message)
        self.assertNotIn("9988776655", inv_n.message)
        self.assertNotIn("Aarav", inv_n.message)
        self.assertNotIn("200.00", inv_n.message)

        # Product manager without order/packing permissions receives 0 notifications
        prod_notifs = PortalNotification.objects.filter(recipient=self.prod_staff_user, role="staff")
        self.assertEqual(prod_notifs.count(), 0)

    def test_driver_assignment_accept_reject_and_privacy(self):
        assignment = DeliveryAssignment.objects.create(
            order=self.order,
            partner=self.partner_a,
            status="Assigned",
            assigned_by=self.admin_user,
        )
        notify_driver_assigned(assignment)

        driver_a_notifs = PortalNotification.objects.filter(recipient=self.driver_user_a, role="driver")
        self.assertEqual(driver_a_notifs.count(), 1)
        self.assertEqual(driver_a_notifs.first().title, "New Delivery Assigned!")
        self.assertEqual(driver_a_notifs.first().action_url, f"/delivery/orders/{self.order.id}/")
        self.assertEqual(PortalNotification.objects.filter(recipient=self.driver_user_b, role="driver").count(), 0)

        # Driver B cannot accept Driver A's assignment
        self.client.force_login(self.driver_user_b)
        bad_accept = self.client.post(
            f"/api/notifications/driver-action/{assignment.id}/",
            {"action": "accept"},
        )
        self.assertEqual(bad_accept.status_code, 404)

        # Driver A accepts assignment; duplicate accept returns 409
        self.client.force_login(self.driver_user_a)
        ok_accept = self.client.post(
            f"/api/notifications/driver-action/{assignment.id}/",
            {"action": "accept"},
        )
        self.assertEqual(ok_accept.status_code, 200)
        self.assertEqual(ok_accept.json()["redirect_url"], f"/delivery/orders/{self.order.id}/")
        assignment.refresh_from_db()
        self.assertEqual(assignment.status, "Accepted")

        dup_accept = self.client.post(
            f"/api/notifications/driver-action/{assignment.id}/",
            {"action": "accept"},
        )
        self.assertEqual(dup_accept.status_code, 409)

        # Admin was notified about driver acceptance
        self.assertTrue(
            PortalNotification.objects.filter(
                recipient=self.admin_user, role="admin", event_type="assignment_accepted"
            ).exists()
        )

    def test_driver_reject_requires_reason_and_notifies_admin(self):
        assignment = DeliveryAssignment.objects.create(
            order=self.order,
            partner=self.partner_a,
            status="Assigned",
            assigned_by=self.admin_user,
        )
        self.client.force_login(self.driver_user_a)

        missing_reason = self.client.post(
            f"/api/notifications/driver-action/{assignment.id}/",
            {"action": "reject"},
        )
        self.assertEqual(missing_reason.status_code, 400)

        ok_reject = self.client.post(
            f"/api/notifications/driver-action/{assignment.id}/",
            {"action": "reject", "rejection_reason": "Vehicle breakdown"},
        )
        self.assertEqual(ok_reject.status_code, 200)
        assignment.refresh_from_db()
        self.assertEqual(assignment.status, "Rejected")
        self.assertTrue(
            PortalNotification.objects.filter(
                recipient=self.admin_user, role="admin", event_type="assignment_rejected"
            ).exists()
        )

    def test_customer_status_nearby_privacy_and_read_unread(self):
        notify_order_status_change(self.order, "Confirmed")
        notify_order_status_change(self.order, "Out for Delivery")
        notify_driver_nearby(self.order, Decimal("0.80"))  # Too far (> 0.50 km) -> no notification
        notify_driver_nearby(self.order, Decimal("0.35"))  # Nearby -> notified once
        notify_driver_nearby(self.order, Decimal("0.20"))  # Duplicate prevented

        cust_a_notifs = PortalNotification.objects.filter(recipient=self.customer_a, role="customer")
        self.assertEqual(cust_a_notifs.count(), 3)
        self.assertEqual(cust_a_notifs.filter(event_type="driver_nearby").count(), 1)

        # Customer B cannot see or mark Customer A's notifications
        self.client.force_login(self.customer_b)
        feed_b = self.client.get("/api/notifications/?role=customer").json()
        self.assertEqual(feed_b["unread_count"], 0)
        self.assertEqual(len(feed_b["notifications"]), 0)

        first_id = cust_a_notifs.first().id
        self.assertEqual(self.client.post(f"/api/notifications/{first_id}/read/").status_code, 404)

        # Customer A marks one read, filters unread, then marks all read
        self.client.force_login(self.customer_a)
        mark_one = self.client.post(f"/api/notifications/{first_id}/read/").json()
        self.assertTrue(mark_one["ok"])
        self.assertEqual(mark_one["unread_count"], 2)

        unread_feed = self.client.get("/api/notifications/?role=customer&filter=unread").json()
        self.assertEqual(len(unread_feed["notifications"]), 2)

        mark_all = self.client.post("/api/notifications/read-all/", {"role": "customer"}).json()
        self.assertTrue(mark_all["ok"])
        self.assertEqual(mark_all["unread_count"], 0)

    def test_inventory_packing_queue_privacy_and_transitions(self):
        # Unauthorized staff (product_manager) cannot access packing queue or update status
        self.client.force_login(self.prod_staff_user)
        self.assertEqual(self.client.get("/staff/packing/").status_code, 403)
        self.assertEqual(
            self.client.post(f"/staff/packing/{self.order.id}/status/", {"status": "Processing"}).status_code,
            403,
        )

        # Inventory manager can access /staff/packing/, but NOT /staff/orders/, /staff/support/, or /admin/
        self.client.force_login(self.inv_staff_user)
        self.assertEqual(self.client.get("/staff/orders/").status_code, 403)
        self.assertEqual(self.client.get("/staff/support/").status_code, 403)
        self.assertEqual(self.client.get("/admin/").status_code, 302)

        pack_res = self.client.get("/staff/packing/")
        self.assertEqual(pack_res.status_code, 200)
        html = pack_res.content.decode("utf-8")
        self.assertIn(f"#{self.order.id}", html)
        self.assertIn("Chips Pack", html)
        # Sensitive customer/payment info must NEVER appear on /staff/packing/
        self.assertNotIn("Aarav Sharma", html)
        self.assertNotIn("9988776655", html)
        self.assertNotIn("12 Mall Road", html)
        self.assertNotIn("208001", html)
        self.assertNotIn("200.00", html)
        self.assertNotIn("COD", html)

        # Cannot jump directly Pending -> Packed
        self.client.post(f"/staff/packing/{self.order.id}/status/", {"status": "Packed"})
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, "Pending")

        # Valid transition: Pending -> Processing -> Packed
        self.client.post(f"/staff/packing/{self.order.id}/status/", {"status": "Processing"})
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, "Processing")

        self.client.post(f"/staff/packing/{self.order.id}/status/", {"status": "Packed"})
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, "Packed")

        # Admin receives packing-completed notification (order_packed)
        self.assertTrue(
            PortalNotification.objects.filter(
                recipient=self.admin_user,
                role="admin",
                order=self.order,
                event_type="order_packed",
            ).exists()
        )

    def test_admin_driver_assignment_requires_packed_status(self):
        self.client.force_login(self.admin_user)
        assign_url = f"/admin/orders/order/{self.order.id}/assign-delivery/"

        for blocked_status in ("Pending", "Processing", "Delivered", "Cancelled"):
            self.order.status = blocked_status
            self.order.save(update_fields=["status"])
            res = self.client.post(assign_url, {"partner_id": self.partner_a.id})
            self.assertEqual(res.status_code, 302)
            self.assertFalse(DeliveryAssignment.objects.filter(order=self.order).exists())

        self.order.status = "Packed"
        self.order.save(update_fields=["status"])
        ok_res = self.client.post(assign_url, {"partner_id": self.partner_a.id})
        self.assertEqual(ok_res.status_code, 302)
        self.assertTrue(
            DeliveryAssignment.objects.filter(
                order=self.order, partner=self.partner_a, status="Assigned"
            ).exists()
        )

    def test_admin_cancellation_restores_stock_once(self):
        initial_stock = self.product.stock
        self.product.stock = initial_stock - 2
        self.product.save(update_fields=["stock"])

        rf = RequestFactory()
        req = rf.post(f"/admin/orders/order/{self.order.id}/change/")
        req.user = self.admin_user
        from django.contrib.messages.storage.fallback import FallbackStorage

        setattr(req, "session", self.client.session)
        setattr(req, "_messages", FallbackStorage(req))

        order_admin = OrderAdmin(Order, AdminSite())
        self.order.status = "Cancelled"
        order_admin.save_model(req, self.order, form=None, change=True)

        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, initial_stock)

        # Saving again while already Cancelled must NOT double-restore stock
        order_admin.save_model(req, self.order, form=None, change=True)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, initial_stock)

    def test_low_stock_notification_deduplicated_while_unread(self):
        self.product.stock = 8
        self.product.save(update_fields=["stock"])
        notify_low_stock_for_order(self.order)

        qs = PortalNotification.objects.filter(
            recipient=self.admin_user, role="admin", event_type="low_stock"
        )
        self.assertEqual(qs.count(), 1)
        self.assertIn("8 unit(s)", qs.first().message)

        # Second checkout while alert is unread must NOT create duplicate alert
        order2 = Order.objects.create(
            user=self.customer_a,
            full_name="Aarav Sharma",
            phone="9988776655",
            address="12 Mall Road",
            city="Kanpur",
            state="UP",
            pincode="208001",
            total_amount=Decimal("200.00"),
            payment_method="COD",
            status="Pending",
        )
        OrderItem.objects.create(
            order=order2,
            product=self.product,
            product_name=self.product.name,
            price=Decimal("100.00"),
            quantity=2,
        )
        self.product.stock = 6
        self.product.save(update_fields=["stock"])
        notify_low_stock_for_order(order2)
        self.assertEqual(qs.count(), 1)

        # Once marked read, a new low-stock checkout can alert again
        qs.update(is_read=True)
        order3 = Order.objects.create(
            user=self.customer_a,
            full_name="Aarav Sharma",
            phone="9988776655",
            address="12 Mall Road",
            city="Kanpur",
            state="UP",
            pincode="208001",
            total_amount=Decimal("200.00"),
            payment_method="COD",
            status="Pending",
        )
        OrderItem.objects.create(
            order=order3,
            product=self.product,
            product_name=self.product.name,
            price=Decimal("100.00"),
            quantity=2,
        )
        self.product.stock = 4
        self.product.save(update_fields=["stock"])
        notify_low_stock_for_order(order3)
        self.assertEqual(qs.count(), 2)

    def test_inventory_short_quantity_blocks_packed_and_notifies_admin(self):
        self.client.force_login(self.inv_staff_user)
        self.client.post(f"/staff/packing/{self.order.id}/status/", {"status": "Processing"})
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, "Processing")

        issue_res = self.client.post(
            f"/staff/packing/{self.order.id}/issue/",
            {
                "product_name": "Chips Pack",
                "ordered_quantity": 2,
                "available_quantity": 1,
                "note": "1 packet damaged",
            },
        )
        self.assertEqual(issue_res.status_code, 302)

        admin_issue = PortalNotification.objects.filter(
            recipient=self.admin_user,
            role="admin",
            order=self.order,
            event_type="packing_issue",
        ).first()
        self.assertIsNotNone(admin_issue)
        self.assertIn("ordered 2, available 1", admin_issue.message)
        self.assertNotIn("9988776655", admin_issue.message)
        self.assertNotIn("Aarav", admin_issue.message)

        # Marking Packed must be blocked while unresolved packing issue remains
        self.client.post(f"/staff/packing/{self.order.id}/status/", {"status": "Packed"})
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, "Processing")

    def test_staff_product_submission_approval_and_rejection_notifications(self):
        from products.models import Category, Product
        from products.services.catalog_service import (
            approve_product_submission,
            create_submitted_product,
            reject_product_submission,
        )

        cat = Category.objects.create(name="Snacks Approved", slug="snacks-approved", is_active=True, approval_status="approved")
        p1 = create_submitted_product(
            submitted_by_user=self.prod_staff_user,
            data={
                "name": "Staff Masala Chips",
                "category_id": cat.id,
                "price": "50.00",
                "stock": 15,
                "description": "Crispy",
            },
        )
        self.assertEqual(p1.approval_status, "pending")
        self.assertFalse(p1.is_active)

        req_notif = PortalNotification.objects.filter(
            recipient=self.admin_user, role="admin", event_type="product_approval_request"
        ).first()
        self.assertIsNotNone(req_notif)
        self.assertEqual(req_notif.action_url, "/admin/approvals/")

        approve_product_submission(self.admin_user, p1)
        self.assertTrue(
            PortalNotification.objects.filter(
                recipient=self.prod_staff_user, role="staff", event_type="product_approved"
            ).exists()
        )

        p2 = create_submitted_product(
            submitted_by_user=self.prod_staff_user,
            data={
                "name": "Staff Rejected Chips",
                "category_id": cat.id,
                "price": "60.00",
                "stock": 10,
                "description": "Crispy",
            },
        )
        reject_product_submission(self.admin_user, p2, "Missing label")
        rej_notif = PortalNotification.objects.filter(
            recipient=self.prod_staff_user, role="staff", event_type="product_rejected"
        ).first()
        self.assertIsNotNone(rej_notif)
        self.assertIn("Missing label", rej_notif.message)

    def test_complete_e2e_cart_order_packing_dispatch_pickup_gps_delivery(self):
        import json
        from django.test import override_settings
        from django.utils import timezone
        from delivery.dispatch_service import respond_to_delivery_offer
        from products.models import Category, Product

        cat = Category.objects.create(name="E2E Cat", slug="e2e-cat", is_active=True, approval_status="approved")
        prod = Product.objects.create(
            name="E2E Juice",
            category=cat,
            price=Decimal("120.00"),
            stock=20,
            is_active=True,
            approval_status="approved",
        )

        now = timezone.now()
        self.partner_a.current_latitude = Decimal("26.456000")
        self.partner_a.current_longitude = Decimal("80.335000")
        self.partner_a.location_updated_at = now
        self.partner_a.save(update_fields=["current_latitude", "current_longitude", "location_updated_at"])

        self.partner_b.current_latitude = Decimal("26.458000")
        self.partner_b.current_longitude = Decimal("80.336000")
        self.partner_b.location_updated_at = now
        self.partner_b.save(update_fields=["current_latitude", "current_longitude", "location_updated_at"])

        with override_settings(
            STORE_LATITUDE="26.449900",
            STORE_LONGITUDE="80.331900",
            DRIVER_DISPATCH_RADIUS_KM=5.0,
        ):
            # 1-3. Customer logs in, adds to cart, places order
            self.client.force_login(self.customer_a)
            add_res = self.client.post(
                "/orders/cart/add/",
                data=json.dumps({"product_id": prod.id, "quantity": 2}),
                content_type="application/json",
            )
            self.assertEqual(add_res.status_code, 200)

            with self.captureOnCommitCallbacks(execute=True):
                place_res = self.client.post(
                    "/orders/checkout/place-order/",
                    data=json.dumps({
                        "full_name": "Aarav Sharma",
                        "phone": "9988776655",
                        "address": "12 Mall Road",
                        "city": "Kanpur",
                        "state": "Uttar Pradesh",
                        "pincode": "208001",
                        "delivery_latitude": "26.470000",
                        "delivery_longitude": "80.340000",
                        "payment_method": "COD",
                    }),
                    content_type="application/json",
                )
            self.assertIn(place_res.status_code, (200, 201))
            order_id = place_res.json()["order_id"]

            # 4-6. Customer, Admin, and Inventory Manager all received notifications
            self.assertTrue(
                PortalNotification.objects.filter(
                    recipient=self.customer_a, role="customer", order_id=order_id, event_type="order_placed"
                ).exists()
            )
            self.assertTrue(
                PortalNotification.objects.filter(
                    recipient=self.admin_user, role="admin", order_id=order_id, event_type="new_order"
                ).exists()
            )
            self.assertTrue(
                PortalNotification.objects.filter(
                    recipient=self.inv_staff_user, role="staff", order_id=order_id, event_type="staff_packing_new_order"
                ).exists()
            )

            # 7-8. Inventory Manager processes -> Packed -> Nearby Driver A offered
            self.client.force_login(self.inv_user if hasattr(self, "inv_user") else self.inv_staff_user)
            self.client.post(f"/staff/packing/{order_id}/status/", {"status": "Processing"})
            self.client.post(f"/staff/packing/{order_id}/status/", {"status": "Packed"})
            self.assertTrue(
                PortalNotification.objects.filter(
                    recipient=self.driver_user_a, role="driver", order_id=order_id, event_type="delivery_offer"
                ).exists()
            )

            # 9. Driver A accepts; competing Driver B cannot claim
            ok_a, _d_a, code_a = respond_to_delivery_offer(self.partner_a, order_id, "accept")
            self.assertTrue(ok_a)
            self.assertEqual(code_a, 200)
            ok_b, _d_b, code_b = respond_to_delivery_offer(self.partner_b, order_id, "accept")
            self.assertFalse(ok_b)
            self.assertEqual(code_b, 409)

            # 10-14. Pickup -> Out for Delivery -> GPS -> Customer Track -> Delivered
            asgn = DeliveryAssignment.objects.get(order_id=order_id, partner=self.partner_a)
            self.client.force_login(self.driver_user_a)
            with self.captureOnCommitCallbacks(execute=True):
                self.client.post(f"/delivery/assignment/{asgn.id}/pickup/")
                self.client.post(f"/delivery/assignment/{asgn.id}/out-for-delivery/")

            gps_res = self.client.post(
                "/delivery/api/location/update/",
                {"latitude": "26.463000", "longitude": "80.337000", "accuracy": "12"},
            )
            self.assertEqual(gps_res.status_code, 200)

            self.client.force_login(self.customer_a)
            track_res = self.client.get(f"/orders/api/track/{order_id}/")
            self.assertEqual(track_res.status_code, 200)
            self.assertTrue(track_res.json()["tracking_active"])

            self.client.force_login(self.driver_user_a)
            with self.captureOnCommitCallbacks(execute=True):
                self.client.post(f"/delivery/assignment/{asgn.id}/deliver/")

            self.assertTrue(
                PortalNotification.objects.filter(
                    recipient=self.admin_user, role="admin", order_id=order_id, event_type="order_delivered"
                ).exists()
            )
            self.assertTrue(
                PortalNotification.objects.filter(
                    recipient=self.customer_a, role="customer", order_id=order_id, event_type="order_delivered"
                ).exists()
            )

    def test_customer_vs_admin_notification_ui_separation(self):
        # Customer sees simple bell + Order Updates without Mute/Chime/Mark-all-read controls
        self.client.force_login(self.customer_a)
        cust_html = self.client.get("/").content.decode("utf-8")
        self.assertIn('id="tc-notif-bell-btn"', cust_html)
        self.assertIn('role: "customer"', cust_html)
        self.assertIn("Order Updates", cust_html)
        self.assertNotIn('id="tc-notif-mute-btn"', cust_html)
        self.assertNotIn('id="tc-notif-vol-select"', cust_html)
        self.assertNotIn('id="tc-notif-mark-all-btn"', cust_html)

        # Admin retains Mute, Chime volume selector, and Mark all read controls
        self.client.force_login(self.admin_user)
        admin_html = self.client.get("/admin/").content.decode("utf-8")
        self.assertIn('id="tc-notif-bell-btn"', admin_html)
        self.assertIn('role: "admin"', admin_html)
        self.assertIn('id="tc-notif-mute-btn"', admin_html)
        self.assertIn('id="tc-notif-vol-select"', admin_html)
        self.assertIn('id="tc-notif-mark-all-btn"', admin_html)
