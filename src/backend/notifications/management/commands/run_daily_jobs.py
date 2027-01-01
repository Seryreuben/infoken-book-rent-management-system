from django.core.management.base import BaseCommand

from notifications.services import run_daily_reminders


class Command(BaseCommand):
    help = "Send daily portal and SMS reminders for active rentals."

    def handle(self, *args, **options):
        count = run_daily_reminders()
        self.stdout.write(f"Sent {count} notification(s).")
