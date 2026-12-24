from django.core.management.base import BaseCommand

from orders.photo_service import cleanup_expired_building_photos


class Command(BaseCommand):
    help = "Delete expired staged and cancelled/failed order building photos older than retention hours."

    def add_arguments(self, parser):
        parser.add_argument(
            "--hours",
            type=int,
            default=24,
            help="Retention window in hours for cancelled/failed/abandoned photos (default: 24).",
        )

    def handle(self, *args, **options):
        stats = cleanup_expired_building_photos(hours=max(1, options["hours"]), limit=500)
        self.stdout.write(
            self.style.SUCCESS(
                f"Cleaned {stats['staged_deleted']} staged upload(s) and {stats['orders_cleaned']} order photo(s)."
            )
        )
