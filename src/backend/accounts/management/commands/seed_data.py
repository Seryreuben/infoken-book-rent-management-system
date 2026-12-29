from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from accounts.models import Department, User


class Command(BaseCommand):
    help = "Demo data for local development."

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("seed_data runs only with DJANGO_DEBUG=True")
        Department.objects.get_or_create(name="Software Engineering")
        for id_number, role in [("ADMIN-1", "ADMIN"), ("LENDER-1", "LENDER")]:
            if not User.objects.filter(id_number=id_number).exists():
                User.objects.create_user(
                    id_number, "Demo-pass-2026", role=role, account_status="ACTIVE",
                    full_name=f"Demo {role.title()}", phone="+251900000000",
                )
        self.stdout.write("Seeded.")
