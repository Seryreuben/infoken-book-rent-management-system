from datetime import timedelta

import pytest
from django.core.management import call_command
from django.utils import timezone
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import AccountStatus, Role, User
from books.models import Book, BookCopy, CopyStatus
from notifications.models import Notification, NotificationType, SmsLog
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


def make_rental(student, title, days_left):
    book = Book.objects.create(title=title, author="Author", category="CS")
    copy = BookCopy.objects.create(
        book=book, copy_code=f"N-{book.id}", status=CopyStatus.RENTED
    )
    today = timezone.localdate()
    return Rental.objects.create(
        student=student,
        book=book,
        copy=copy,
        status=RentalStatus.PICKED_UP,
        rental_days=10,
        picked_up_at=timezone.now() - timedelta(days=5),
        due_date=today + timedelta(days=days_left),
    )


def test_notifications_list_unread_and_mark_read(client):
    student = make_user("STU-N1")
    other = make_user("STU-N2")
    n1 = Notification.objects.create(
        user=student, type=NotificationType.DUE_SOON, message="3 days left"
    )
    Notification.objects.create(user=other, type=NotificationType.PAYMENT, message="Paid")

    res = client.get("/api/v1/notifications/", **auth_headers(student))
    assert res.status_code == 200
    assert res.json()["count"] == 1
    row = res.json()["results"][0]
    assert set(row.keys()) == {"id", "rental_id", "type", "message", "is_read", "created_at"}

    assert (
        client.get("/api/v1/notifications/unread-count/", **auth_headers(student)).json()["count"]
        == 1
    )

    assert (
        client.post(f"/api/v1/notifications/{n1.id}/read/", **auth_headers(other)).status_code
        == 403
    )

    read_res = client.post(f"/api/v1/notifications/{n1.id}/read/", **auth_headers(student))
    assert read_res.status_code == 204
    assert (
        client.get("/api/v1/notifications/unread-count/", **auth_headers(student)).json()["count"]
        == 0
    )


def test_run_daily_jobs_schedule_and_idempotency():
    student = make_user("STU-N3")
    r_3d = make_rental(student, "Due3", days_left=3)
    r_1d = make_rental(student, "Due1", days_left=1)
    r_0d = make_rental(student, "DueToday", days_left=0)
    r_ov1 = make_rental(student, "Over1", days_left=-1)
    r_ov3 = make_rental(student, "Over3", days_left=-3)
    make_rental(student, "FarFuture", days_left=7)

    call_command("run_daily_jobs")

    assert Notification.objects.filter(rental=r_3d, type=NotificationType.DUE_SOON).count() == 1
    assert SmsLog.objects.filter(notification__rental=r_3d).count() == 0

    assert Notification.objects.filter(rental=r_1d, type=NotificationType.DUE_SOON).count() == 1
    assert SmsLog.objects.filter(notification__rental=r_1d).count() == 0

    assert Notification.objects.filter(rental=r_0d, type=NotificationType.DUE_TODAY).count() == 1
    assert SmsLog.objects.filter(notification__rental=r_0d).count() == 1

    assert Notification.objects.filter(rental=r_ov1, type=NotificationType.OVERDUE).count() == 1
    assert SmsLog.objects.filter(notification__rental=r_ov1).count() == 0

    assert Notification.objects.filter(rental=r_ov3, type=NotificationType.OVERDUE).count() == 1
    assert SmsLog.objects.filter(notification__rental=r_ov3).count() == 1

    # Running a second time on the same day creates zero duplicates
    total_before = Notification.objects.count()
    sms_before = SmsLog.objects.count()
    call_command("run_daily_jobs")
    assert Notification.objects.count() == total_before
    assert SmsLog.objects.count() == sms_before
