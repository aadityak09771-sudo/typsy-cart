
import os
import re
from pathlib import Path
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv
import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent

# Load environment variables from backend/.env
load_dotenv(BASE_DIR / ".env")


# SECURITY SETTINGS
is_render = bool(
    os.getenv("RENDER", "").lower() == "true"
    or os.getenv("RENDER_SERVICE_ID")
    or os.getenv("RENDER_INSTANCE_ID")
    or os.getenv("RENDER_EXTERNAL_HOSTNAME")
)

if is_render:
    # PRODUCTION LOCK: On Render, DEBUG is ALWAYS False.
    # Never expose stack traces, debug pages, or server paths in production,
    # even if DJANGO_DEBUG is accidentally set to True in dashboard variables.
    DEBUG = False
else:
    django_debug_env = os.getenv("DJANGO_DEBUG")
    if django_debug_env is not None:
        DEBUG = django_debug_env.lower() in ("true", "1", "yes")
    else:
        DEBUG = True

SECRET_KEY = os.getenv("DJANGO_SECRET_KEY") or os.getenv("SECRET_KEY")

if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = "django-insecure-dev-fallback-key-for-local-testing"
    else:
        raise ValueError("DJANGO_SECRET_KEY is missing from environment variables")

ALLOWED_HOSTS = [
    host.strip()
    for host in os.getenv(
        "DJANGO_ALLOWED_HOSTS",
        "localhost,127.0.0.1,testserver,.onrender.com,typsy-cart.onrender.com,tipsycart.in,www.tipsycart.in,.tipsycart.in"
    ).split(",")
    if host.strip()
]

for h in [
    ".onrender.com",
    "typsy-cart.onrender.com",
    "tipsycart.in",
    "www.tipsycart.in",
    ".tipsycart.in",
    "testserver",
]:
    if h not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append(h)

render_host = os.getenv("RENDER_EXTERNAL_HOSTNAME")
if render_host and render_host not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append(render_host)

# Automatic Custom Domain Support
custom_domain = (os.getenv("CUSTOM_DOMAIN") or "tipsycart.in").strip().lower()
if custom_domain:
    # Clean protocol and slashes if user pasted a full URL into environment
    custom_domain = custom_domain.replace("https://", "").replace("http://", "").strip("/")
    for domain_variant in [custom_domain, f"www.{custom_domain}", f".{custom_domain}"]:
        if domain_variant not in ALLOWED_HOSTS:
            ALLOWED_HOSTS.append(domain_variant)

# Single canonical production base URL for sitemap.xml, robots.txt, canonical & OG tags
_canonical_host = custom_domain[4:] if custom_domain.startswith("www.") else custom_domain
CANONICAL_DOMAIN = _canonical_host or "tipsycart.in"
_explicit_site_url = (os.getenv("SITE_URL") or os.getenv("CANONICAL_BASE_URL") or "").strip().rstrip("/")
if _explicit_site_url and "onrender.com" not in _explicit_site_url.lower():
    CANONICAL_BASE_URL = _explicit_site_url
else:
    CANONICAL_BASE_URL = f"https://{CANONICAL_DOMAIN}"

CSRF_TRUSTED_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "DJANGO_CSRF_TRUSTED_ORIGINS", ""
    ).split(",")
    if origin.strip()
]

for default_origin in [
    "https://*.onrender.com",
    "https://typsy-cart.onrender.com",
    "https://tipsycart.in",
    "https://www.tipsycart.in",
]:
    if default_origin not in CSRF_TRUSTED_ORIGINS:
        CSRF_TRUSTED_ORIGINS.append(default_origin)

if render_host:
    https_host = f"https://{render_host}"
    if https_host not in CSRF_TRUSTED_ORIGINS:
        CSRF_TRUSTED_ORIGINS.append(https_host)

if custom_domain:
    for dom in [custom_domain, f"www.{custom_domain}"]:
        c_origin = f"https://{dom}"
        if c_origin not in CSRF_TRUSTED_ORIGINS:
            CSRF_TRUSTED_ORIGINS.append(c_origin)

# Synchronize all non-local hosts into CSRF trusted origins automatically
for host in ALLOWED_HOSTS:
    clean_h = host.lstrip(".")
    if clean_h and clean_h not in ["localhost", "127.0.0.1", "testserver"]:
        https_origin = f"https://{clean_h}"
        if https_origin not in CSRF_TRUSTED_ORIGINS:
            CSRF_TRUSTED_ORIGINS.append(https_origin)


# APPLICATIONS
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "cloudinary",
    "cloudinary_storage",
    "corsheaders",
    "rest_framework",
    "rest_framework.authtoken",
    "Homepage",
    "products",
    "accounts",
    "orders",
    "delivery",
    "staff_portal",
    "vendors",
]


# MIDDLEWARE
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "accounts.middleware.AdminMFAMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

# CORS CONFIGURATION
CORS_ALLOW_ALL_ORIGINS = DEBUG
CORS_ALLOWED_ORIGIN_REGEXES = [
    r"^https://.*\.onrender\.com$",
    r"^http://localhost:\d+$",
    r"^http://127\.0\.0\.1:\d+$",
]
if custom_domain:
    escaped_domain = re.escape(custom_domain)
    CORS_ALLOWED_ORIGIN_REGEXES.append(rf"^https://(.*\.)?{escaped_domain}$")


ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "Homepage.context_processors.seo_context",
                "products.context_processors.admin_ecommerce_context",
                "accounts.context_processors.customer_storefront_context",
                "config.portal_pwa.portal_pwa_context",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"


# DATABASE: PostgreSQL on Render, SQLite locally
DATABASE_URL = os.getenv("DATABASE_URL") or os.getenv("DATABSE_URL")

if DATABASE_URL:
    DATABASES = {
        "default": dj_database_url.parse(
            DATABASE_URL,
            conn_max_age=600,
            conn_health_checks=True,
        )
    }
elif is_render or not DEBUG:
    raise ImproperlyConfigured(
        "DATABASE_URL is required when is_render=True or DEBUG=False; SQLite fallback is disabled in production."
    )
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }



import importlib.util as _importlib_util

if _importlib_util.find_spec("argon2") is not None:
    PASSWORD_HASHERS = [
        "django.contrib.auth.hashers.Argon2PasswordHasher",
        "django.contrib.auth.hashers.PBKDF2PasswordHasher",
        "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
        "django.contrib.auth.hashers.ScryptPasswordHasher",
        "django.contrib.auth.hashers.BCryptSHA256PasswordHasher",
    ]
else:
    PASSWORD_HASHERS = [
        "django.contrib.auth.hashers.PBKDF2PasswordHasher",
        "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
        "django.contrib.auth.hashers.ScryptPasswordHasher",
    ]

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 12},
    },
    {
        "NAME": "accounts.validators.StrongPasswordComplexityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]

ADMIN_MFA_REQUIRED_BY_DEFAULT = os.getenv("ADMIN_MFA_REQUIRED_BY_DEFAULT", "False").lower() == "true"


# AUTHENTICATION URLS
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "/admin/"
LOGOUT_REDIRECT_URL = "home"

AUTHENTICATION_BACKENDS = [
    "accounts.backends.AutoAdminBackend",
]


# LANGUAGE AND TIME
LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = True


# STATIC AND MEDIA FILES
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# CLOUDINARY MEDIA STORAGE CONFIGURATION
CLOUDINARY_CLOUD_NAME = os.getenv("CLOUDINARY_CLOUD_NAME", "")
CLOUDINARY_API_KEY = os.getenv("CLOUDINARY_API_KEY", "")
CLOUDINARY_API_SECRET = os.getenv("CLOUDINARY_API_SECRET", "")

CLOUDINARY_STORAGE_ENABLED = bool(
    CLOUDINARY_CLOUD_NAME and CLOUDINARY_API_KEY and CLOUDINARY_API_SECRET
)

if CLOUDINARY_STORAGE_ENABLED:
    CLOUDINARY_STORAGE = {
        "CLOUD_NAME": CLOUDINARY_CLOUD_NAME,
        "API_KEY": CLOUDINARY_API_KEY,
        "API_SECRET": CLOUDINARY_API_SECRET,
        "SECURE": True,
    }

STORAGES = {
    "default": {
        "BACKEND": (
            "config.storage.ResilientMediaStorage"
            if CLOUDINARY_STORAGE_ENABLED
            else "django.core.files.storage.FileSystemStorage"
        ),
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage",
    },
}

WHITENOISE_MAX_AGE = 31536000  # 1 year caching headers for immutable static files

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"
try:
    MEDIA_ROOT.mkdir(parents=True, exist_ok=True)
except OSError:
    pass


# EMAIL CONFIGURATION
MAILERS = {
    "default": {
        "BACKEND": "django.core.mail.backends.smtp.EmailBackend",
        "OPTIONS": {
            "host": os.getenv("EMAIL_HOST", "smtp.gmail.com"),
            "port": int(os.getenv("EMAIL_PORT", "587")),
            "username": os.getenv("EMAIL_HOST_USER", ""),
            "password": os.getenv("EMAIL_HOST_PASSWORD", ""),
            "use_tls": True,
            "timeout": 10,
        },
    },
}

# RESEND API & EMAIL CONFIGURATION
RESEND_API_KEY = os.getenv("RESEND_API_KEY", "")
_raw_from_email = os.getenv("DEFAULT_FROM_EMAIL", "").strip()
if not _raw_from_email or _raw_from_email.lower().endswith("onboarding@resend.dev") or "onboarding@resend.dev" in _raw_from_email.lower():
    DEFAULT_FROM_EMAIL = "TipsyCart <noreply@tipsycart.in>"
else:
    DEFAULT_FROM_EMAIL = _raw_from_email

SUPPORT_EMAIL = os.getenv("SUPPORT_EMAIL", "support@tipsycart.in").strip() or "support@tipsycart.in"
CONTACT_RECIPIENT_EMAIL = os.getenv("CONTACT_RECIPIENT_EMAIL", SUPPORT_EMAIL).strip() or SUPPORT_EMAIL
OTP_EXPIRY_SECONDS = int(os.getenv("OTP_EXPIRY_SECONDS", "300"))
OTP_RESEND_COOLDOWN_SECONDS = int(os.getenv("OTP_RESEND_COOLDOWN_SECONDS", "60"))
OTP_MAX_ATTEMPTS = int(os.getenv("OTP_MAX_ATTEMPTS", "5"))

# Dedicated Google Play App Review OTP access (strictly disabled unless explicitly enabled)
PLAY_REVIEW_ENABLED = os.getenv("PLAY_REVIEW_ENABLED", "false").strip().lower() in ("1", "true", "yes")
PLAY_REVIEW_EMAIL = os.getenv("PLAY_REVIEW_EMAIL", "").strip().lower()
PLAY_REVIEW_OTP = os.getenv("PLAY_REVIEW_OTP", "").strip()



# PRODUCTION SECURITY (RENDER / HTTPS)
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"

if not DEBUG:
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True

    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True

    SECURE_CONTENT_TYPE_NOSNIFF = True
    X_FRAME_OPTIONS = "DENY"


DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


# CONSOLE LOGGING (OUTPUTS DETAILED 500 ERRORS TO RENDER LOGS)
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {
            "format": "[%(asctime)s] %(levelname)s %(name)s: %(message)s",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "verbose",
        },
    },
    "root": {
        "handlers": ["console"],
        "level": "INFO",
    },
    "loggers": {
        "django": {
            "handlers": ["console"],
            "level": "INFO",
            "propagate": False,
        },
        "django.request": {
            "handlers": ["console"],
            "level": "ERROR",
            "propagate": False,
        },
        "django.server": {
            "handlers": ["console"],
            "level": "INFO",
            "propagate": False,
        },
    },
}

# CONFIGURABLE MAPS & GEOCODING (ENV-DRIVEN; PRODUCTION-COMPLIANT TILE DEFAULTS)
MAP_TILE_URL = os.getenv(
    "MAP_TILE_URL",
    "https://{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png",
)
MAP_ATTRIBUTION = os.getenv(
    "MAP_ATTRIBUTION",
    "&copy; OpenStreetMap contributors &copy; CARTO",
)
GEOCODING_PROVIDER = os.getenv("GEOCODING_PROVIDER", "nominatim").strip().lower()
GEOCODING_API_KEY = os.getenv("GEOCODING_API_KEY", "").strip()
GEOCODING_USER_AGENT = os.getenv("GEOCODING_USER_AGENT", "TipsyCart/1.0 (+https://tipsycart.in)")

# STORE LOCATION & 10 KM KANPUR GEOFENCING (ENV-CONFIGURABLE)
STORE_LATITUDE = os.getenv("STORE_LATITUDE", "26.483057").strip() or "26.483057"
STORE_LONGITUDE = os.getenv("STORE_LONGITUDE", "80.288212").strip() or "80.288212"
STORE_NAME = os.getenv("STORE_NAME", "TipsyCart Store").strip() or "TipsyCart Store"
STORE_ADDRESS = (
    os.getenv(
        "STORE_ADDRESS",
        "Geeta Nagar, Chhapeda Pulia, Kanpur, Uttar Pradesh, India - 208025",
    ).strip()
    or "Geeta Nagar, Chhapeda Pulia, Kanpur, Uttar Pradesh, India - 208025"
)
STORE_PINCODE = os.getenv("STORE_PINCODE", "208025").strip() or "208025"
DELIVERY_RADIUS_KM = float(os.getenv("DELIVERY_RADIUS_KM", "10"))
DRIVER_DISPATCH_RADIUS_KM = float(os.getenv("DRIVER_DISPATCH_RADIUS_KM", "5.0"))
DRIVER_DISPATCH_TIMEOUT_SECONDS = int(os.getenv("DRIVER_DISPATCH_TIMEOUT_SECONDS", "120"))

KANPUR_DELIVERY_RESTRICTION_ACTIVE = os.getenv(
    "KANPUR_DELIVERY_RESTRICTION_ACTIVE",
    "true",
).strip().lower() in ("1", "true", "yes")
