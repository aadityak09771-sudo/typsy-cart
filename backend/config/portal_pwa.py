"""
Shared utilities, endpoints, icons, manifests, and scoped service workers
for TipsyCart's three private operational PWAs: Vendor, Driver, and Picker.

Security model:
- Public customer storefront pages never include or advertise private portal manifests.
- Only server-authorized portal sessions receive `portal_pwa` template context.
- Scoped service workers never cache authenticated HTML, JSON APIs, CSRF tokens,
  or private order/inventory/customer data.
- Manifests and service worker scripts send strict no-cache and noindex headers and
  derive a release version token from deployment environment variables so updates
  propagate automatically after every deployment.
"""

from __future__ import annotations

from functools import lru_cache
import io
import json
import os
import re
import time

from django.conf import settings
from django.http import Http404, HttpResponse
from django.views.decorators.http import require_GET
from PIL import Image, ImageDraw


_BOOT_VERSION = str(int(time.time()))


def get_pwa_release_version() -> str:
    """Return a cache-safe deploy identifier for manifest icon URLs and SW cache names."""
    raw = (
        os.getenv("RENDER_GIT_COMMIT")
        or os.getenv("RENDER_DEPLOY_ID")
        or os.getenv("SOURCE_VERSION")
        or _BOOT_VERSION
    )
    cleaned = re.sub(r"[^A-Za-z0-9_-]", "", str(raw).strip())
    return (cleaned[:12] or _BOOT_VERSION)


PORTAL_PWA_SPECS = {
    "vendor": {
        "key": "vendor",
        "name": "TipsyCart Vendor",
        "short_name": "TC Vendor",
        "description": "Private partner shop, catalog, and order management portal for TipsyCart vendors.",
        "id": "/vendor/",
        "start_url": "/vendor/dashboard/",
        "scope": "/vendor/",
        "manifest_path": "/vendor/manifest.webmanifest",
        "sw_path": "/vendor/sw.js",
        "icon_prefix": "/vendor/icons",
        "theme_color": "#a51655",
        "background_color": "#ffffff",
        "accent_rgb": (165, 22, 85),
        "bg_tint_rgb": (253, 242, 248),
        "login_path": "/vendor/login/",
    },
    "driver": {
        "key": "driver",
        "name": "TipsyCart Driver",
        "short_name": "TC Driver",
        "description": "Private delivery dispatch, pickup, and live delivery portal for TipsyCart drivers.",
        "id": "/delivery/",
        "start_url": "/delivery/dashboard/",
        "scope": "/delivery/",
        "manifest_path": "/delivery/manifest.webmanifest",
        "sw_path": "/delivery/sw.js",
        "icon_prefix": "/delivery/icons",
        "theme_color": "#0f2544",
        "background_color": "#fdf8fa",
        "accent_rgb": (15, 37, 68),
        "bg_tint_rgb": (239, 246, 255),
        "login_path": "/delivery/login/",
    },
    "picker": {
        "key": "picker",
        "name": "TipsyCart Picker",
        "short_name": "TC Picker",
        "description": "Private store operations and order packing queue portal for TipsyCart pickers.",
        "id": "/staff/packing/",
        "start_url": "/staff/packing/",
        "scope": "/staff/",
        "manifest_path": "/staff/picker.webmanifest",
        "sw_path": "/staff/sw.js",
        "icon_prefix": "/staff/icons",
        "theme_color": "#0f766e",
        "background_color": "#f8fafc",
        "accent_rgb": (15, 118, 110),
        "bg_tint_rgb": (240, 253, 250),
        "login_path": "/staff/login/?next=/staff/packing/",
    },
}


def _apply_private_noindex_headers(response: HttpResponse, *, no_store: bool) -> HttpResponse:
    response["X-Robots-Tag"] = "noindex, nofollow, noarchive"
    if no_store:
        response["Cache-Control"] = "private, no-cache, no-store, must-revalidate"
        response["Pragma"] = "no-cache"
    else:
        response["Cache-Control"] = "public, max-age=86400"
    return response


def get_portal_pwa_client_config(portal_key: str) -> dict | None:
    spec = PORTAL_PWA_SPECS.get(portal_key)
    if not spec:
        return None
    version = get_pwa_release_version()
    prefix = spec["icon_prefix"]
    return {
        "key": spec["key"],
        "name": spec["name"],
        "short_name": spec["short_name"],
        "theme_color": spec["theme_color"],
        "manifest_url": f"{spec['manifest_path']}?v={version}",
        "sw_url": f"{spec['sw_path']}?v={version}",
        "scope": spec["scope"],
        "icon_192_url": f"{prefix}/icon-192.png?v={version}",
        "apple_icon_url": f"{prefix}/apple-touch-icon.png?v={version}",
        "version": version,
    }


def portal_pwa_context(request) -> dict:
    """
    Expose `portal_pwa` ONLY when the request is inside a private portal scope AND
    the corresponding server-side role decorator has already authorized the user.
    """
    user = getattr(request, "user", None)
    if not user or not getattr(user, "is_authenticated", False) or not getattr(user, "is_active", False):
        return {"portal_pwa": None}

    path = getattr(request, "path", "") or "/"

    if path.startswith("/vendor/"):
        vendor = getattr(request, "vendor_profile", None)
        if vendor is not None and getattr(vendor, "is_account_active", False):
            return {"portal_pwa": get_portal_pwa_client_config("vendor")}
        return {"portal_pwa": None}

    if path.startswith("/delivery/"):
        partner = getattr(request, "delivery_partner", None)
        if partner is not None and getattr(partner, "is_active", False):
            return {"portal_pwa": get_portal_pwa_client_config("driver")}
        return {"portal_pwa": None}

    if path.startswith("/staff/"):
        staff_profile = getattr(request, "staff_profile", None)
        if (
            staff_profile is not None
            and getattr(staff_profile, "is_active", False)
            and getattr(staff_profile, "can_pack_orders", False)
        ):
            return {"portal_pwa": get_portal_pwa_client_config("picker")}
        return {"portal_pwa": None}

    return {"portal_pwa": None}


@require_GET
def portal_manifest_view(request, portal_key: str) -> HttpResponse:
    """Serve the isolated Web App Manifest for Vendor, Driver, or Picker PWA."""
    spec = PORTAL_PWA_SPECS.get(portal_key)
    if not spec:
        raise Http404("Unknown portal manifest.")

    version = get_pwa_release_version()
    prefix = spec["icon_prefix"]
    manifest = {
        "id": spec["id"],
        "name": spec["name"],
        "short_name": spec["short_name"],
        "description": spec["description"],
        "start_url": spec["start_url"],
        "scope": spec["scope"],
        "display": "standalone",
        "orientation": "portrait-primary",
        "background_color": spec["background_color"],
        "theme_color": spec["theme_color"],
        "categories": ["business", "productivity"],
        "icons": [
            {
                "src": f"{prefix}/icon-192.png?v={version}",
                "sizes": "192x192",
                "type": "image/png",
                "purpose": "any",
            },
            {
                "src": f"{prefix}/icon-512.png?v={version}",
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "any",
            },
            {
                "src": f"{prefix}/icon-maskable-512.png?v={version}",
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "maskable",
            },
        ],
    }
    resp = HttpResponse(
        json.dumps(manifest),
        content_type="application/manifest+json; charset=utf-8",
    )
    return _apply_private_noindex_headers(resp, no_store=True)


@require_GET
def portal_sw_view(request, portal_key: str) -> HttpResponse:
    """
    Serve a strictly scoped Service Worker for each private portal.
    Never caches authenticated HTML, JSON APIs, login/logout pages, or private data.
    """
    spec = PORTAL_PWA_SPECS.get(portal_key)
    if not spec:
        raise Http404("Unknown portal service worker.")

    version = get_pwa_release_version()
    scope = spec["scope"]
    key = spec["key"]
    portal_name = spec["name"]
    theme_color = spec["theme_color"]
    cache_prefix = f"tipsycart-{key}-pwa-"
    cache_name = f"{cache_prefix}v{version}"

    offline_html = (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        f"<meta name='theme-color' content='{theme_color}'>"
        f"<title>Offline | {portal_name}</title>"
        "<style>body{margin:0;min-height:100vh;display:flex;align-items:center;"
        "justify-content:center;padding:24px;font-family:-apple-system,BlinkMacSystemFont,"
        "'Segoe UI',Roboto,sans-serif;background:#f8fafc;color:#0f172a;}"
        ".card{max-width:380px;width:100%;background:#fff;border:1px solid #e2e8f0;"
        "border-radius:16px;padding:24px;text-align:center;"
        "box-shadow:0 10px 28px rgba(15,23,42,.08);}"
        f"button{{margin-top:16px;background:{theme_color};color:#fff;border:0;"
        "border-radius:10px;padding:11px 20px;font-weight:700;font-size:14px;cursor:pointer;}}"
        "</style></head><body><div class='card'>"
        f"<h1 style='margin:0 0 8px;font-size:20px;'>{portal_name}</h1>"
        "<p style='margin:0;font-size:14px;color:#475569;line-height:1.5;'>"
        "Internet connection unavailable. Reconnect to load live portal data.</p>"
        "<button type='button' onclick='window.location.reload()'>Retry</button>"
        "</div></body></html>"
    )

    sw_script = f"""/* {portal_name} Scoped Service Worker (v{version}) */
const PORTAL_KEY = {json.dumps(key)};
const PORTAL_SCOPE = {json.dumps(scope)};
const CACHE_PREFIX = {json.dumps(cache_prefix)};
const CACHE_NAME = {json.dumps(cache_name)};
const OFFLINE_HTML = {json.dumps(offline_html)};

self.addEventListener("install", (event) => {{
  self.skipWaiting();
}});

self.addEventListener("activate", (event) => {{
  event.waitUntil((async () => {{
    const keys = await caches.keys();
    await Promise.all(
      keys
        .filter((k) => k.startsWith(CACHE_PREFIX) && k !== CACHE_NAME)
        .map((k) => caches.delete(k))
    );
    await self.clients.claim();
  }})());
}});

self.addEventListener("message", (event) => {{
  if (event.data && event.data.type === "CLEAR_PORTAL_CACHE") {{
    event.waitUntil(
      caches.keys().then((keys) =>
        Promise.all(keys.filter((k) => k.startsWith(CACHE_PREFIX)).map((k) => caches.delete(k)))
      )
    );
  }}
  if (event.data && event.data.type === "SKIP_WAITING") {{
    self.skipWaiting();
  }}
}});

self.addEventListener("fetch", (event) => {{
  const req = event.request;
  if (req.method !== "GET") {{
    return;
  }}

  const url = new URL(req.url);
  if (url.origin !== self.location.origin || !url.pathname.startsWith(PORTAL_SCOPE)) {{
    return;
  }}

  // Never intercept or cache API calls, auth pages, manifests, or the SW script itself.
  if (
    url.pathname.includes("/api/") ||
    url.pathname.includes("/login") ||
    url.pathname.includes("/logout") ||
    url.pathname.includes("/register") ||
    url.pathname.includes("/setup-password") ||
    url.pathname.endsWith("/sw.js") ||
    url.pathname.endsWith(".webmanifest")
  ) {{
    return;
  }}

  // Only cache portal icon PNGs with network-first; never cache authenticated HTML.
  if (url.pathname.startsWith(PORTAL_SCOPE + "icons/")) {{
    event.respondWith((async () => {{
      const cache = await caches.open(CACHE_NAME);
      try {{
        const fresh = await fetch(req);
        if (fresh && fresh.ok && fresh.type === "basic") {{
          cache.put(req, fresh.clone());
        }}
        return fresh;
      }} catch (_err) {{
        const cached = await cache.match(req);
        if (cached) return cached;
        return Response.error();
      }}
    }})());
    return;
  }}

  // All authenticated portal HTML/documents: always live network, static offline shell on error.
  if (req.mode === "navigate") {{
    event.respondWith(
      fetch(req).catch(() =>
        new Response(OFFLINE_HTML, {{
          status: 503,
          headers: {{
            "Content-Type": "text/html; charset=utf-8",
            "Cache-Control": "no-store",
          }},
        }})
      )
    );
  }}
}});
"""
    resp = HttpResponse(sw_script, content_type="application/javascript; charset=utf-8")
    resp["Service-Worker-Allowed"] = scope
    return _apply_private_noindex_headers(resp, no_store=True)


@lru_cache(maxsize=24)
def _render_portal_icon_png(portal_key: str, size: int, maskable: bool) -> bytes:
    spec = PORTAL_PWA_SPECS[portal_key]
    accent = spec["accent_rgb"]
    bg_tint = spec["bg_tint_rgb"]

    canvas = Image.new("RGBA", (size, size), accent + (255,) if maskable else bg_tint + (255,))
    draw = ImageDraw.Draw(canvas)

    pad = int(size * (0.10 if maskable else 0.06))
    inner_box = [pad, pad, size - pad, size - pad]
    radius = int(size * 0.22)
    draw.rounded_rectangle(inner_box, radius=radius, fill=(255, 255, 255, 255), outline=accent + (255,), width=max(4, size // 36))

    # Top colored role header stripe + corner role indicator dot for visual differentiation.
    stripe_h = max(10, int(size * 0.09))
    draw.rounded_rectangle(
        [pad + max(6, size // 32), pad + max(6, size // 32), size - pad - max(6, size // 32), pad + stripe_h + max(6, size // 32)],
        radius=max(4, stripe_h // 2),
        fill=accent + (255,),
    )

    logo_path = os.path.join(
        settings.BASE_DIR, "Homepage", "static", "home", "images", "tipsycart-logo.png"
    )
    if os.path.exists(logo_path):
        try:
            with Image.open(logo_path) as raw_logo:
                logo = raw_logo.convert("RGBA")
                max_logo = int(size * (0.52 if maskable else 0.58))
                logo.thumbnail((max_logo, max_logo), Image.Resampling.LANCZOS)
                lx = (size - logo.width) // 2
                ly = int(size * 0.54) - (logo.height // 2)
                canvas.paste(logo, (lx, ly), logo)
        except Exception:
            pass

    # Distinct geometric emblem at bottom-right corner per role (never relies on system font files).
    badge_r = max(14, int(size * 0.115))
    cx = size - pad - badge_r - max(4, size // 40)
    cy = size - pad - badge_r - max(4, size // 40)
    draw.ellipse([cx - badge_r, cy - badge_r, cx + badge_r, cy + badge_r], fill=accent + (255,), outline=(255, 255, 255, 255), width=max(2, size // 64))

    mark_r = int(badge_r * 0.45)
    if portal_key == "vendor":
        # Diamond shop mark
        draw.polygon([(cx, cy - mark_r), (cx + mark_r, cy), (cx, cy + mark_r), (cx - mark_r, cy)], fill=(255, 255, 255, 255))
    elif portal_key == "driver":
        # Forward arrow mark
        draw.polygon([(cx - mark_r, cy - mark_r), (cx + mark_r, cy), (cx - mark_r, cy + mark_r), (cx - int(mark_r * 0.35), cy)], fill=(255, 255, 255, 255))
    else:
        # Packing box square + checkmark accent
        draw.rectangle([cx - mark_r, cy - mark_r, cx + mark_r, cy + mark_r], fill=(255, 255, 255, 255))

    buf = io.BytesIO()
    canvas.save(buf, format="PNG")
    return buf.getvalue()


@require_GET
def portal_icon_view(request, portal_key: str, size: int = 192, maskable: bool = False) -> HttpResponse:
    """Serve crisp per-portal PNG icons for manifests and Apple touch icons."""
    if portal_key not in PORTAL_PWA_SPECS or size not in (180, 192, 512):
        raise Http404("Unknown portal icon.")

    png_bytes = _render_portal_icon_png(portal_key, size, bool(maskable))
    resp = HttpResponse(png_bytes, content_type="image/png")
    return _apply_private_noindex_headers(resp, no_store=False)
