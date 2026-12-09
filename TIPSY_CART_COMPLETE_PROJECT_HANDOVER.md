# TIPSY CART — COMPLETE PROJECT HANDOVER

**Production Domain:** `https://tipsycart.in`  
**Service Area:** Kanpur, Uttar Pradesh, India  
**Working Branch:** `feat/navbar-seo-handover` (branched from `main` after `7b6c56a`)  
**Last Updated:** 2026-12-09

---

## 1. Project Overview & Business Purpose
TipsyCart (`tipsycart.in`) is a Kanpur-based online e-commerce platform built with Django for ordering everyday essentials, groceries, fresh cuts, personal care, beauty & cosmetics, apparel, and household products. It includes a multi-portal operations stack: Customer Storefront, Django Admin Panel, Restricted Staff Portal (with Inventory Packing Queue), Vendor/Seller Portal, and Mobile-First Delivery Partner (Driver) Portal with live GPS tracking.

## 2. Website URL & Domain
- **Primary Canonical URL:** `https://tipsycart.in` (configured via `CUSTOM_DOMAIN` / `SITE_URL` / `CANONICAL_BASE_URL` in `backend/config/settings.py`).
- **Support Email:** `support@tipsycart.in` (`SUPPORT_EMAIL` / `CONTACT_RECIPIENT_EMAIL`).
- **Social Profile:** `https://www.instagram.com/tipsycart7/`.

## 3. Complete Technology Stack
- **Backend:** Python 3, Django (`>=5.1,<7.0`), Django REST Framework (`>=3.15.0`), Gunicorn (`>=21.0.0`), WhiteNoise (`>=6.6.0`).
- **Frontend (Web):** Django Server-Side Rendered (SSR) HTML Templates + Vanilla JavaScript + CSS3 + Leaflet.js (interactive maps) + Web Audio API (in-app sound chimes).
- **Mobile App Directory (Pre-existing Separate Workspace Folder):** `tipsy-cart-app/` (Expo / React Native, untouched in backend tasks).
- **Database:** PostgreSQL in production (`psycopg[binary]`, `dj-database-url` via `DATABASE_URL`), SQLite locally when `DATABASE_URL` is unset.
- **Media Storage:** Cloudinary (`cloudinary`, `django-cloudinary-storage`) in production when credentials are set; `FileSystemStorage` locally.
- **Transactional Email & OTP:** Resend (`resend>=2.0.0`) / SMTP fallback.
- **Excel Product Import:** `openpyxl>=3.1.0`, `Pillow>=10.0.0`.

## 4. Frontend Architecture
- **Base Template:** `backend/Homepage/templates/home/base.html` (header, location modal, search autocomplete, cart drawer, notification widget, mobile bottom nav, footer).
- **Storefront Pages:** `backend/Homepage/templates/home/*.html` (`index.html`, `shop.html`, `categories.html`, `product_detail.html`, `checkout.html`, `cart.html`, `wishlist.html`, `track_order.html`, `about.html`, `contact.html`, `faqs.html`, `help_center.html`, `returns_refunds.html`, `shipping_delivery.html`, `privacy_policy.html`, `terms_conditions.html`, `search.html`).
- **Portal Templates:**
  - Admin overrides: `backend/templates/admin/` (`base_site.html`, `index.html`, `approval_queue.html`, `inventory_dashboard.html`, `analytics_dashboard.html`, etc.)
  - Driver Portal: `backend/templates/delivery/` (`base_delivery.html`, `dashboard.html`, `order_detail.html`, `login.html`, `register.html`, `profile.html`)
  - Staff Portal: `backend/staff_portal/templates/staff_portal/` (`base.html`, `dashboard.html`, `packing.html`, `orders.html`, `products.html`, etc.)
  - Vendor Portal: `backend/vendors/templates/vendors/` (`base.html`, etc.)
  - Shared Notification Widget: `backend/templates/includes/notification_widget.html`.

## 5. Backend Architecture
Modular Django project under `backend/`:
- `config/`: `settings.py`, `urls.py`, `wsgi.py`, `asgi.py`.
- `Homepage/`: Public storefront views, SEO utilities (`seo_utils.py`), context processors, banners/offers (`HeroBanner`, `DayWiseOffer`, `PromoBannerCard`, `StoreSetting`).
- `accounts/`: Customer authentication, Email OTP, `CustomerAddress`, `WishlistItem`, `PushDevice`, `AdminMFASettings`, `AutoAdminBackend`.
- `products/`: `Category`, `Subcategory`, `Product`, `ProductVariant`, `ProductColour`, `ProductSize`, `ProductVariantImage`, `SearchSynonym`, `catalog_service.py`, `admin_views.py`, `api_views.py`.
- `orders/`: `Cart`, `CartItem`, `Order`, `OrderItem`, `Coupon`, `CouponRedemption`, `PortalNotification`, `notifications.py`, `notification_views.py`, `views.py`, `guest_views.py`, `admin.py`.
- `delivery/`: `DeliveryPartner`, `DeliveryAssignment`, `OrderStatusHistory`, `tracking_service.py`, `dispatch_service.py`, `views.py`, `admin.py`.
- `staff_portal/`: `StaffProfile`, `permissions.py`, `services.py`, `views.py`, `api_views.py`.
- `vendors/`: `VendorProfile`, `Shop`, `views.py`, `api_views.py`.

## 6. Database Structure & Important Models
- **`products.Category` / `Subcategory`**: `name`, `slug`, `image`, `is_active`, `approval_status`, `show_on_homepage`, `display_order`, `homepage_display_order`.
- **`products.Product` / `ProductVariant`**: `name`, `price`, `original_price`, `stock` (`PositiveIntegerField`), `is_available`, `is_active`, `approval_status`, `submitted_by`, `vendor`, `category_ref`, `subcategory_ref`.
- **`orders.Order` / `OrderItem`**: `user` (nullable for guest), `full_name`, `phone`, `address`, `city`, `state`, `pincode`, `delivery_latitude`, `delivery_longitude`, `delivery_address_ref`, `total_amount`, `discount_amount`, `coupon`, `payment_method` (`COD`, `UPI`, `Pending`), `status`.
- **`orders.PortalNotification`**: `recipient` (FK User), `role` (`admin`, `driver`, `customer`, `staff`), `event_type`, `event_key` (unique), `order`, `title`, `message`, `action_url`, `metadata` (JSON), `is_read`, `read_at`, `created_at`.
- **`delivery.DeliveryPartner` / `DeliveryAssignment` / `OrderStatusHistory`**: Driver availability (`available`, `busy`, `offline`), live GPS (`current_latitude`, `current_longitude`, `location_accuracy_meters`, `location_updated_at`, `is_sharing_location`), assignment status, distance/ETA cache, audit trail.
- **`staff_portal.StaffProfile`**: `role` (`product_manager`, `order_manager`, `inventory_manager`, `customer_support`, `custom`), granular flags (`can_view_products`, `can_add_products`, `can_edit_products`, `can_manage_inventory`, `can_create_categories`, `can_view_orders`, `can_process_orders`, `can_pack_orders`, `can_view_customer_support`).

## 7. Complete Folder Structure
- `backend/config/` — Django project settings & root routing
- `backend/Homepage/` — Storefront, SEO, banners, offers, sitemap/robots
- `backend/accounts/` — Customer auth, OTP, saved addresses, wishlist, MFA
- `backend/products/` — Catalog, variants, search synonyms, admin approvals
- `backend/orders/` — Cart, checkout, coupons, orders, `PortalNotification`
- `backend/delivery/` — Driver portal, live GPS tracking, automatic nearby dispatch
- `backend/staff_portal/` — Staff portal & restricted `/staff/packing/` queue
- `backend/vendors/` — Vendor portal & APIs
- `backend/templates/` — Admin, Driver, and shared widget templates
- `backend/staticfiles/` — Collected static assets for WhiteNoise
- `tipsy-cart-app/` — Pre-existing mobile app source (separate)

## 8. Frontend Routes & Purposes
- `/` — Homepage (hero, all active categories, offers, top category carousels, GEO/AEO overview)
- `/categories/` — All active categories & subcategories directory
- `/shop/` — SSR catalog listing with category/subcategory/price/sort filters
- `/search/` — Multilingual/synonym search results (`noindex, follow`)
- `/product/<id>/` & `/products/<id>/` — Product detail page with variants & JSON-LD
- `/about/`, `/contact/`, `/faqs/`, `/help-center/`, `/returns-refunds/`, `/shipping-delivery/`, `/privacy-policy/`, `/terms-conditions/` — Public info & policy pages
- `/checkout/`, `/cart/`, `/wishlist/`, `/track-order/` — Shopping & order tracking
- `/login/`, `/register/`, `/dashboard/` — Customer login, registration, dashboard
- `/admin/login/`, `/admin/` — Django Admin & custom approval/inventory/analytics dashboards
- `/staff/login/`, `/staff/dashboard/`, `/staff/packing/`, `/staff/orders/`, `/staff/products/`, `/staff/support/` — Staff Portal
- `/vendor/login/`, `/vendor/dashboard/`, `/vendor/products/`, `/vendor/orders/` — Vendor Portal
- `/delivery/login/`, `/delivery/register/`, `/delivery/dashboard/`, `/delivery/orders/<id>/`, `/delivery/profile/` (aliases `/driver/...`) — Driver Portal
- `/robots.txt`, `/sitemap.xml`, `/health/` — Crawl & health endpoints

## 9. Backend API Endpoints & Purposes
- `/api/notifications/` (`GET`), `/api/notifications/<id>/read/` (`POST`), `/api/notifications/read-all/` (`POST`), `/api/notifications/driver-action/<assignment_id>/` (`POST`) — Role-scoped real-time notification polling & driver actions.
- `/api/customer/addresses/`, `/api/customer/wishlist/`, `/api/location/select/`, `/api/location/reverse-geocode/` — Customer saved addresses, wishlist, and location modal APIs.
- `/orders/cart/add/`, `/orders/cart/remove/`, `/orders/checkout/place-order/` — Cart & COD/online order placement.
- `/delivery/api/location/update/`, `/delivery/api/location/stop/`, `/orders/api/track/<order_id>/` — Driver live GPS ingestion & Customer live tracking polling.
- `/api/admin/`, `/api/staff/`, `/api/vendor/` — DRF APIs for Admin submission review, Staff portal, and Vendor portal.
- `/api/search/`, `/api/search/suggestions/` — Search autocomplete.

## 10. Customer Login & Registration Workflow
- Routes: `/login/`, `/register/`, `/accounts/...`.
- Supports email/username + password and Email OTP verification via Resend (`accounts.services.email_service`), rate-limited login security (`auth_security.py`), and session authentication.

## 11. Admin Login & Admin Panel Features
- Route: `/admin/login/` -> `/admin/` (supports optional Admin MFA via `/admin/mfa/setup/` & `/admin/mfa/verify/`).
- Features: Order management, `assign_delivery_view` (enforces `order.status == "Packed"`), `cancel_assignment_view`, Admin cancellation stock restoration (`save_model`), Product/Category/Subcategory Approval Queue (`/admin/approvals/`), Inventory Dashboard (`/admin/inventory/`), Analytics (`/admin/analytics/`), Coupons, Day-Wise Offers, Hero Banners, Promo Cards, Staff & Vendor account creation, and Admin Notification Bell (Mute, Chime Volume, Mark All Read, Pulse).

## 12. Staff Login & Staff Panel Features
- Created exclusively by Admin via `/admin/staff_portal/staffprofile/` (`is_staff=False`).
- Logs in at `/staff/login/` (or invitation setup `/staff/setup-password/<token>/`).
- Role presets: `product_manager`, `order_manager`, `inventory_manager` (`can_manage_inventory=True`, `can_pack_orders=True`, `can_view_orders=False`, `can_process_orders=False`), `customer_support`, `custom`.
- Restricted `/staff/packing/` queue shows ONLY Order ID, preparation status, product name, variant/SKU, quantity, packing instructions, and **Report Short Qty / Issue** (zero customer phone, address, or payment details).

## 13. Delivery Partner Login & Driver Panel Features
- Logs in at `/delivery/login/` (or `/driver/login/`); registers at `/delivery/register/` (Admin activates).
- Mobile-first dashboard (`/delivery/dashboard/`) with Online/Busy/Offline toggle, **Nearby Order Offers** cards (Accept/Reject), Store Pickup navigation (`Open Store in Google Maps`), Pickup confirmation, post-pickup Customer address/phone/Google Maps unlock, `Start Delivery` -> `watchPosition` GPS sharing, `Delivered`, and `Delivery Failed`.

## 14. Role-Based Authentication & Permissions
- `AutoAdminBackend` (`accounts/backends.py`), `@staff_required(*perms)` (`staff_portal/permissions.py`), `@delivery_partner_required` (`delivery/views.py`), and `resolve_portal_role()` (`orders/notifications.py`).
- Strict horizontal & vertical isolation: Customers cannot access Admin/Driver/Staff notifications or another customer's orders/addresses; Drivers cannot view unassigned orders or customer PII before Pickup; `inventory_manager` cannot access `/staff/orders/`, `/staff/support/`, or `/admin/`.

## 15. Product & Category Management
- Staff/Vendor product submissions enter `approval_status="pending"` (`is_active=False`) and trigger Admin `"New Product Approval Request"` notifications.
- Admin approves/rejects via `/admin/approvals/` or `/api/admin/`, notifying the submitting Staff member (`Product Approved` / `Product Rejected`).
- Stock updates atomically at checkout via `select_for_update().order_by("id")` and restores atomically (`F("stock") + qty`) on Customer or Admin cancellation.

## 16. Complete List of Existing Categories (Observed in Local DB — 12 Active Approved)
1. Apparel & Fashion (`apparel-fashion`)
2. Beauty & Cosmetics (`beauty-cosmetics`)
3. Daily Essentials (`daily-essentials`)
4. Gajak & Chikki (`gajak-chikki`)
5. Groceries (`groceries`)
6. Mobile Accessories (`mobile-accessories`)
7. Period Care (`period-care`)
8. Personal Care (`personal-care`)
9. Plastic Items (`plastic-items`)
10. Safety (`safety`)
11. Sweets & Confectionery (`sweets-confectionery`)
12. Tipsy Fresh Cuts (`tipsy-fresh-cuts`)

*(Note: Production PostgreSQL on Render may contain 20+ active approved categories; `home()` now dynamically queries all `is_active=True, approval_status="approved"` categories without `show_on_homepage` filtering.)*

## 17. Cart & Checkout Workflow
- Frontend `common.js` syncs cart badge + local/backend cart and displays top toast `"Product added to cart successfully!"` with `cart_add` chime.
- Checkout (`checkout.js` -> `/orders/checkout/place-order/`) validates stock with `select_for_update()`, applies coupons (`Coupon` / `CouponRedemption`), deducts stock, creates `Order` + `OrderItem`, plays `order_success` chime once, and dispatches Admin, Inventory Packing, Low Stock, and Customer notifications.

## 18. Payment Gateway Integration
- Supports **Cash on Delivery (`COD`)** and **UPI / Online Payment (`Razorpay`)** workflows already wired in `orders/` (`RAZORPAY_*` if configured in env) — preserved untouched.

## 19. Complete Order Lifecycle
`Pending` → `Confirmed` → `Processing` (Packing) → `Packed` (triggers Automatic Nearby Driver Dispatch) → `Assigned` / `Accepted` → `Picked Up` (unlocks customer address/phone/Google Maps for Driver) → `Out for Delivery` (live `watchPosition` GPS) → `Delivered` (or `Delivery Failed` / `Cancelled` with atomic stock restoration).

## 20. Order Assignment & Delivery Workflow
- **Automatic Nearby Dispatch (`delivery/dispatch_service.py`):** On `Packed`, finds active `available` drivers with fresh GPS (`<= 180s`) within `DRIVER_DISPATCH_RADIUS_KM` of `(STORE_LATITUDE, STORE_LONGITUDE)`. First driver to accept wins atomically (`select_for_update()`). Expired/rejected/no-driver cases notify Admin for manual fallback (`/admin/orders/order/<id>/assign-delivery/`, gated on `order.status == "Packed"`).

## 21. Notification System
- **Database-backed (`PortalNotification`)** with unique `event_key` idempotency.
- **Polling:** Authenticated `GET /api/notifications/?role=<role>&since_id=<id>` every 7 seconds when visible (paused when hidden), plus 5s cache-throttled offer expiry checks for Admin/Driver polls.
- **Sound:** Web Audio API (`notifications.js` -> `window.TipsyCartSound`) with distinct tones (`cart_add`, `order_success`, `new_order`, `staff_packing_new_order`, `delivery_offer`, default).
- **UI Separation:** Customer dropdown shows clean `"Order Updates"` without Mute/Volume/Mark-all-read controls; Admin/Staff/Driver retain full controls + unread pulse.

## 22. External Integrations
- **Cloudinary:** Media hosting (`CLOUDINARY_*`).
- **Resend:** Transactional OTP & contact emails (`RESEND_API_KEY`).
- **OpenStreetMap / Leaflet & OSRM:** Map tiles (`MAP_TILE_URL`), Nominatim geocoding (`GEOCODING_PROVIDER`), and free OSRM road-distance/ETA routing (`router.project-osrm.org`) with Haversine fallback.
- **Google Maps Directions URL:** Free universal URL (`https://www.google.com/maps/dir/?api=1&destination=...&travelmode=two-wheeler`), no paid API key required.

## 23. Environment Variable Names (No Secret Values)
`RENDER`, `RENDER_SERVICE_ID`, `RENDER_INSTANCE_ID`, `RENDER_EXTERNAL_HOSTNAME`, `DJANGO_DEBUG`, `DJANGO_SECRET_KEY`, `SECRET_KEY`, `CUSTOM_DOMAIN`, `SITE_URL`, `CANONICAL_BASE_URL`, `DATABASE_URL`, `DATABSE_URL`, `ADMIN_MFA_REQUIRED_BY_DEFAULT`, `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, `CLOUDINARY_API_SECRET`, `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `RESEND_API_KEY`, `DEFAULT_FROM_EMAIL`, `SUPPORT_EMAIL`, `CONTACT_RECIPIENT_EMAIL`, `OTP_EXPIRY_SECONDS`, `OTP_RESEND_COOLDOWN_SECONDS`, `OTP_MAX_ATTEMPTS`, `MAP_TILE_URL`, `MAP_ATTRIBUTION`, `GEOCODING_PROVIDER`, `GEOCODING_API_KEY`, `GEOCODING_USER_AGENT`, `STORE_LATITUDE`, `STORE_LONGITUDE`, `DRIVER_DISPATCH_RADIUS_KM`, `DRIVER_DISPATCH_TIMEOUT_SECONDS`.

## 24. Hosting & Deployment Configuration
- Hosted on **Render** (`RENDER` detection in `settings.py`), served by **Gunicorn** + **WhiteNoise** (`CompressedStaticFilesStorage`), canonical domain `tipsycart.in`.

## 25. Existing Live Website Features
- Dynamic categories & sub-category carousels, SSR shop & search with synonym support, variable product colour/size swatches, Day-Wise Offers, First-Order offers, saved addresses & interactive map pin picker, COD/Razorpay checkout, live order tracking map, Driver/Staff/Vendor/Admin portals, and in-app notifications.

## 26. Changes Implemented in This Task (Branch `feat/navbar-seo-handover`)
- **Desktop Navbar Cleanup:** Removed `Home`, `Categories`, `Shop`, `About Us`, `Contact` links from Desktop `<nav class="site-nav" aria-label="Main navigation">` in `home/base.html` while keeping logo (`/`), location selector, search, notifications, wishlist, cart, My Orders, Account, and leaving Mobile Bottom Navigation completely untouched.
- **All Active Categories on Desktop Homepage:** Updated `home()` in `Homepage/views.py` to fetch all `is_active=True, approval_status="approved"` categories without `show_on_homepage` filtering.
- **Technical SEO & GEO/AEO:** Added `Disallow: /staff/` and `Disallow: /vendor/` to `robots_txt`, added `BreadcrumbList` + `FAQPage` JSON-LD and crawlable Kanpur Q&A + internal links to `index.html`.
- **Inactive Claim Audit:** Verified 0 WhatsApp ordering or 30-min/female-only claims in `Homepage/templates/home/*.html`.

## 27. Exact Files Created / Modified in This Task
- Modified: `backend/Homepage/templates/home/base.html`
- Modified: `backend/Homepage/templates/home/index.html`
- Modified: `backend/Homepage/views.py`
- Modified: `backend/Homepage/tests.py`
- Created: `TIPSY_CART_COMPLETE_PROJECT_HANDOVER.md`

## 28. SEO Implementation Details
- `seo_utils.py` generates `OnlineStore` + `WebSite` (`SearchAction`) JSON-LD globally, dynamic `Product` + `Offer`/`AggregateOffer` JSON-LD, and `BreadcrumbList` on Shop/Category/Product/About/Contact/Homepage.
- `robots.txt` allows public storefront & policy pages, disallows `/admin/`, `/accounts/`, `/dashboard/`, `/driver/`, `/delivery/`, `/staff/`, `/vendor/`, `/checkout/`, `/cart/`, `/login/`, `/register/`, `/track-order/`, `/api/`, and points to `https://tipsycart.in/sitemap.xml`.
- `sitemap.xml` dynamically lists public pages, non-empty approved categories/subcategories, and active approved products on `https://tipsycart.in`.

## 29. Google Search Console Pending Actions (Manual)
- Verify domain property `https://tipsycart.in` in Google Search Console (not yet performed by agent).
- Submit `https://tipsycart.in/sitemap.xml`.
- Inspect & request indexing for `/`, `/categories/`, `/shop/`, `/about/`, `/contact/`, `/faqs/`, and top category/product URLs.
- Validate Rich Results (`OnlineStore`, `Product`, `BreadcrumbList`, `FAQPage`) and monitor Core Web Vitals & Coverage reports.

## 30. Known Bugs & Unresolved Issues
- `StoreSetting.announcement_text` model default in `Homepage/models.py` still contains legacy `"30-45 min"` text (not rendered on customer homepage, left untouched to avoid an unnecessary DB migration).
- Browser Web Audio chimes require one user interaction (`pointerdown`/`touchstart`/`keydown`) to unlock `AudioContext` due to browser autoplay policies.
- Pre-existing local modification in `tipsy-cart-app/src/app/(tabs)/index.tsx` remains uncommitted outside `backend/`.

## 31. Remaining Development Tasks
- Configure `STORE_LATITUDE` and `STORE_LONGITUDE` in Render environment variables for production Automatic Nearby Driver Dispatch.
- Optional future: WhatsApp Business Cloud API integration (Stage 2, deferred pending Meta credentials), Web Push with VAPID keys + HTTPS service worker, per-item `OrderItem.short_quantity` schema if partial fulfillment is needed later.

## 32. How to Run Locally
```powershell
cd c:\Users\lenovo\Downloads\TipsyCart_Django_Project
backend\venv\Scripts\python.exe backend\manage.py migrate
backend\venv\Scripts\python.exe backend\manage.py runserver 127.0.0.1:8000
```

## 33. Build & Testing Commands
```powershell
backend\venv\Scripts\python.exe backend\manage.py check
backend\venv\Scripts\python.exe backend\manage.py makemigrations --check --dry-run
backend\venv\Scripts\python.exe backend\manage.py collectstatic --noinput
backend\venv\Scripts\python.exe backend\manage.py test Homepage.tests orders.test_notifications delivery.test_dispatch --verbosity=2
```

## 34. Important Technical Warnings & Dependencies
- Always preserve `CUSTOM_DOMAIN=tipsycart.in` so `sitemap.xml`, `robots.txt`, and canonical tags never leak `onrender.com`.
- Never commit `.env`, `db.sqlite3`, or `tipsy-cart-app/src/app/(tabs)/index.tsx` unintentionally.
- On Windows with local proxy `GIT_SSL_CAINFO`, use `git -c http.sslBackend=openssl push` if Schannel reports `SEC_E_UNTRUSTED_ROOT`.

---

## NEXT CHATGPT CONTINUATION CONTEXT
> TipsyCart (`https://tipsycart.in`) is a production Django + DRF + WhiteNoise + PostgreSQL/Cloudinary e-commerce platform serving Kanpur, UP. It has five portals: Customer Storefront (`/`), Django Admin (`/admin/`), Staff Portal (`/staff/login/`, including restricted `inventory_manager` `/staff/packing/` queue), Vendor Portal (`/vendor/login/`), and mobile-first Driver Portal (`/delivery/login/`). Already implemented: atomic checkout stock locking (`select_for_update`), `PortalNotification` real-time 7s polling + Web Audio chimes (with Customer vs Admin UI separation), `can_pack_orders` packing workflow (`Pending -> Processing -> Packed` + short-qty reporting), Automatic Nearby Driver Dispatch (`delivery/dispatch_service.py` with first-accept-wins locking & 5s-throttled offer expiry), Store Pickup -> post-pickup Customer navigation unlock, live `watchPosition` GPS + Leaflet tracking, Desktop Navbar cleanup (`feat/navbar-seo-handover`), dynamic active categories on Desktop Homepage, and Technical SEO/GEO/AEO (`sitemap.xml`, `robots.txt`, `OnlineStore`/`WebSite`/`Product`/`BreadcrumbList`/`FAQPage` schemas). Pending: setting `STORE_LATITUDE`/`STORE_LONGITUDE` on Render, manual Google Search Console sitemap submission (`https://tipsycart.in/sitemap.xml`), and optional future WhatsApp Cloud API / Web Push.
