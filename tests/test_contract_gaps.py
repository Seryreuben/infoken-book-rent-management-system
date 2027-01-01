import hashlib
import hmac
import json
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import AccountStatus, Role, User
from books.models import Book, BookCopy, CopyStatus
from notifications.models import Notification, NotificationType, SmsLog
from payments.models import Payment, PaymentMethod, PaymentStatus
from rentals.models import Rental, RentalStatus

pytestmark = pytest.mark.django_db


def auth_headers(user):
    token = str(RefreshToken.for_user(user).access_token)
    return {"HTTP_AUTHORIZATION": f"Bearer {token}"}


def make_user(id_number, role=Role.STUDENT, account_status=AccountStatus.ACTIVE):
    return User.objects.create_user(
        id_number=id_number,
        password="Str0ng-pass!",
        full_name=f"User {id_number}",
        phone="+251900000000",
        role=role,
        account_status=account_status,
    )


def make_book_with_copy(code):
    book = Book.objects.create(title=f"Book {code}", author="Author", category="CS")
    copy = BookCopy.objects.create(book=book, copy_code=code, status=CopyStatus.AVAILABLE)
    return book, copy


def make_picked_up_rental(student, code, days_ago=5):
    book, copy = make_book_with_copy(code)
    copy.status = CopyStatus.RENTED
    copy.save()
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


def test_gap1_chapa_keys_webhook_signature_and_amount_currency(client, settings, monkeypatch):
    student = make_user("G1-STU")
    rental = make_picked_up_rental(student, "G1-01", days_ago=5)  # balance = 10.00

    # Without Chapa keys and DEBUG=False -> refuse online checkout
    settings.DEBUG = False
    monkeypatch.delenv("CHAPA_SECRET_KEY", raising=False)
    monkeypatch.delenv("CHAPA_WEBHOOK_SECRET", raising=False)
    init_res = client.post(
        f"/api/v1/rentals/{rental.id}/payments/online/", **auth_headers(student)
    )
    assert init_res.status_code in (502, 503)

    # Create a pending payment directly to test verify & webhook
    payment = Payment.objects.create(
        rental=rental,
        amount=Decimal("10.00"),
        method=PaymentMethod.ONLINE,
        status=PaymentStatus.PENDING,
        tx_ref="G1-TX-1",
    )

    # Unsigned webhook rejected when DEBUG=False (even if secret unset)
    wh_no_sig = client.post(
        "/api/v1/payments/webhook/",
        {"tx_ref": payment.tx_ref},
        content_type="application/json",
    )
    assert wh_no_sig.status_code == 403

    # Wrong signature rejected when secret is set
    monkeypatch.setenv("CHAPA_WEBHOOK_SECRET", "test-webhook-secret")
    wh_bad_sig = client.post(
        "/api/v1/payments/webhook/",
        {"tx_ref": payment.tx_ref},
        content_type="application/json",
        HTTP_CHAPA_SIGNATURE="bad-signature",
    )
    assert wh_bad_sig.status_code == 403

    # Verify checks amount and currency against Chapa response
    monkeypatch.setenv("CHAPA_SECRET_KEY", "test-secret")
    wrong_currency = {
        "status": "success",
        "data": {"status": "success", "currency": "USD", "amount": "10.00", "tx_ref": "G1-TX-1"},
    }
    wrong_amount = {
        "status": "success",
        "data": {"status": "success", "currency": "ETB", "amount": "1.00", "tx_ref": "G1-TX-1"},
    }

    with patch("payments.services._fetch_chapa_verify", return_value=wrong_currency):
        res_curr = client.get(f"/api/v1/payments/verify/{payment.tx_ref}/", **auth_headers(student))
        assert res_curr.json()["status"] == PaymentStatus.FAILED

    payment.status = PaymentStatus.PENDING
    payment.save()
    with patch("payments.services._fetch_chapa_verify", return_value=wrong_amount):
        res_amt = client.get(f"/api/v1/payments/verify/{payment.tx_ref}/", **auth_headers(student))
        assert res_amt.json()["status"] == PaymentStatus.FAILED

    # Valid signature + matching amount & currency succeeds
    valid_payload = json.dumps({"tx_ref": payment.tx_ref}).encode("utf-8")
    sig = hmac.new(b"test-webhook-secret", valid_payload, hashlib.sha256).hexdigest()
    good_verify = {
        "status": "success",
        "data": {"status": "success", "currency": "ETB", "amount": "10.00", "tx_ref": "G1-TX-1"},
    }
    payment.status = PaymentStatus.PENDING
    payment.save()
    with patch("payments.services._fetch_chapa_verify", return_value=good_verify):
        wh_ok = client.post(
            "/api/v1/payments/webhook/",
            data=valid_payload,
            content_type="application/json",
            HTTP_CHAPA_SIGNATURE=sig,
        )
        assert wh_ok.status_code == 200
    payment.refresh_from_db()
    assert payment.status == PaymentStatus.SUCCESS


def test_gap2_unique_open_rental_per_copy_and_block_manual_status_change(client):
    admin = make_user("G2-ADM", Role.ADMIN)
    s1 = make_user("G2-S1")
    s2 = make_user("G2-S2")
    book, copy = make_book_with_copy("G2-01")

    copy.status = CopyStatus.RESERVED
    copy.save()
    Rental.objects.create(
        student=s1, book=book, copy=copy, status=RentalStatus.PENDING, rental_days=5
    )

    # Database constraint forbids a second open rental for the same copy
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            Rental.objects.create(
                student=s2, book=book, copy=copy, status=RentalStatus.APPROVED, rental_days=5
            )

    # Admin cannot manually change status of a copy that has an open rental
    blocked = client.patch(
        f"/api/v1/copies/{copy.id}/",
        {"status": "AVAILABLE"},
        content_type="application/json",
        **auth_headers(admin),
    )
    assert blocked.status_code == 409
    assert blocked.json()["code"] == "INVALID_STATUS"

    # Editing condition_note without changing status is still allowed
    note_ok = client.patch(
        f"/api/v1/copies/{copy.id}/",
        {"condition_note": "Slight crease"},
        content_type="application/json",
        **auth_headers(admin),
    )
    assert note_ok.status_code == 200


def test_gap3_notifications_for_approve_reject_and_payment(client):
    lender = make_user("G3-LEN", Role.LENDER)
    student = make_user("G3-STU")
    b1, _ = make_book_with_copy("G3-01")
    b2, _ = make_book_with_copy("G3-02")

    # Approve creates APPROVED notification + SMS
    r1 = client.post(
        "/api/v1/rentals/",
        {"book_id": b1.id, "rental_days": 5},
        content_type="application/json",
        **auth_headers(student),
    ).json()["id"]
    assert client.post(f"/api/v1/rentals/{r1}/approve/", **auth_headers(lender)).status_code == 200
    assert (
        Notification.objects.filter(
            user=student, rental_id=r1, type=NotificationType.APPROVED
        ).count()
        == 1
    )
    assert (
        SmsLog.objects.filter(
            notification__rental_id=r1, notification__type=NotificationType.APPROVED
        ).count()
        == 1
    )

    # Reject creates REJECTED notification + SMS
    r2 = client.post(
        "/api/v1/rentals/",
        {"book_id": b2.id, "rental_days": 5},
        content_type="application/json",
        **auth_headers(student),
    ).json()["id"]
    assert (
        client.post(
            f"/api/v1/rentals/{r2}/reject/",
            {"reason": "No ID"},
            content_type="application/json",
            **auth_headers(lender),
        ).status_code
        == 200
    )
    assert (
        Notification.objects.filter(
            user=student, rental_id=r2, type=NotificationType.REJECTED
        ).count()
        == 1
    )
    assert (
        SmsLog.objects.filter(
            notification__rental_id=r2, notification__type=NotificationType.REJECTED
        ).count()
        == 1
    )

    # Cash payment creates PAYMENT notification
    pay_res = client.post(
        f"/api/v1/rentals/{r1}/payments/cash/",
        {"amount": "5.00"},
        content_type="application/json",
        **auth_headers(lender),
    )
    assert pay_res.status_code == 201
    assert (
        Notification.objects.filter(
            user=student, rental_id=r1, type=NotificationType.PAYMENT
        ).count()
        == 1
    )


def test_gap4_refuse_walk_in_and_approve_for_inactive_student(client):
    lender = make_user("G4-LEN", Role.LENDER)
    pending_student = make_user("G4-PEN", account_status=AccountStatus.PENDING_APPROVAL)
    blocked_student = make_user("G4-BLK", account_status=AccountStatus.BLOCKED)
    book, copy = make_book_with_copy("G4-01")

    # Walk-in refused for PENDING_APPROVAL and BLOCKED
    for student in (pending_student, blocked_student):
        wi = client.post(
            "/api/v1/rentals/walk-in/",
            {"student_id": student.id, "copy_code": copy.copy_code, "rental_days": 5},
            content_type="application/json",
            **auth_headers(lender),
        )
        assert wi.status_code == 403
        assert wi.json()["code"] == "ACCOUNT_NOT_ACTIVE"

    # Approval refused if student became BLOCKED after requesting
    active_student = make_user("G4-ACT", account_status=AccountStatus.ACTIVE)
    rental = Rental.objects.create(
        student=active_student, book=book, copy=copy, status=RentalStatus.PENDING, rental_days=5
    )
    active_student.account_status = AccountStatus.BLOCKED
    active_student.save()

    approve_res = client.post(f"/api/v1/rentals/{rental.id}/approve/", **auth_headers(lender))
    assert approve_res.status_code == 403
    assert approve_res.json()["code"] == "ACCOUNT_NOT_ACTIVE"


def test_gap5_refuse_cash_above_balance(client):
    lender = make_user("G5-LEN", Role.LENDER)
    student = make_user("G5-STU")
    rental = make_picked_up_rental(student, "G5-01", days_ago=5)  # balance = 10.00

    res = client.post(
        f"/api/v1/rentals/{rental.id}/payments/cash/",
        {"amount": "15.00"},
        content_type="application/json",
        **auth_headers(lender),
    )
    assert res.status_code == 400
    assert res.json()["code"] == "VALIDATION_ERROR"
    assert Payment.objects.filter(rental=rental).count() == 0
