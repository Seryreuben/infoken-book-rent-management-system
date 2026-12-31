from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import AccountStatus, Role, User
from books.models import Book, BookCopy, CopyStatus
from payments.models import Payment, PaymentStatus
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


def make_picked_up_rental(student, days_ago=5):
    book = Book.objects.create(title="Pay Book", author="Author", category="CS")
    copy = BookCopy.objects.create(
        book=book, copy_code=f"PAY-{book.id}", status=CopyStatus.RENTED
    )
    pickup = timezone.now() - timedelta(days=days_ago)
    return Rental.objects.create(
        student=student,
        book=book,
        copy=copy,
        status=RentalStatus.PICKED_UP,
        rental_days=10,
        picked_up_at=pickup,
        due_date=timezone.localtime(pickup).date() + timedelta(days=10),
    )


def test_cash_payment_updates_rental_balance_and_permissions(client):
    lender = make_user("LEN-P1", Role.LENDER)
    student = make_user("STU-P1", Role.STUDENT)
    rental = make_picked_up_rental(student, days_ago=5)  # fee_total = 10.00

    # Student cannot record cash payment
    bad = client.post(
        f"/api/v1/rentals/{rental.id}/payments/cash/",
        {"amount": "5.00"},
        content_type="application/json",
        **auth_headers(student),
    )
    assert bad.status_code == 403
    assert bad.json()["code"] == "FORBIDDEN"

    # Lender records 5.00 cash -> balance becomes 5.00
    res = client.post(
        f"/api/v1/rentals/{rental.id}/payments/cash/",
        {"amount": "5.00"},
        content_type="application/json",
        **auth_headers(lender),
    )
    assert res.status_code == 201
    data = res.json()
    assert data["amount"] == "5.00"
    assert data["method"] == "CASH"
    assert data["status"] == "SUCCESS"
    assert set(data.keys()) == {
        "id",
        "rental_id",
        "amount",
        "method",
        "status",
        "tx_ref",
        "created_at",
        "paid_at",
    }

    rental_res = client.get(f"/api/v1/rentals/{rental.id}/", **auth_headers(student))
    assert rental_res.json()["fee_total"] == "10.00"
    assert rental_res.json()["amount_paid"] == "5.00"
    assert rental_res.json()["balance"] == "5.00"

    # Pay remaining 5.00 -> NOTHING_TO_PAY on further attempts
    client.post(
        f"/api/v1/rentals/{rental.id}/payments/cash/",
        {"amount": "5.00"},
        content_type="application/json",
        **auth_headers(lender),
    )
    extra = client.post(
        f"/api/v1/rentals/{rental.id}/payments/cash/",
        {"amount": "1.00"},
        content_type="application/json",
        **auth_headers(lender),
    )
    assert extra.status_code == 409
    assert extra.json()["code"] == "NOTHING_TO_PAY"


def test_online_payment_verify_and_idempotent_webhook(client, settings):
    settings.DEBUG = True
    student = make_user("STU-P2", Role.STUDENT)
    other = make_user("STU-P3", Role.STUDENT)
    rental = make_picked_up_rental(student, days_ago=5)  # balance = 10.00

    # Other student cannot initiate online payment
    forbidden = client.post(
        f"/api/v1/rentals/{rental.id}/payments/online/", **auth_headers(other)
    )
    assert forbidden.status_code == 403

    init = client.post(
        f"/api/v1/rentals/{rental.id}/payments/online/", **auth_headers(student)
    )
    assert init.status_code == 201
    tx_ref = init.json()["tx_ref"]
    assert "checkout_url" in init.json()

    payment = Payment.objects.get(tx_ref=tx_ref)
    assert payment.status == PaymentStatus.PENDING
    assert payment.amount == Decimal("10.00")

    # Webhook arrives twice (TC-07) -> counted only once
    wh1 = client.post(
        "/api/v1/payments/webhook/",
        {"tx_ref": tx_ref},
        content_type="application/json",
    )
    wh2 = client.post(
        "/api/v1/payments/webhook/",
        {"tx_ref": tx_ref},
        content_type="application/json",
    )
    assert wh1.status_code == 200
    assert wh2.status_code == 200
    assert Payment.objects.filter(rental=rental, status=PaymentStatus.SUCCESS).count() == 1

    # Verify by owner returns SUCCESS payment
    other_verify = client.get(f"/api/v1/payments/verify/{tx_ref}/", **auth_headers(other))
    assert other_verify.status_code == 403

    verify = client.get(f"/api/v1/payments/verify/{tx_ref}/", **auth_headers(student))
    assert verify.status_code == 200
    assert verify.json()["status"] == "SUCCESS"

    # Student sees only their own payments
    assert client.get("/api/v1/payments/", **auth_headers(student)).json()["count"] == 1
    assert client.get("/api/v1/payments/", **auth_headers(other)).json()["count"] == 0
