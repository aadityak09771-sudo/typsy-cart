import os
import sys
import logging
from django.conf import settings
from django.utils.html import escape as html_escape
import resend

logger = logging.getLogger(__name__)

PURPOSE_TITLES = {
    "customer_login": "Your TipsyCart Login Code",
    "delivery_login": "Your TipsyCart Delivery Partner Login Code",
    "forgot_password": "Your TipsyCart Password Reset Code",
    "account_deletion": "TipsyCart Account Deletion Verification Code",
}

PURPOSE_DESCRIPTIONS = {
    "customer_login": "Use the 6-digit verification code below to securely log in to your TipsyCart customer account.",
    "delivery_login": "Use the 6-digit verification code below to access your TipsyCart Delivery Partner portal.",
    "forgot_password": "Use the 6-digit verification code below to verify your identity and set a new account password.",
    "account_deletion": "Use the 6-digit verification code below to confirm permanent deletion of your TipsyCart account. Do not share this code if you did not initiate this request.",
}


def _get_public_logo_url() -> str:
    """Return a publicly accessible HTTPS URL for the official TipsyCart logo."""
    from Homepage.context_processors import get_canonical_base_url

    base = get_canonical_base_url().rstrip("/")
    if base.startswith("http://"):
        base = "https://" + base[len("http://"):]
    elif not base.startswith("https://"):
        base = f"https://{base.lstrip('/')}"
    return f"{base}/static/home/images/tipsycart-logo.png"


def build_otp_email_html(otp: str, purpose: str, expiry_minutes: int = 5) -> str:
    title = html_escape(PURPOSE_TITLES.get(purpose, "Your TipsyCart Verification Code"))
    desc = html_escape(PURPOSE_DESCRIPTIONS.get(purpose, "Use the verification code below to complete your action."))
    safe_otp = html_escape(str(otp or ""))
    logo_url = html_escape(_get_public_logo_url())

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{title}</title>
</head>
<body style="margin: 0; padding: 28px 14px; background-color: #f3f6fb; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; color: #0f2544;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" align="center">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" style="max-width: 540px; background-color: #ffffff; border: 1px solid #dbe3ef; border-radius: 20px; box-shadow: 0 12px 34px rgba(15, 37, 68, 0.10); overflow: hidden;" cellspacing="0" cellpadding="0" border="0">
          <!-- Branded Navy Header -->
          <tr>
            <td align="center" style="background: linear-gradient(135deg, #0f2544 0%, #1b3b6f 100%); background-color: #0f2544; padding: 28px 26px 24px; border-bottom: 4px solid #f97316;">
              <div style="width: 76px; height: 76px; border-radius: 18px; background-color: #ffffff; padding: 6px; margin: 0 auto 12px; box-shadow: 0 6px 18px rgba(0, 0, 0, 0.18); text-align: center;">
                <img src="{logo_url}" alt="TipsyCart Logo" width="64" height="64" style="display: block; width: 64px; height: 64px; object-fit: contain; margin: 0 auto; border: 0;">
              </div>
              <h1 style="margin: 0; color: #ffffff; font-size: 26px; font-weight: 800; letter-spacing: -0.4px;">Tipsy<span style="color: #fb923c;">Cart</span></h1>
              <p style="margin: 5px 0 0; color: #fed7aa; font-size: 11px; font-weight: 700; letter-spacing: 1.4px; text-transform: uppercase;">Kanpur's Online Store • Everyday Essentials</p>
            </td>
          </tr>

          <!-- Main Body -->
          <tr>
            <td style="padding: 28px 28px 10px;">
              <h2 style="margin: 0 0 10px; color: #0f2544; font-size: 20px; font-weight: 800; text-align: center;">{title}</h2>
              <p style="margin: 0 0 22px; color: #475569; font-size: 14px; line-height: 1.6; text-align: center;">{desc}</p>
            </td>
          </tr>

          <!-- OTP Code Box -->
          <tr>
            <td align="center" style="padding: 4px 28px 26px;">
              <div style="background-color: #fff7ed; border: 2px dashed #ea580c; border-radius: 14px; padding: 18px 30px; display: inline-block;">
                <span style="font-size: 36px; font-weight: 800; letter-spacing: 10px; color: #0f2544; font-family: 'Courier New', Courier, monospace; margin-left: 10px;">{safe_otp}</span>
              </div>
              <p style="margin: 12px 0 0; color: #ea580c; font-size: 12.5px; font-weight: 700;">⏱️ Valid for {expiry_minutes} minutes only</p>
            </td>
          </tr>

          <!-- Security Notice -->
          <tr>
            <td style="padding: 0 28px 26px;">
              <div style="background-color: #f1f5f9; border-left: 4px solid #0f2544; border-radius: 10px; padding: 14px 18px;">
                <p style="margin: 0 0 6px; color: #0f2544; font-size: 12.5px; font-weight: 800;">🔒 Security Notice</p>
                <p style="margin: 0; color: #475569; font-size: 12px; line-height: 1.55;">TipsyCart team members will never call or ask for your verification code. Never share this code with anyone. If you did not request this, you can safely ignore this email.</p>
              </div>
            </td>
          </tr>

          <!-- Footer -->
          <tr>
            <td align="center" style="padding: 18px 26px 24px; background-color: #f8fafc; border-top: 1px solid #e2e8f0;">
              <p style="margin: 0; color: #334155; font-size: 11.5px; font-weight: 600;">TipsyCart — Online Shopping in Kanpur, Uttar Pradesh</p>
              <p style="margin: 6px 0 0; color: #64748b; font-size: 11px;">&copy; 2026 TipsyCart • <a href="https://tipsycart.in/" style="color: #ea580c; text-decoration: none; font-weight: 700;">tipsycart.in</a></p>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>
"""


def build_otp_email_text(otp: str, purpose: str, expiry_minutes: int = 5) -> str:
    title = PURPOSE_TITLES.get(purpose, "Your TipsyCart Verification Code")
    desc = PURPOSE_DESCRIPTIONS.get(purpose, "Use the verification code below.")
    return f"""TipsyCart - {title}

{desc}

Your 6-Digit Code: {otp}

This verification code expires in {expiry_minutes} minutes.

Security Notice:
Never share this code with anyone. TipsyCart will never ask for your verification code.
If you did not request this code, you can safely ignore this email.

(c) 2026 TipsyCart. All Rights Reserved.
"""


DEFAULT_VERIFIED_FROM_EMAIL = "TipsyCart <noreply@tipsycart.in>"
DEFAULT_SUPPORT_EMAIL = "support@tipsycart.in"


def _is_test_email_suppressed() -> bool:
    """Suppress live external Resend calls during automated tests unless explicitly un-suppressed for mocked tests."""
    env_flag = os.getenv("TIPSYCART_SUPPRESS_TEST_EMAILS", "").strip().lower()
    if env_flag == "false":
        return False
    if env_flag == "true":
        return True
    if hasattr(settings, "SUPPRESS_TEST_EMAILS"):
        return bool(settings.SUPPRESS_TEST_EMAILS)
    return "test" in sys.argv


def _get_from_email() -> str:
    raw = str(getattr(settings, "DEFAULT_FROM_EMAIL", "") or os.getenv("DEFAULT_FROM_EMAIL", "")).strip()
    if not raw or "onboarding@resend.dev" in raw.lower():
        return DEFAULT_VERIFIED_FROM_EMAIL
    return raw


def _get_support_email() -> str:
    return (
        str(getattr(settings, "SUPPORT_EMAIL", "") or os.getenv("SUPPORT_EMAIL", "") or DEFAULT_SUPPORT_EMAIL).strip()
        or DEFAULT_SUPPORT_EMAIL
    )


def _get_contact_recipient_email() -> str:
    return (
        str(
            getattr(settings, "CONTACT_RECIPIENT_EMAIL", "")
            or os.getenv("CONTACT_RECIPIENT_EMAIL", "")
            or _get_support_email()
        ).strip()
        or DEFAULT_SUPPORT_EMAIL
    )


def _clean_single_line(value: str) -> str:
    """Strip CR/LF characters to prevent header or subject line injection."""
    return " ".join(str(value or "").replace("\r", " ").replace("\n", " ").split())


def _dispatch_resend_email(params: dict, context_label: str, safe_failure_message: str) -> tuple[bool, str]:
    """
    Dispatch a Resend transactional email safely.
    Never exposes API keys, personal addresses, or raw provider exception text to callers/browsers.
    """
    if _is_test_email_suppressed():
        logger.info("Test mode: suppressed live Resend email dispatch (%s)", context_label)
        return True, "test-suppressed"

    api_key = getattr(settings, "RESEND_API_KEY", "") or os.getenv("RESEND_API_KEY", "")
    if not api_key:
        logger.error("Resend email skipped (%s): RESEND_API_KEY is not configured.", context_label)
        return False, safe_failure_message

    resend.api_key = api_key
    try:
        response = resend.Emails.send(params)
        message_id = response.get("id") if isinstance(response, dict) else getattr(response, "id", None)
        logger.info("Sent %s email via Resend (id=%s)", context_label, message_id)
        return True, str(message_id or "sent")
    except Exception as exc:
        logger.error("Resend email dispatch failed (%s): %s", context_label, type(exc).__name__)
        logger.debug("Resend dispatch diagnostic (%s): %s", context_label, exc)
        return False, safe_failure_message


def send_otp_email(to_email: str, otp: str, purpose: str) -> tuple[bool, str]:
    """
    Sends a branded 6-digit OTP email via official Resend API.
    Returns (True, message_id) on success, or (False, safe_error_description) on failure.
    Never exposes API keys, personal addresses, or raw provider exceptions.
    """
    clean_email = _clean_single_line(to_email).lower()
    if not clean_email:
        return False, "A valid email address is required."

    from_email = _get_from_email()
    support_email = _get_support_email()
    subject = PURPOSE_TITLES.get(purpose, "Your TipsyCart Verification Code")
    html_content = build_otp_email_html(otp, purpose, expiry_minutes=5)
    text_content = build_otp_email_text(otp, purpose, expiry_minutes=5)

    params: resend.Emails.SendParams = {
        "from": from_email,
        "to": [clean_email],
        "reply_to": [support_email],
        "subject": subject,
        "html": html_content,
        "text": text_content,
    }
    return _dispatch_resend_email(
        params=params,
        context_label=f"otp:{purpose}",
        safe_failure_message=(
            f"Unable to deliver the verification code right now. Please try again in a moment or email {support_email}."
        ),
    )


def send_account_deletion_confirmation_email(to_email: str, reference_code: str) -> tuple[bool, str]:
    """
    Send a privacy-safe confirmation email after OTP-verified account deletion completes.
    Never exposes PII or exceptions to callers.
    """
    clean_email = _clean_single_line(to_email).lower()
    if not clean_email:
        return False, "Missing recipient email."

    support_email = _get_support_email()
    safe_ref = html_escape(str(reference_code or ""))
    safe_support = html_escape(support_email)
    logo_url = html_escape(_get_public_logo_url())

    html_content = f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"></head>
<body style="margin:0;padding:24px 12px;background:#f3f6fb;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Arial,sans-serif;color:#0f2544;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" align="center">
    <tr><td align="center">
      <table role="presentation" width="100%" style="max-width:540px;background:#ffffff;border:1px solid #dbe3ef;border-radius:18px;overflow:hidden;" cellspacing="0" cellpadding="0" border="0">
        <tr>
          <td align="center" style="background:#0f2544;padding:24px;border-bottom:4px solid #f97316;">
            <img src="{logo_url}" alt="TipsyCart Logo" width="56" height="56" style="display:block;width:56px;height:56px;object-fit:contain;margin:0 auto 10px;background:#ffffff;border-radius:12px;padding:4px;">
            <h1 style="margin:0;color:#ffffff;font-size:22px;font-weight:800;">Tipsy<span style="color:#fb923c;">Cart</span></h1>
          </td>
        </tr>
        <tr>
          <td style="padding:26px;">
            <h2 style="margin:0 0 10px;color:#0f2544;font-size:19px;">Account Deletion Completed</h2>
            <p style="margin:0 0 14px;color:#334155;font-size:14px;line-height:1.6;">
              Your TipsyCart customer account and personal data (profile, saved addresses, wishlist, cart, push tokens, and active sessions) have been permanently deleted following OTP verification.
            </p>
            <div style="background:#fff7ed;border-left:4px solid #f97316;border-radius:8px;padding:12px 16px;margin:14px 0;">
              <p style="margin:0;font-size:13px;color:#0f2544;"><strong>Deletion Reference ID:</strong> {safe_ref}</p>
            </div>
            <p style="margin:0;color:#475569;font-size:13px;line-height:1.6;">
              Any legally required financial order/payment records remain strictly anonymized without personal identifiers. For questions, contact <a href="mailto:{safe_support}" style="color:#0f2544;font-weight:700;">{safe_support}</a>.
            </p>
          </td>
        </tr>
      </table>
    </td></tr>
  </table>
</body>
</html>"""
    text_content = (
        f"TipsyCart Account Deletion Completed\n\n"
        f"Reference ID: {reference_code}\n"
        f"Your personal account data has been permanently deleted. Required financial order records, if any, are anonymized.\n"
        f"Contact {support_email} for any assistance.\n"
    )
    params: resend.Emails.SendParams = {
        "from": _get_from_email(),
        "to": [clean_email],
        "reply_to": [support_email],
        "subject": f"TipsyCart Account Deletion Confirmation ({reference_code})",
        "html": html_content,
        "text": text_content,
    }
    return _dispatch_resend_email(
        params=params,
        context_label="account_deletion_confirmation",
        safe_failure_message=f"Deletion succeeded; email receipt skipped. Contact {support_email} if needed.",
    )


def send_portal_invitation_email(
    to_email: str,
    recipient_name: str,
    portal_type: str,
    setup_url: str,
    role_or_shop: str = "",
) -> tuple[bool, str]:
    """
    Send a secure Staff/Vendor account invitation & password-setup link via Resend.
    Suppresses live external network dispatch during automated Django test runs.
    """
    clean_email = _clean_single_line(to_email).lower()
    if not clean_email:
        return False, "No email address provided for invitation."

    from_email = _get_from_email()
    support_email = _get_support_email()

    label = "Vendor Portal" if portal_type == "vendor" else "Staff Portal"
    safe_name = html_escape(recipient_name or "Partner")
    safe_context = html_escape(role_or_shop or "TipsyCart Operations")
    safe_url = html_escape(setup_url)
    subject = f"Set Up Your TipsyCart {label} Account"

    html_content = f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><title>{subject}</title></head>
<body style="margin:0;padding:24px;background:#fff7fa;font-family:Segoe UI,Roboto,Arial,sans-serif;color:#1e293b;">
  <div style="max-width:520px;margin:0 auto;background:#fff;border:1px solid #f7e3ec;border-radius:16px;padding:28px;">
    <h1 style="margin:0 0 8px;color:#a51655;font-size:22px;">TipsyCart {label}</h1>
    <p style="margin:0 0 16px;font-size:14px;color:#475569;">Hello {safe_name},</p>
    <p style="margin:0 0 16px;font-size:14px;line-height:1.6;">
      An administrator has invited you to the TipsyCart <strong>{label}</strong> ({safe_context}).
      Click the button below to choose your own secure password (valid for 48 hours):
    </p>
    <p style="text-align:center;margin:24px 0;">
      <a href="{safe_url}" style="background:#a51655;color:#fff;text-decoration:none;padding:12px 24px;border-radius:10px;font-weight:700;display:inline-block;">
        Set Your Password
      </a>
    </p>
    <p style="font-size:12px;color:#64748b;word-break:break-all;">Direct link: {safe_url}</p>
    <p style="font-size:12px;color:#94a3b8;margin-top:20px;">
      This link can only be used once. Never share it with anyone. For assistance, reply to {html_escape(support_email)}.
    </p>
  </div>
</body>
</html>"""

    text_content = (
        f"Hello {_clean_single_line(recipient_name or 'Partner')},\n\n"
        f"You have been invited to the TipsyCart {label} ({_clean_single_line(role_or_shop or 'TipsyCart')}).\n"
        f"Use this single-use link within 48 hours to set your password:\n{setup_url}\n\n"
        f"Need help? Contact {support_email}.\n"
        "TipsyCart Team"
    )

    return _dispatch_resend_email(
        params={
            "from": from_email,
            "to": [clean_email],
            "reply_to": [support_email],
            "subject": subject,
            "html": html_content,
            "text": text_content,
        },
        context_label=f"portal_invite:{portal_type}",
        safe_failure_message="Unable to send invitation email right now. Please check email configuration and retry.",
    )


def send_contact_support_email(
    name: str,
    customer_email: str,
    topic: str,
    message: str,
    topic_label: str = "",
) -> tuple[bool, str]:
    """
    Send a customer Contact Us inquiry to TipsyCart support via Resend.
    Sets customer_email as reply_to so support can reply directly to the customer.
    """
    clean_name = _clean_single_line(name)
    clean_customer_email = _clean_single_line(customer_email).lower()
    clean_topic = _clean_single_line(topic_label or topic or "General Inquiry")
    clean_message = str(message or "").strip()

    from_email = _get_from_email()
    recipient_email = _get_contact_recipient_email()

    subject = f"[TipsyCart Contact] {clean_topic} — {clean_name}"[:160]

    safe_name = html_escape(clean_name)
    safe_email = html_escape(clean_customer_email)
    safe_topic = html_escape(clean_topic)
    safe_message_html = html_escape(clean_message).replace("\n", "<br>")

    html_content = f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><title>{html_escape(subject)}</title></head>
<body style="margin:0;padding:24px;background:#fff7fa;font-family:Segoe UI,Roboto,Arial,sans-serif;color:#1e293b;">
  <div style="max-width:580px;margin:0 auto;background:#ffffff;border:1px solid #f7e3ec;border-radius:16px;padding:28px;">
    <h1 style="margin:0 0 6px;color:#a51655;font-size:20px;">New TipsyCart Customer Inquiry</h1>
    <p style="margin:0 0 20px;font-size:13px;color:#64748b;">Submitted via https://tipsycart.in/contact/</p>
    <table role="presentation" width="100%" cellspacing="0" cellpadding="8" style="border-collapse:collapse;font-size:14px;margin-bottom:18px;">
      <tr>
        <td style="width:130px;font-weight:700;color:#475569;border-bottom:1px solid #f1f5f9;">Name</td>
        <td style="border-bottom:1px solid #f1f5f9;">{safe_name}</td>
      </tr>
      <tr>
        <td style="font-weight:700;color:#475569;border-bottom:1px solid #f1f5f9;">Customer Email</td>
        <td style="border-bottom:1px solid #f1f5f9;"><a href="mailto:{safe_email}" style="color:#a51655;">{safe_email}</a></td>
      </tr>
      <tr>
        <td style="font-weight:700;color:#475569;border-bottom:1px solid #f1f5f9;">Topic</td>
        <td style="border-bottom:1px solid #f1f5f9;">{safe_topic}</td>
      </tr>
    </table>
    <div style="background:#fdf2f8;border:1px solid #fbcfe8;border-radius:12px;padding:16px;">
      <p style="margin:0 0 8px;font-size:12px;font-weight:700;color:#9d174d;text-transform:uppercase;letter-spacing:0.5px;">Message</p>
      <div style="font-size:14px;line-height:1.6;color:#30242c;">{safe_message_html}</div>
    </div>
  </div>
</body>
</html>"""

    text_content = (
        "New TipsyCart Customer Inquiry\n"
        "==============================\n"
        f"Name: {clean_name}\n"
        f"Customer Email: {clean_customer_email}\n"
        f"Topic: {clean_topic}\n\n"
        "Message:\n"
        f"{clean_message}\n"
    )

    return _dispatch_resend_email(
        params={
            "from": from_email,
            "to": [recipient_email],
            "reply_to": [clean_customer_email],
            "subject": subject,
            "html": html_content,
            "text": text_content,
        },
        context_label="contact_support",
        safe_failure_message=(
            f"We could not send your message right now. Please try again shortly or email {_get_support_email()}."
        ),
    )
