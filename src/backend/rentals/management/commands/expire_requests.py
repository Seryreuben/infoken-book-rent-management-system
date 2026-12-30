from django.core.management.base import BaseCommand

from rentals.services import expire_stale_rentals


class Command(BaseCommand):
    help = "Expire pending or approved rentals older than 24 hours."

    def handle(self, *args, **options):
        count = expire_stale_rentals()
        self.stdout.write(f"Expired {count} rental(s).")
