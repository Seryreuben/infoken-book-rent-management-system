from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import AccountStatus, Role, User
from books.models import Book, BookCopy, CopyStatus
from payments.models import Payment, PaymentMethod, PaymentStatus
from rentals.models import Rental, RentalStatus

pytestmark = pytest.mark.django_db


def auth_headers(user):
    token = str(RefreshToken.for_user(user).access_token)
    return {"HTTP_AUTHORIZATION": f"Bearer {token}"}


def make_user(id_number, role):
    return User.objects.create_user(
        id_number=id_number,
        password="Str0ng-pass!",
        full_name=f"User {id_number}",
        phone="+251900000000",
        role=role,
        account_status=AccountStatus.ACTIVE,
    )


def make_copy(code):
    book = Book.objects.create(title=f"Book {code}", author="Author", category="CS")
    return book, BookCopy.objects.create(book=book, copy_code=code, status=CopyStatus.RENTED)


def test_dashboard_totals_and_permissions(client):
    admin = make_user("ADM-D1", Role.ADMIN)
    lender = make_user("LEN-D1", Role.LENDER)
    student = make_user("STU-D1", Role.STUDENT)

    # Student forbidden
    forbidden = client.get("/api/v1/dashboard/", **auth_headers(student))
    assert forbidden.status_code == 403
    assert forbidden.json()["code"] == "FORBIDDEN"

    # 1 pending (0.00 fee, not counted in unpaid_total)
    b1, c1 = make_copy("D-1")
    Rental.objects.create(
        student=student, book=b1, copy=c1, status=RentalStatus.PENDING, rental_days=5
    )

    # 1 approved (5.00 unpaid)
    b2, c2 = make_copy("D-2")
    Rental.objects.create(
        student=student,
        book=b2,
        copy=c2,
        status=RentalStatus.APPROVED,
        rental_days=5,
        approved_at=timezone.now(),
    )

    # 1 active overdue (10 days held -> 15.00 total, 5.00 paid -> 10.00 due)
    b3, c3 = make_copy("D-3")
    pickup = timezone.now() - timedelta(days=10)
    overdue = Rental.objects.create(
        student=student,
        book=b3,
        copy=c3,
        status=RentalStatus.PICKED_UP,
        rental_days=8,
        picked_up_at=pickup,
        due_date=timezone.localdate() - timedelta(days=2),
    )
    Payment.objects.create(
        rental=overdue,
        amount=Decimal("5.00"),
        method=PaymentMethod.CASH,
        status=PaymentStatus.SUCCESS,
        tx_ref="DASH-TX-1",
        paid_at=timezone.now(),
    )

    # 1 returned with 6.00 unpaid
    b4, c4 = make_copy("D-4")
    Rental.objects.create(
        student=student,
        book=b4,
        copy=c4,
        status=RentalStatus.RETURNED,
        rental_days=1,
        picked_up_at=timezone.now() - timedelta(days=1),
        returned_at=timezone.now(),
        final_fee=Decimal("6.00"),
    )

    expected = {
        "pending_requests": 1,
        "rented_books": 1,
        "overdue_rentals": 1,
        "unpaid_total": "21.00",  # 5.00 + 10.00 + 6.00
    }
    assert client.get("/api/v1/dashboard/", **auth_headers(lender)).json() == expected
    assert client.get("/api/v1/dashboard/", **auth_headers(admin)).json() == expected
