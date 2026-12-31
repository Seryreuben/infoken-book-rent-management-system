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


def make_book_with_copy(code):
    book = Book.objects.create(title=f"Book {code}", author="Author", category="CS")
    copy = BookCopy.objects.create(book=book, copy_code=code, status=CopyStatus.AVAILABLE)
    return book, copy


def test_tc01_five_days_nothing_paid(client):
    student = make_user("TC01-STU", Role.STUDENT)
    book, copy = make_book_with_copy("TC01-01")
    pickup = timezone.now() - timedelta(days=5)
    copy.status = CopyStatus.RENTED
    copy.save()
    rental = Rental.objects.create(
        student=student,
        book=book,
        copy=copy,
        status=RentalStatus.PICKED_UP,
        rental_days=10,
        picked_up_at=pickup,
        due_date=timezone.localtime(pickup).date() + timedelta(days=10),
    )

    res = client.get(f"/api/v1/rentals/{rental.id}/", **auth_headers(student))
    assert res.status_code == 200
    assert res.json()["balance"] == "10.00"


def test_tc02_five_days_five_birr_paid(client):
    student = make_user("TC02-STU", Role.STUDENT)
    lender = make_user("TC02-LEN", Role.LENDER)
    book, copy = make_book_with_copy("TC02-01")
    pickup = timezone.now() - timedelta(days=5)
    copy.status = CopyStatus.RENTED
    copy.save()
    rental = Rental.objects.create(
        student=student,
        book=book,
        copy=copy,
        status=RentalStatus.PICKED_UP,
        rental_days=10,
        picked_up_at=pickup,
        due_date=timezone.localtime(pickup).date() + timedelta(days=10),
    )
    client.post(
        f"/api/v1/rentals/{rental.id}/payments/cash/",
        {"amount": "5.00"},
        content_type="application/json",
        **auth_headers(lender),
    )

    res = client.get(f"/api/v1/rentals/{rental.id}/", **auth_headers(student))
    assert res.status_code == 200
    assert res.json()["balance"] == "5.00"


def test_tc03_request_16_days(client):
    student = make_user("TC03-STU", Role.STUDENT)
    book, _ = make_book_with_copy("TC03-01")
    res = client.post(
        "/api/v1/rentals/",
        {"book_id": book.id, "rental_days": 16},
        content_type="application/json",
        **auth_headers(student),
    )
    assert res.status_code == 400
    assert res.json()["code"] == "VALIDATION_ERROR"


def test_tc04_third_open_rental(client):
    student = make_user("TC04-STU", Role.STUDENT)
    for idx in range(1, 3):
        book, _ = make_book_with_copy(f"TC04-0{idx}")
        res = client.post(
            "/api/v1/rentals/",
            {"book_id": book.id, "rental_days": 5},
            content_type="application/json",
            **auth_headers(student),
        )
        assert res.status_code == 201

    b3, _ = make_book_with_copy("TC04-03")
    third = client.post(
        "/api/v1/rentals/",
        {"book_id": b3.id, "rental_days": 5},
        content_type="application/json",
        **auth_headers(student),
    )
    assert third.status_code == 409
    assert third.json()["code"] == "LIMIT_REACHED"


def test_tc05_two_students_request_last_copy(client):
    s1 = make_user("TC05-S1", Role.STUDENT)
    s2 = make_user("TC05-S2", Role.STUDENT)
    book, _ = make_book_with_copy("TC05-01")

    r1 = client.post(
        "/api/v1/rentals/",
        {"book_id": book.id, "rental_days": 5},
        content_type="application/json",
        **auth_headers(s1),
    )
    r2 = client.post(
        "/api/v1/rentals/",
        {"book_id": book.id, "rental_days": 5},
        content_type="application/json",
        **auth_headers(s2),
    )
    assert r1.status_code == 201
    assert r2.status_code == 409
    assert r2.json()["code"] == "NO_COPY_AVAILABLE"


def test_tc06_student_calls_approve(client):
    student = make_user("TC06-STU", Role.STUDENT)
    book, _ = make_book_with_copy("TC06-01")
    created = client.post(
        "/api/v1/rentals/",
        {"book_id": book.id, "rental_days": 5},
        content_type="application/json",
        **auth_headers(student),
    )
    rental_id = created.json()["id"]

    res = client.post(f"/api/v1/rentals/{rental_id}/approve/", **auth_headers(student))
    assert res.status_code == 403
    assert res.json()["code"] == "FORBIDDEN"


def test_tc07_same_webhook_arrives_twice(client, settings):
    settings.DEBUG = True
    student = make_user("TC07-STU", Role.STUDENT)
    book, copy = make_book_with_copy("TC07-01")
    pickup = timezone.now() - timedelta(days=5)
    copy.status = CopyStatus.RENTED
    copy.save()
    rental = Rental.objects.create(
        student=student,
        book=book,
        copy=copy,
        status=RentalStatus.PICKED_UP,
        rental_days=10,
        picked_up_at=pickup,
        due_date=timezone.localtime(pickup).date() + timedelta(days=10),
    )
    init = client.post(
        f"/api/v1/rentals/{rental.id}/payments/online/", **auth_headers(student)
    )
    tx_ref = init.json()["tx_ref"]

    wh1 = client.post(
        "/api/v1/payments/webhook/", {"tx_ref": tx_ref}, content_type="application/json"
    )
    wh2 = client.post(
        "/api/v1/payments/webhook/", {"tx_ref": tx_ref}, content_type="application/json"
    )
    assert wh1.status_code == 200
    assert wh2.status_code == 200
    assert Payment.objects.filter(rental=rental, status=PaymentStatus.SUCCESS).count() == 1
    assert Payment.objects.get(tx_ref=tx_ref).amount == Decimal("10.00")
