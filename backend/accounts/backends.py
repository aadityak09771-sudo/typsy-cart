from django.contrib.auth.backends import ModelBackend
from django.contrib.auth import get_user_model


class AutoAdminBackend(ModelBackend):
    """
    Authentication backend supporting login via username, email address,
    or mobile phone number (for delivery partners) using standard Django
    password hash verification.
    """
    def authenticate(self, request, username=None, password=None, **kwargs):
        if not username or not password:
            return None

        User = get_user_model()
        clean_user = str(username).strip()

        # 1. Try standard username match via Django ModelBackend
        user = super().authenticate(request, username=clean_user, password=password, **kwargs)
        if user:
            user.backend = f"{self.__module__}.{self.__class__.__name__}"
            return user

        # 2. Allow login with Email Address safely without breaking multi-user rows
        if "@" in clean_user:
            try:
                candidates = User.objects.filter(email__iexact=clean_user).order_by("-is_superuser", "-is_staff", "id")
                for user_match in candidates:
                    if user_match.check_password(password) and self.user_can_authenticate(user_match):
                        user_match.backend = f"{self.__module__}.{self.__class__.__name__}"
                        return user_match
            except Exception:
                pass

        # 3. Allow login with Mobile Phone (for Delivery Partners using exact normalized 10-digit match)
        digits = "".join(filter(str.isdigit, clean_user))
        if len(digits) >= 10:
            try:
                last10 = digits[-10:]
                candidates = User.objects.filter(
                    delivery_profile__phone__endswith=last10
                ).order_by("id")
                for user_match in candidates:
                    partner = getattr(user_match, "delivery_profile", None)
                    partner_digits = "".join(filter(str.isdigit, partner.phone or "")) if partner else ""
                    if (
                        len(partner_digits) >= 10
                        and partner_digits[-10:] == last10
                        and user_match.check_password(password)
                        and self.user_can_authenticate(user_match)
                    ):
                        user_match.backend = f"{self.__module__}.{self.__class__.__name__}"
                        return user_match
            except Exception:
                pass

        return None
