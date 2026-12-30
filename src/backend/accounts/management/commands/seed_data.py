from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from accounts.models import AccountStatus, Department, Role, StudentProfile, User
from books.models import Book, BookCopy, CopyStatus
from news.models import NewsPost
from notifications.models import Notification, NotificationType
from rentals.models import Rental, RentalSource, RentalStatus


class Command(BaseCommand):
    help = "Demo data for local development (runs only with DJANGO_DEBUG=True)."

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("seed_data runs only with DJANGO_DEBUG=True")

        dept_names = ["Software Engineering", "Computer Science", "Information Technology"]
        departments = {}
        for name in dept_names:
            departments[name], _ = Department.objects.get_or_create(name=name)

        admin, _ = User.objects.get_or_create(
            id_number="ADMIN-1",
            defaults={
                "role": Role.ADMIN,
                "account_status": AccountStatus.ACTIVE,
                "full_name": "Demo Admin",
                "phone": "+251900000001",
            },
        )
        if not admin.has_usable_password():
            admin.set_password("Demo-pass-2026")
            admin.save()

        lender, _ = User.objects.get_or_create(
            id_number="LENDER-1",
            defaults={
                "role": Role.LENDER,
                "account_status": AccountStatus.ACTIVE,
                "full_name": "Demo Lender",
                "phone": "+251900000002",
            },
        )
        if not lender.has_usable_password():
            lender.set_password("Demo-pass-2026")
            lender.save()

        student_specs = [
            ("STU-1", "Sample Student One", "+251900000011", "Software Engineering", "12", "204"),
            ("STU-2", "Sample Student Two", "+251900000012", "Computer Science", "8", "105"),
        ]
        students = []
        for id_number, full_name, phone, dept_name, block, room in student_specs:
            user, created = User.objects.get_or_create(
                id_number=id_number,
                defaults={
                    "role": Role.STUDENT,
                    "account_status": AccountStatus.ACTIVE,
                    "full_name": full_name,
                    "phone": phone,
                },
            )
            if created or not user.has_usable_password():
                user.set_password("Demo-pass-2026")
                user.save()
            StudentProfile.objects.get_or_create(
                user=user,
                defaults={
                    "department": departments[dept_name],
                    "dorm_block": block,
                    "dorm_number": room,
                },
            )
            students.append(user)

        book_specs = [
            ("Clean Code", "Robert C. Martin", "Software", "BK001", 3),
            ("Introduction to Algorithms", "Cormen et al.", "Computer Science", "BK002", 2),
            ("Database System Concepts", "Silberschatz", "Database", "BK003", 2),
        ]
        first_book = None
        first_copy = None
        for title, author, category, prefix, copy_count in book_specs:
            book, _ = Book.objects.get_or_create(
                title=title,
                defaults={"author": author, "category": category, "edition": "1"},
            )
            for idx in range(1, copy_count + 1):
                copy, _ = BookCopy.objects.get_or_create(
                    copy_code=f"{prefix}-{idx:02d}",
                    defaults={"book": book, "status": CopyStatus.AVAILABLE},
                )
                if first_copy is None:
                    first_book = book
                    first_copy = copy

        now = timezone.now()
        NewsPost.objects.get_or_create(
            title="Welcome to Infoken Book Rent System",
            defaults={
                "body": "Browse available hard-copy books and request rentals online.",
                "author": admin,
                "is_published": True,
                "published_at": now,
            },
        )
        NewsPost.objects.get_or_create(
            title="Extended Reading Desk Hours",
            defaults={
                "body": "The pickup desk is open Monday through Saturday, 8:00 AM - 6:00 PM.",
                "author": admin,
                "is_published": True,
                "published_at": now,
            },
        )
        NewsPost.objects.get_or_create(
            title="Upcoming Exam Week Policy (Draft)",
            defaults={
                "body": "Draft announcement visible only to staff and admins.",
                "author": admin,
                "is_published": False,
                "published_at": None,
            },
        )

        if first_book and first_copy and not Rental.objects.exists():
            pickup = now - timedelta(days=2)
            rental = Rental.objects.create(
                student=students[0],
                book=first_book,
                copy=first_copy,
                status=RentalStatus.PICKED_UP,
                source=RentalSource.ONLINE,
                rental_days=7,
                approved_at=pickup,
                picked_up_at=pickup,
                due_date=timezone.localtime(pickup).date() + timedelta(days=7),
                handled_by=lender,
            )
            first_copy.status = CopyStatus.RENTED
            first_copy.save(update_fields=["status"])
            Notification.objects.create(
                user=students[0],
                rental=rental,
                type=NotificationType.APPROVED,
                message=f'Your request for "{first_book.title}" was approved.',
            )

        self.stdout.write("Seeded demo data successfully.")
