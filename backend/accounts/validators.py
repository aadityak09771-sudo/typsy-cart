import re

from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _


class StrongPasswordComplexityValidator:
    """
    Enforce TipsyCart password complexity for all new passwords, resets, and setups:
    - Minimum length enforced alongside MinimumLengthValidator(12)
    - At least one uppercase letter, lowercase letter, number, and special character
    """

    def validate(self, password, user=None):
        errors = []
        if not re.search(r"[A-Z]", password or ""):
            errors.append(_("Password must contain at least one uppercase letter (A-Z)."))
        if not re.search(r"[a-z]", password or ""):
            errors.append(_("Password must contain at least one lowercase letter (a-z)."))
        if not re.search(r"[0-9]", password or ""):
            errors.append(_("Password must contain at least one digit (0-9)."))
        if not re.search(r"[^A-Za-z0-9\s]", password or ""):
            errors.append(_("Password must contain at least one special character (e.g. !@#$%^&*)."))
        low = (password or "").lower()
        if re.fullmatch(r"(?:password|qwerty|admin|letmein|welcome)[!@#$%^&*._-]*\d*[!@#$%^&*._-]*", low):
            errors.append(_("Password is too predictable. Choose a less common passphrase."))
        if errors:
            raise ValidationError(errors, code="password_complexity_failed")

    def get_help_text(self):
        return _(
            "Your password must be at least 12 characters long and include uppercase, lowercase, a number, and a special character."
        )
