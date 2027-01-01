from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.management import call_command
from django.utils import timezone
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import AccountStatus, Role, User
from books.models import Book, BookCopy, CopyStatus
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


def make_book_with_copies(title="Sample", count=1):
    book = Book.objects.create(title=title, author="Author", category="CS")
    copies = [
        BookCopy.objects.create(
            book=book, copy_code=f"{title[:3].upper()}-{book.id}-{i}", status=CopyStatus.AVAILABLE
        )
        for i in range(1, count + 1)
    ]
    return book, copies


def test_fee_calculation_unit():
    from rentals.services import calculate_rental_fees

    student = make_user("STU-FEE", Role.STUDENT)
    book, [copy] = make_book_with_copies("Fee")
    now = timezone.now()

    rental = Rental.objects.create(
        student=student,
        book=book,
        copy=copy,
        status=RentalStatus.PENDING,
        rental_days=5,
    )
    assert calculate_rental_fees(rental)["fee_total"] == Decimal("0.00")
    assert calculate_rental_fees(rental)["days_held"] == 0
    assert calculate_rental_fees(rental)["days_left"] is None

    rental.status = RentalStatus.APPROVED
    assert calculate_rental_fees(rental)["fee_total"] == Decimal("5.00")

    pickup = now - timedelta(days=5)
    rental.status = RentalStatus.PICKED_UP
    rental.picked_up_at = pickup
    rental.due_date = timezone.localtime(pickup).date() + timedelta(days=5)
    today = timezone.localtime(now).date()

    # 5 days, nothing paid -> 10.00
    f1 = calculate_rental_fees(rental, today=today, amount_paid=Decimal("0.00"))
    assert f1["fee_total"] == Decimal("10.00")
    assert f1["balance"] == Decimal("10.00")
    assert f1["is_overdue"] is False

    # 5 days, 5 birr paid -> balance 5.00
    f2 = calculate_rental_fees(rental, today=today, amount_paid=Decimal("5.00"))
    assert f2["fee_total"] == Decimal("10.00")
    assert f2["balance"] == Decimal("5.00")

    # 18 days held (3 days overdue on 15-day rental) -> 23.00
    pickup_old = now - timedelta(days=18)
    rental.picked_up_at = pickup_old
    rental.due_date = timezone.localtime(pickup_old).date() + timedelta(days=15)
    f3 = calculate_rental_fees(rental, today=today, amount_paid=Decimal("0.00"))
    assert f3["fee_total"] == Decimal("23.00")
    assert f3["days_left"] == -3
    assert f3["is_overdue"] is True


def test_request_limits_and_no_copy_available(client):
    student1 = make_user("STU-L1", Role.STUDENT)
    student2 = make_user("STU-L2", Role.STUDENT)
    book, _ = make_book_with_copies("Limit", count=1)

    # 16 days rejected
    bad_days = client.post(
        "/api/v1/rentals/",
        {"book_id": book.id, "rental_days": 16},
        content_type="application/json",
        **auth_headers(student1),
    )
    assert bad_days.status_code == 400
    assert bad_days.json()["code"] == "VALIDATION_ERROR"

    # First student gets the only copy
    r1 = client.post(
        "/api/v1/rentals/",
        {"book_id": book.id, "rental_days": 5},
        content_type="application/json",
        **auth_headers(student1),
    )
    assert r1.status_code == 201
    assert r1.json()["status"] == "PENDING"
    assert r1.json()["fee_total"] == "0.00"

    # Second student gets NO_COPY_AVAILABLE
    r2 = client.post(
        "/api/v1/rentals/",
        {"book_id": book.id, "rental_days": 5},
        content_type="application/json",
        **auth_headers(student2),
    )
    assert r2.status_code == 409
    assert r2.json()["code"] == "NO_COPY_AVAILABLE"

    # Student 1 gets a second open rental, third hits LIMIT_REACHED
    b2, _ = make_book_with_copies("Book2", count=1)
    b3, _ = make_book_with_copies("Book3", count=1)
    assert (
        client.post(
            "/api/v1/rentals/",
            {"book_id": b2.id, "rental_days": 3},
            content_type="application/json",
            **auth_headers(student1),
        ).status_code
        == 201
    )
    third = client.post(
        "/api/v1/rentals/",
        {"book_id": b3.id, "rental_days": 3},
        content_type="application/json",
        **auth_headers(student1),
    )
    assert third.status_code == 409
    assert third.json()["code"] == "LIMIT_REACHED"


def test_lifecycle_approve_hand_over_return_and_permissions(client):
    lender = make_user("LEN-1", Role.LENDER)
    student = make_user("STU-LC1", Role.STUDENT)
    other = make_user("STU-LC2", Role.STUDENT)
    book, [copy] = make_book_with_copies("Cycle", count=1)

    created = client.post(
        "/api/v1/rentals/",
        {"book_id": book.id, "rental_days": 7},
        content_type="application/json",
        **auth_headers(student),
    )
    rental_id = created.json()["id"]
    copy.refresh_from_db()
    assert copy.status == CopyStatus.RESERVED

    # Student cannot approve
    bad_approve = client.post(f"/api/v1/rentals/{rental_id}/approve/", **auth_headers(student))
    assert bad_approve.status_code == 403
    assert bad_approve.json()["code"] == "FORBIDDEN"

    # Other student cannot view or cancel
    assert client.get(f"/api/v1/rentals/{rental_id}/", **auth_headers(other)).status_code == 403
    assert (
        client.post(f"/api/v1/rentals/{rental_id}/cancel/", **auth_headers(other)).status_code
        == 403
    )

    # Approve -> fee becomes 5.00
    approved = client.post(f"/api/v1/rentals/{rental_id}/approve/", **auth_headers(lender))
    assert approved.status_code == 200
    assert approved.json()["status"] == "APPROVED"
    assert approved.json()["fee_total"] == "5.00"

    # Hand over -> copy RENTED
    handed = client.post(f"/api/v1/rentals/{rental_id}/hand-over/", **auth_headers(lender))
    assert handed.status_code == 200
    assert handed.json()["status"] == "PICKED_UP"
    copy.refresh_from_db()
    assert copy.status == CopyStatus.RENTED

    # Cannot cancel after pickup
    bad_cancel = client.post(f"/api/v1/rentals/{rental_id}/cancel/", **auth_headers(student))
    assert bad_cancel.status_code == 409
    assert bad_cancel.json()["code"] == "INVALID_STATUS"

    # Return damaged -> copy DAMAGED, final_fee recorded, unpaid balance blocks next request
    returned = client.post(
        f"/api/v1/rentals/{rental_id}/return/",
        {"damaged": True, "condition_note": "Water damage"},
        content_type="application/json",
        **auth_headers(lender),
    )
    assert returned.status_code == 200
    assert returned.json()["status"] == "RETURNED"
    copy.refresh_from_db()
    assert copy.status == CopyStatus.DAMAGED
    assert copy.condition_note == "Water damage"

    b2, _ = make_book_with_copies("Next", count=1)
    blocked = client.post(
        "/api/v1/rentals/",
        {"book_id": b2.id, "rental_days": 3},
        content_type="application/json",
        **auth_headers(student),
    )
    assert blocked.status_code == 409
    assert blocked.json()["code"] == "HAS_UNPAID_BALANCE"


def test_walk_in_reject_overdue_and_expire_requests(client):
    lender = make_user("LEN-2", Role.LENDER)
    student = make_user("STU-WI", Role.STUDENT)
    b1, [c1] = make_book_with_copies("Walk", count=1)
    b2, [c2] = make_book_with_copies("Exp", count=1)

    # Walk-in rental
    wi = client.post(
        "/api/v1/rentals/walk-in/",
        {"student_id": student.id, "copy_code": c1.copy_code, "rental_days": 3},
        content_type="application/json",
        **auth_headers(lender),
    )
    assert wi.status_code == 201
    assert wi.json()["status"] == "PICKED_UP"
    assert wi.json()["source"] == "WALK_IN"
    c1.refresh_from_db()
    assert c1.status == CopyStatus.RENTED

    # Mark overdue -> blocks new request
    r_wi = Rental.objects.get(pk=wi.json()["id"])
    r_wi.due_date = timezone.localdate() - timedelta(days=2)
    r_wi.save()
    blocked = client.post(
        "/api/v1/rentals/",
        {"book_id": b2.id, "rental_days": 2},
        content_type="application/json",
        **auth_headers(student),
    )
    assert blocked.status_code == 409
    assert blocked.json()["code"] == "HAS_OVERDUE"

    overdue_list = client.get("/api/v1/rentals/?overdue=true", **auth_headers(lender))
    assert overdue_list.json()["count"] == 1

    # Stale pending rental expires and frees copy (idempotent)
    other = make_user("STU-EXP", Role.STUDENT)
    stale = Rental.objects.create(
        student=other, book=b2, copy=c2, status=RentalStatus.PENDING, rental_days=4
    )
    Rental.objects.filter(pk=stale.pk).update(requested_at=timezone.now() - timedelta(hours=25))
    c2.status = CopyStatus.RESERVED
    c2.save()

    call_command("expire_requests")
    stale.refresh_from_db()
    c2.refresh_from_db()
    assert stale.status == RentalStatus.EXPIRED
    assert c2.status == CopyStatus.AVAILABLE

    # Running a second time is safe
    call_command("expire_requests")
    stale.refresh_from_db()
    assert stale.status == RentalStatus.EXPIRED

    # Reject frees copy
    req = client.post(
        "/api/v1/rentals/",
        {"book_id": b2.id, "rental_days": 2},
        content_type="application/json",
        **auth_headers(other),
    )
    rej = client.post(
        f"/api/v1/rentals/{req.json()['id']}/reject/",
        {"reason": "ID mismatch"},
        content_type="application/json",
        **auth_headers(lender),
    )
    assert rej.status_code == 200
    assert rej.json()["status"] == "REJECTED"
    c2.refresh_from_db()
    assert c2.status == CopyStatus.AVAILABLE
