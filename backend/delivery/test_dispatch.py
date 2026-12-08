from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone

from delivery.dispatch_service import (
    check_and_handle_expired_offers,
    dispatch_nearby_drivers,
    get_order_dispatch_summary,
    respond_to_delivery_offer,
)
from delivery.models import DeliveryAssignment, DeliveryPartner
from orders.models import Order, OrderItem, PortalNotification
from products.models import Category, Product
from staff_portal.models import StaffProfile

User = get_user_model()


@override_settings(
    STORE_LATITUDE="26.449900",
    STORE_LONGITUDE="80.331900",
    DRIVER_DISPATCH_RADIUS_KM=5.0,
    DRIVER_DISPATCH_TIMEOUT_SECONDS=120,
)
class AutomaticNearbyDispatchTests(TestCase):
    def setUp(self):
        self.admin_user = User.objects.create_superuser(
            username="disp_admin",
            email="disp_admin@example.com",
            password="AdminPass!123",
        )
        self.customer = User.objects.create_user(
            username="disp_cust",
            email="disp_cust@example.com",
            password="CustPass!123",
        )
        self.inv_user = User.objects.create_user(
            username="disp_inv",
            email="disp_inv@example.com",
            password="StaffPass!123",
        )
        self.inv_staff = StaffProfile.objects.create(
            user=self.inv_user,
            full_name="Packing Staff",
            email="disp_inv@example.com",
            role="inventory_manager",
            can_pack_orders=True,
            is_active=True,
        )

        now = timezone.now()
        # Nearby online fresh GPS (~1.1 km from store)
        self.driver_a_user = User.objects.create_user(username="drv_a", password="Pass!12345")
        self.partner_a = DeliveryPartner.objects.create(
            user=self.driver_a_user,
            full_name="Nearby Driver A",
            phone="9000000001",
            is_active=True,
            availability_status="available",
            current_latitude=Decimal("26.458000"),
            current_longitude=Decimal("80.335000"),
            location_updated_at=now,
        )

        # Second nearby online fresh GPS (~1.5 km from store)
        self.driver_b_user = User.objects.create_user(username="drv_b", password="Pass!12345")
        self.partner_b = DeliveryPartner.objects.create(
            user=self.driver_b_user,
            full_name="Nearby Driver B",
            phone="9000000002",
            is_active=True,
            availability_status="available",
            current_latitude=Decimal("26.460000"),
            current_longitude=Decimal("80.340000"),
            location_updated_at=now,
        )

        # Offline nearby driver (must be excluded)
        self.driver_offline_user = User.objects.create_user(username="drv_off", password="Pass!12345")
        self.partner_offline = DeliveryPartner.objects.create(
            user=self.driver_offline_user,
            full_name="Offline Driver",
            phone="9000000003",
            is_active=True,
            availability_status="offline",
            current_latitude=Decimal("26.452000"),
            current_longitude=Decimal("80.333000"),
            location_updated_at=now,
        )

        # Stale-GPS driver (must be excluded)
        self.driver_stale_user = User.objects.create_user(username="drv_stale", password="Pass!12345")
        self.partner_stale = DeliveryPartner.objects.create(
            user=self.driver_stale_user,
            full_name="Stale GPS Driver",
            phone="9000000004",
            is_active=True,
            availability_status="available",
            current_latitude=Decimal("26.452000"),
            current_longitude=Decimal("80.333000"),
            location_updated_at=now - timedelta(minutes=15),
        )

        # Far driver (>20 km away, must be excluded)
        self.driver_far_user = User.objects.create_user(username="drv_far", password="Pass!12345")
        self.partner_far = DeliveryPartner.objects.create(
            user=self.driver_far_user,
            full_name="Far Driver",
            phone="9000000005",
            is_active=True,
            availability_status="available",
            current_latitude=Decimal("26.700000"),
            current_longitude=Decimal("80.600000"),
            location_updated_at=now,
        )

        cat = Category.objects.create(name="Beverages", slug="bev-dispatch")
        self.product = Product.objects.create(
            name="Sparkling Water",
            category=cat,
            price=Decimal("80.00"),
            stock=20,
        )
        self.order = Order.objects.create(
            user=self.customer,
            full_name="Priya Verma",
            phone="9811223344",
            address="44 Civil Lines",
            city="Kanpur",
            state="UP",
            pincode="208001",
            total_amount=Decimal("160.00"),
            payment_method="COD",
            status="Pending",
        )
        OrderItem.objects.create(
            order=self.order,
            product=self.product,
            product_name=self.product.name,
            price=Decimal("80.00"),
            quantity=2,
        )

    def test_packed_order_triggers_nearby_offers_and_excludes_offline_stale_far_drivers(self):
        # Non-Packed orders must NEVER trigger dispatch
        for bad_status in ("Pending", "Processing", "Cancelled", "Delivered"):
            self.order.status = bad_status
            self.order.save(update_fields=["status"])
            res = dispatch_nearby_drivers(self.order)
            self.assertEqual(res["status"], "ineligible")

        # Inventory Manager moves Pending -> Processing -> Packed
        self.order.status = "Pending"
        self.order.save(update_fields=["status"])
        self.client.force_login(self.inv_user)
        self.client.post(f"/staff/packing/{self.order.id}/status/", {"status": "Processing"})
        self.client.post(f"/staff/packing/{self.order.id}/status/", {"status": "Packed"})
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, "Packed")

        # Only Partner A and Partner B received delivery_offer
        offered_users = set(
            PortalNotification.objects.filter(
                order=self.order, role="driver", event_type="delivery_offer"
            ).values_list("recipient_id", flat=True)
        )
        self.assertEqual(offered_users, {self.driver_a_user.id, self.driver_b_user.id})

        # Driver A dashboard shows offer card without customer PII
        self.client.force_login(self.driver_a_user)
        dash_html = self.client.get("/delivery/dashboard/").content.decode("utf-8")
        self.assertIn("Nearby Order Offers", dash_html)
        self.assertIn(f"Order #{self.order.id}", dash_html)
        self.assertNotIn("9811223344", dash_html)
        self.assertNotIn("44 Civil Lines", dash_html)
        self.assertNotIn("Priya Verma", dash_html)

    def test_first_driver_acceptance_wins_and_prevents_second_driver_claim(self):
        self.order.status = "Packed"
        self.order.save(update_fields=["status"])
        dispatch_nearby_drivers(self.order)

        # Driver A accepts first via portal endpoint
        self.client.force_login(self.driver_a_user)
        res_a = self.client.post(f"/delivery/offers/{self.order.id}/respond/", {"action": "accept"})
        self.assertEqual(res_a.status_code, 302)

        self.order.refresh_from_db()
        self.assertEqual(self.order.status, "Accepted")
        assignment = DeliveryAssignment.objects.get(order=self.order)
        self.assertEqual(assignment.partner, self.partner_a)
        self.assertEqual(assignment.status, "Accepted")

        # Driver B tries to accept the same order -> blocked (409), no second assignment
        ok_b, _data_b, code_b = respond_to_delivery_offer(self.partner_b, self.order.id, "accept")
        self.assertFalse(ok_b)
        self.assertEqual(code_b, 409)
        self.assertEqual(DeliveryAssignment.objects.filter(order=self.order).count(), 1)
        self.assertEqual(DeliveryAssignment.objects.get(order=self.order).partner, self.partner_a)

        # Unassigned Driver B cannot view order detail
        self.client.force_login(self.driver_b_user)
        self.assertEqual(self.client.get(f"/delivery/orders/{self.order.id}/").status_code, 404)

    def test_rejection_and_timeout_fallback_and_manual_admin_assign(self):
        self.order.status = "Packed"
        self.order.save(update_fields=["status"])
        dispatch_nearby_drivers(self.order)

        # Driver A rejects offer
        ok_rej, _data, code = respond_to_delivery_offer(self.partner_a, self.order.id, "reject", "Busy")
        self.assertTrue(ok_rej)
        self.assertEqual(code, 200)

        # Simulate Driver B offer expiration
        offer_b = PortalNotification.objects.get(
            recipient=self.driver_b_user, order=self.order, event_type="delivery_offer"
        )
        offer_b.metadata["expires_at"] = (timezone.now() - timedelta(seconds=10)).isoformat()
        offer_b.save(update_fields=["metadata"])

        expired = check_and_handle_expired_offers(self.order)
        self.assertEqual(expired, 1)
        self.assertTrue(
            PortalNotification.objects.filter(
                recipient=self.admin_user,
                role="admin",
                order=self.order,
                event_type="dispatch_timeout",
            ).exists()
        )

        # Manual Admin assignment fallback still works while Order is Packed
        summary = get_order_dispatch_summary(self.order)
        self.assertEqual(len(summary["offered_drivers"]), 2)
        self.client.force_login(self.admin_user)
        assign_res = self.client.post(
            f"/admin/orders/order/{self.order.id}/assign-delivery/",
            {"partner_id": self.partner_a.id},
        )
        self.assertEqual(assign_res.status_code, 302)
        self.assertTrue(
            DeliveryAssignment.objects.filter(order=self.order, partner=self.partner_a, status="Assigned").exists()
        )

    def test_no_nearby_driver_notifies_admin(self):
        DeliveryPartner.objects.update(availability_status="offline")
        self.order.status = "Packed"
        self.order.save(update_fields=["status"])

        res = dispatch_nearby_drivers(self.order)
        self.assertEqual(res["status"], "no_nearby_drivers")
        self.assertTrue(
            PortalNotification.objects.filter(
                recipient=self.admin_user,
                role="admin",
                order=self.order,
                event_type="dispatch_no_driver",
            ).exists()
        )

    def test_expired_offer_processed_via_admin_notification_polling_without_duplicate(self):
        self.order.status = "Packed"
        self.order.save(update_fields=["status"])
        dispatch_nearby_drivers(self.order)

        # Force all pending offers to be expired
        for off in PortalNotification.objects.filter(
            order=self.order, role="driver", event_type="delivery_offer"
        ):
            off.metadata["expires_at"] = (timezone.now() - timedelta(seconds=15)).isoformat()
            off.save(update_fields=["metadata"])

        # Unauthenticated & unauthorized customer polls still blocked
        self.assertEqual(self.client.get("/api/notifications/?role=admin").status_code, 401)
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get("/api/notifications/?role=admin").status_code, 403)

        # Admin polls /api/notifications/?role=admin without opening order/driver pages
        cache.delete("tc:dispatch_expiry_throttle")
        self.client.force_login(self.admin_user)
        poll_1 = self.client.get("/api/notifications/?role=admin")
        self.assertEqual(poll_1.status_code, 200)
        data_1 = poll_1.json()
        self.assertTrue(
            any(n["event_type"] == "dispatch_timeout" for n in data_1["notifications"])
        )

        # All offers marked expired
        statuses = list(
            PortalNotification.objects.filter(
                order=self.order, role="driver", event_type="delivery_offer"
            ).values_list("metadata__offer_status", flat=True)
        )
        self.assertTrue(all(s == "expired" for s in statuses))

        # Repeated polling (even after throttle expires) does not create duplicate timeout alerts
        cache.delete("tc:dispatch_expiry_throttle")
        poll_2 = self.client.get("/api/notifications/?role=admin")
        self.assertEqual(poll_2.status_code, 200)
        self.assertEqual(
            PortalNotification.objects.filter(
                recipient=self.admin_user,
                role="admin",
                order=self.order,
                event_type="dispatch_timeout",
            ).count(),
            1,
        )

    def test_valid_accepted_offer_is_not_expired_on_poll(self):
        self.order.status = "Packed"
        self.order.save(update_fields=["status"])
        dispatch_nearby_drivers(self.order)

        ok, _data, code = respond_to_delivery_offer(self.partner_a, self.order.id, "accept")
        self.assertTrue(ok)
        self.assertEqual(code, 200)

        # Even if expires_at timestamp is now in the past, accepted offer stays accepted
        offer_a = PortalNotification.objects.get(
            recipient=self.driver_a_user, order=self.order, event_type="delivery_offer"
        )
        offer_a.metadata["expires_at"] = (timezone.now() - timedelta(seconds=15)).isoformat()
        offer_a.save(update_fields=["metadata"])

        cache.delete("tc:dispatch_expiry_throttle")
        self.client.force_login(self.admin_user)
        self.assertEqual(self.client.get("/api/notifications/?role=admin").status_code, 200)

        offer_a.refresh_from_db()
        self.assertEqual(offer_a.metadata.get("offer_status"), "accepted")
        self.assertFalse(
            PortalNotification.objects.filter(
                recipient=self.admin_user,
                role="admin",
                order=self.order,
                event_type="dispatch_timeout",
            ).exists()
        )

    def test_store_pickup_to_customer_navigation_privacy_and_gps_stop(self):
        self.order.delivery_latitude = Decimal("26.470000")
        self.order.delivery_longitude = Decimal("80.340000")
        self.order.status = "Packed"
        self.order.save(update_fields=["delivery_latitude", "delivery_longitude", "status"])

        dispatch_nearby_drivers(self.order)
        ok, _data, code = respond_to_delivery_offer(self.partner_a, self.order.id, "accept")
        self.assertTrue(ok)
        self.assertEqual(code, 200)
        assignment = DeliveryAssignment.objects.get(order=self.order, partner=self.partner_a)

        # Before Pickup: Store navigation visible, customer address/phone/GPS hidden
        self.client.force_login(self.driver_a_user)
        pre_detail = self.client.get(f"/delivery/orders/{self.order.id}/").content.decode("utf-8")
        self.assertIn("Open Store in Google Maps", pre_detail)
        self.assertIn("26.449900,80.331900", pre_detail)
        self.assertNotIn("44 Civil Lines", pre_detail)
        self.assertNotIn("9811223344", pre_detail)
        self.assertNotIn("26.470000", pre_detail)

        # Confirm Pickup
        pickup_res = self.client.post(f"/delivery/assignment/{assignment.id}/pickup/")
        self.assertEqual(pickup_res.status_code, 302)
        assignment.refresh_from_db()
        self.assertEqual(assignment.status, "Picked Up")

        # Duplicate pickup blocked
        self.client.post(f"/delivery/assignment/{assignment.id}/pickup/")
        assignment.refresh_from_db()
        self.assertEqual(assignment.status, "Picked Up")

        # After Pickup: customer address, phone, GPS & Google Maps unlocked
        post_detail = self.client.get(f"/delivery/orders/{self.order.id}/").content.decode("utf-8")
        self.assertIn("44 Civil Lines", post_detail)
        self.assertIn("9811223344", post_detail)
        self.assertIn("26.470000", post_detail)
        self.assertIn("https://www.google.com/maps/dir/?api=1&amp;destination=26.470000,80.340000&amp;travelmode=two-wheeler", post_detail)

        # Unassigned Driver B still blocked
        self.client.force_login(self.driver_b_user)
        self.assertEqual(self.client.get(f"/delivery/orders/{self.order.id}/").status_code, 404)

        # Start delivery -> GPS update -> Deliver -> GPS stopped & blocked
        self.client.force_login(self.driver_a_user)
        self.client.post(f"/delivery/assignment/{assignment.id}/out-for-delivery/")
        gps_ok = self.client.post(
            "/delivery/api/location/update/",
            {"latitude": "26.462000", "longitude": "80.336000", "accuracy": "15"},
        )
        self.assertEqual(gps_ok.status_code, 200)

        self.client.post(f"/delivery/assignment/{assignment.id}/deliver/")
        self.partner_a.refresh_from_db()
        self.assertFalse(self.partner_a.is_sharing_location)
        gps_after = self.client.post(
            "/delivery/api/location/update/",
            {"latitude": "26.463000", "longitude": "80.337000", "accuracy": "15"},
        )
        self.assertEqual(gps_after.status_code, 403)
