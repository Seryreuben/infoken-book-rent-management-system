from decimal import Decimal

import pytest
from django.utils import timezone
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import AccountStatus, Role, User
from books.models import Book, BookCopy, CopyStatus
from notifications.models import Notification, NotificationType
from payments.models import Payment, PaymentMethod, PaymentStatus
from rentals.models import Rental, RentalStatus

pytestmark = pytest.mark.django_db


def auth_headers(user):
    token = str(RefreshToken.for_user(user).access_token)
    return {"HTTP_AUTHORIZATION": f"Bearer {token}"}


def make_user(id_number, role=Role.STUDENT):
    return User.objects.create_user(
        id_number=id_number,
        password="Str0ng-pass!",
        full_name=f"User {id_number}",
        phone="+251900000000",
        role=role,
        account_status=AccountStatus.ACTIVE,
    )


def make_rental(student, code, status):
    book = Book.objects.create(title=f"Book {code}", author="Author", category="CS")
    copy = BookCopy.objects.create(book=book, copy_code=code, status=CopyStatus.AVAILABLE)
    return Rental.objects.create(
        student=student, book=book, copy=copy, status=status, rental_days=5
    )


def test_cash_refund_workflow_and_guards(client):
    from rentals.services import get_amount_paid

    lender = make_user("RF-LEN", Role.LENDER)
    student = make_user("RF-STU", Role.STUDENT)

    cancelled = make_rental(student, "RF-01", RentalStatus.CANCELLED)
    payment = Payment.objects.create(
        rental=cancelled,
        amount=Decimal("5.00"),
        method=PaymentMethod.ONLINE,
        status=PaymentStatus.SUCCESS,
        tx_ref="RF-TX-1",
        paid_at=timezone.now(),
    )
    assert get_amount_paid(cancelled) == Decimal("5.00")

    # Student cannot issue refund
    assert (
        client.post(f"/api/v1/payments/{payment.id}/refund/", **auth_headers(student)).status_code
        == 403
    )

    # Lender records cash refund
    res = client.post(
        f"/api/v1/payments/{payment.id}/refund/",
        {"note": "Refunded at desk"},
        content_type="application/json",
        **auth_headers(lender),
    )
    assert res.status_code == 201
    data = res.json()
    assert data["payment_id"] == payment.id
    assert data["amount"] == "5.00"
    assert data["note"] == "Refunded at desk"
    assert data["refunded_at"] is not None

    # Original payment remains SUCCESS, get_amount_paid excludes refunded payment
    payment.refresh_from_db()
    assert payment.status == PaymentStatus.SUCCESS
    assert get_amount_paid(cancelled) == Decimal("0.00")

    # Notification created for student
    assert (
        Notification.objects.filter(
            user=student, rental=cancelled, type=NotificationType.PAYMENT
        ).count()
        == 1
    )

    # Cannot refund twice
    dup = client.post(
        f"/api/v1/payments/{payment.id}/refund/",
        content_type="application/json",
        **auth_headers(lender),
    )
    assert dup.status_code == 409
    assert dup.json()["code"] == "INVALID_STATUS"

    # Cannot refund payment on an active rental or a cash payment
    active = make_rental(student, "RF-02", RentalStatus.APPROVED)
    active_pay = Payment.objects.create(
        rental=active,
        amount=Decimal("5.00"),
        method=PaymentMethod.ONLINE,
        status=PaymentStatus.SUCCESS,
        tx_ref="RF-TX-2",
        paid_at=timezone.now(),
    )
    assert (
        client.post(
            f"/api/v1/payments/{active_pay.id}/refund/",
            content_type="application/json",
            **auth_headers(lender),
        ).status_code
        == 409
    )

    expired = make_rental(student, "RF-03", RentalStatus.EXPIRED)
    cash_pay = Payment.objects.create(
        rental=expired,
        amount=Decimal("5.00"),
        method=PaymentMethod.CASH,
        status=PaymentStatus.SUCCESS,
        tx_ref="RF-TX-3",
        paid_at=timezone.now(),
    )
    assert (
        client.post(
            f"/api/v1/payments/{cash_pay.id}/refund/",
            content_type="application/json",
            **auth_headers(lender),
        ).status_code
        == 409
    )
