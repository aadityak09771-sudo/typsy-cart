import os
from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model


class Command(BaseCommand):
    help = "Safely ensures admin superuser exists without modifying existing credentials"

    def handle(self, *args, **options):
        User = get_user_model()
        username = "admin"
        email = os.getenv("DJANGO_SUPERUSER_EMAIL", "admin@tipsycart.in")

        # 1. Never overwrite or reset existing admin account credentials
        if User.objects.filter(username=username).exists():
            self.stdout.write(
                self.style.SUCCESS(
                    f"Admin user '{username}' already exists. Preserving existing password and permissions."
                )
            )
            return

        # 2. Require an explicit environment variable; never use hardcoded or default passwords
        password = os.getenv("DJANGO_SUPERUSER_PASSWORD")
        if not password:
            self.stdout.write(
                self.style.WARNING(
                    "DJANGO_SUPERUSER_PASSWORD environment variable not set. "
                    "Skipping initial superuser creation. Use 'python manage.py createsuperuser' for manual setup."
                )
            )
            return

        User.objects.create_superuser(username=username, email=email, password=password)
        self.stdout.write(
            self.style.SUCCESS(f"Superuser '{username}' created successfully from environment.")
        )
