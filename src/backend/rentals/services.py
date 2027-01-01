from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone

from accounts.models import AccountStatus, Role, User
from books.models import Book, BookCopy, CopyStatus
from common.errors import ApiError
from notifications.models import NotificationType
from notifications.services import create_notification

from .models import OPEN_STATUSES, Rental, RentalSource, RentalStatus

DEFAULT_APPROVAL_FEE = Decimal("5.00")
DEFAULT_DAILY_RATE = Decimal("1.00")
MAX_OPEN_RENTALS = 2
HOLD_EXPIRY_HOURS = 24
ZERO = Decimal("0.00")


def _money(value):
    return Decimal(value).quantize(Decimal("0.01"))


def get_amount_paid(rental):
    if not hasattr(rental, "payments"):
        return ZERO
    total = (
        rental.payments.filter(status="SUCCESS", refund__isnull=True).aggregate(
            total=Sum("amount")
        )["total"]
    )
    return _money(total or ZERO)


def calculate_rental_fees(rental, today=None, amount_paid=None):
    """Single source of truth for fee calculation, days held, days left, and overdue."""
    today = today or timezone.localdate()
    paid = _money(amount_paid) if amount_paid is not None else get_amount_paid(rental)

    if rental.picked_up_at is None:
        days_held = 0
        days_left = None
        is_overdue = False
        if rental.status == RentalStatus.APPROVED:
            fee_total = _money(rental.approval_fee)
        else:
            fee_total = ZERO
    else:
        pickup_date = timezone.localtime(rental.picked_up_at).date()
        end_date = (
            timezone.localtime(rental.returned_at).date()
            if rental.returned_at is not None
            else today
        )
        days_held = max(1, (end_date - pickup_date).days)
        if rental.status == RentalStatus.RETURNED and rental.final_fee is not None:
            fee_total = _money(rental.final_fee)
            days_left = None
            is_overdue = False
        else:
            fee_total = _money(rental.approval_fee + (Decimal(days_held) * rental.daily_rate))
            if rental.due_date is not None:
                days_left = (rental.due_date - today).days
                is_overdue = rental.status == RentalStatus.PICKED_UP and today > rental.due_date
            else:
                days_left = None
                is_overdue = False

    balance = _money(fee_total - paid)
    return {
        "days_held": days_held,
        "days_left": days_left,
        "is_overdue": is_overdue,
        "fee_total": fee_total,
        "amount_paid": paid,
        "balance": balance,
    }


def check_student_can_rent(student, today=None):
    today = today or timezone.localdate()
    if Rental.objects.filter(student=student, status__in=OPEN_STATUSES).count() >= MAX_OPEN_RENTALS:
        raise ApiError("LIMIT_REACHED", "You already have 2 open rentals.", 409)
    if Rental.objects.filter(
        student=student, status=RentalStatus.PICKED_UP, due_date__lt=today
    ).exists():
        raise ApiError("HAS_OVERDUE", "Return your overdue book before requesting another.", 409)
    returned = Rental.objects.filter(student=student, status=RentalStatus.RETURNED)
    for rental in returned:
        if rental.final_fee is not None and _money(rental.final_fee - get_amount_paid(rental)) > 0:
            raise ApiError(
                "HAS_UNPAID_BALANCE", "Clear your unpaid balance before requesting a book.", 409
            )


def list_rentals(user, status="", overdue="", search=""):
    queryset = Rental.objects.select_related("student", "book", "copy")
    if user.role == Role.STUDENT:
        queryset = queryset.filter(student=user)
    if status:
        queryset = queryset.filter(status=status)
    if overdue.lower() == "true":
        queryset = queryset.filter(
            status=RentalStatus.PICKED_UP, due_date__lt=timezone.localdate()
        )
    if search:
        queryset = queryset.filter(
            Q(student__id_number__icontains=search)
            | Q(student__full_name__icontains=search)
            | Q(book__title__icontains=search)
            | Q(copy__copy_code__icontains=search)
        )
    return queryset


def get_rental(rental_id):
    rental = (
        Rental.objects.select_related("student", "book", "copy").filter(pk=rental_id).first()
    )
    if rental is None:
        raise ApiError("NOT_FOUND", "Rental not found.", 404)
    return rental


def get_rental_for_user(rental_id, user):
    rental = get_rental(rental_id)
    if user.role == Role.STUDENT and rental.student_id != user.id:
        raise ApiError("FORBIDDEN", "You can only view your own rentals.", 403)
    return rental


@transaction.atomic
def request_rental(student, book_id, rental_days):
    # Lock student row so concurrent requests cannot race past the 2-rental limit.
    student = User.objects.select_for_update().get(pk=student.pk)
    check_student_can_rent(student)
    book = Book.objects.filter(pk=book_id).first()
    if book is None:
        raise ApiError("NOT_FOUND", "Book not found.", 404)

    copy = (
        BookCopy.objects.select_for_update()
        .filter(book=book, status=CopyStatus.AVAILABLE)
        .order_by("id")
        .first()
    )
    if copy is None:
        raise ApiError("NO_COPY_AVAILABLE", "No available copy for this book.", 409)

    copy.status = CopyStatus.RESERVED
    copy.save(update_fields=["status"])

    return Rental.objects.create(
        student=student,
        book=book,
        copy=copy,
        status=RentalStatus.PENDING,
        source=RentalSource.ONLINE,
        rental_days=rental_days,
        approval_fee=DEFAULT_APPROVAL_FEE,
        daily_rate=DEFAULT_DAILY_RATE,
    )


@transaction.atomic
def create_walk_in_rental(staff_user, student_id, copy_code, rental_days):
    student = User.objects.select_for_update().filter(pk=student_id, role=Role.STUDENT).first()
    if student is None:
        raise ApiError("NOT_FOUND", "Student not found.", 404)
    if student.account_status != AccountStatus.ACTIVE:
        raise ApiError("ACCOUNT_NOT_ACTIVE", "Student account is not active.", 403)
    check_student_can_rent(student)

    copy = BookCopy.objects.select_for_update().select_related("book").filter(
        copy_code=copy_code
    ).first()
    if copy is None:
        raise ApiError("NOT_FOUND", "Book copy not found.", 404)
    if copy.status != CopyStatus.AVAILABLE:
        raise ApiError("NO_COPY_AVAILABLE", "This copy is not available.", 409)

    now = timezone.now()
    copy.status = CopyStatus.RENTED
    copy.save(update_fields=["status"])

    return Rental.objects.create(
        student=student,
        book=copy.book,
        copy=copy,
        status=RentalStatus.PICKED_UP,
        source=RentalSource.WALK_IN,
        rental_days=rental_days,
        approval_fee=DEFAULT_APPROVAL_FEE,
        daily_rate=DEFAULT_DAILY_RATE,
        approved_at=now,
        picked_up_at=now,
        due_date=timezone.localtime(now).date() + timedelta(days=rental_days),
        handled_by=staff_user,
    )


@transaction.atomic
def approve_rental(rental_id, staff_user):
    rental = (
        Rental.objects.select_for_update()
        .select_related("student", "book")
        .filter(pk=rental_id)
        .first()
    )
    if rental is None:
        raise ApiError("NOT_FOUND", "Rental not found.", 404)
    if rental.status != RentalStatus.PENDING:
        raise ApiError("INVALID_STATUS", "Only pending rentals can be approved.", 409)
    if rental.student.account_status != AccountStatus.ACTIVE:
        raise ApiError("ACCOUNT_NOT_ACTIVE", "Student account is not active.", 403)
    rental.status = RentalStatus.APPROVED
    rental.approved_at = timezone.now()
    rental.handled_by = staff_user
    rental.save(update_fields=["status", "approved_at", "handled_by"])
    create_notification(
        user=rental.student,
        notif_type=NotificationType.APPROVED,
        message=f'Your request for "{rental.book.title}" was approved.',
        rental=rental,
        also_sms=True,
    )
    return rental


@transaction.atomic
def reject_rental(rental_id, staff_user, reason=""):
    rental = (
        Rental.objects.select_for_update()
        .select_related("copy", "student", "book")
        .filter(pk=rental_id)
        .first()
    )
    if rental is None:
        raise ApiError("NOT_FOUND", "Rental not found.", 404)
    if rental.status != RentalStatus.PENDING:
        raise ApiError("INVALID_STATUS", "Only pending rentals can be rejected.", 409)
    rental.status = RentalStatus.REJECTED
    rental.rejection_reason = reason
    rental.handled_by = staff_user
    rental.save(update_fields=["status", "rejection_reason", "handled_by"])

    rental.copy.status = CopyStatus.AVAILABLE
    rental.copy.save(update_fields=["status"])
    suffix = f" Reason: {reason}" if reason else ""
    create_notification(
        user=rental.student,
        notif_type=NotificationType.REJECTED,
        message=f'Your request for "{rental.book.title}" was rejected.{suffix}',
        rental=rental,
        also_sms=True,
    )
    return rental


@transaction.atomic
def cancel_rental(rental_id, user):
    rental = Rental.objects.select_for_update().select_related("copy").filter(pk=rental_id).first()
    if rental is None:
        raise ApiError("NOT_FOUND", "Rental not found.", 404)
    if rental.student_id != user.id:
        raise ApiError("FORBIDDEN", "Only the owner can cancel this rental.", 403)
    if rental.status not in (RentalStatus.PENDING, RentalStatus.APPROVED):
        raise ApiError("INVALID_STATUS", "Only pending or approved rentals can be cancelled.", 409)
    rental.status = RentalStatus.CANCELLED
    rental.save(update_fields=["status"])

    rental.copy.status = CopyStatus.AVAILABLE
    rental.copy.save(update_fields=["status"])
    return rental


@transaction.atomic
def hand_over_rental(rental_id, staff_user):
    rental = Rental.objects.select_for_update().select_related("copy").filter(pk=rental_id).first()
    if rental is None:
        raise ApiError("NOT_FOUND", "Rental not found.", 404)
    if rental.status != RentalStatus.APPROVED:
        raise ApiError("INVALID_STATUS", "Only approved rentals can be handed over.", 409)
    now = timezone.now()
    rental.status = RentalStatus.PICKED_UP
    rental.picked_up_at = now
    rental.due_date = timezone.localtime(now).date() + timedelta(days=rental.rental_days)
    rental.handled_by = staff_user
    rental.save(update_fields=["status", "picked_up_at", "due_date", "handled_by"])

    rental.copy.status = CopyStatus.RENTED
    rental.copy.save(update_fields=["status"])
    return rental


@transaction.atomic
def return_rental(rental_id, staff_user, damaged=False, condition_note=""):
    rental = Rental.objects.select_for_update().select_related("copy").filter(pk=rental_id).first()
    if rental is None:
        raise ApiError("NOT_FOUND", "Rental not found.", 404)
    if rental.status != RentalStatus.PICKED_UP:
        raise ApiError("INVALID_STATUS", "Only picked up rentals can be returned.", 409)
    now = timezone.now()
    rental.returned_at = now
    fees = calculate_rental_fees(rental, today=timezone.localtime(now).date())
    rental.status = RentalStatus.RETURNED
    rental.final_fee = fees["fee_total"]
    rental.handled_by = staff_user
    rental.save(update_fields=["status", "returned_at", "final_fee", "handled_by"])

    rental.copy.status = CopyStatus.DAMAGED if damaged else CopyStatus.AVAILABLE
    if condition_note:
        rental.copy.condition_note = condition_note
    rental.copy.save(update_fields=["status", "condition_note"])
    return rental


@transaction.atomic
def expire_stale_rentals(now=None):
    """Expire PENDING/APPROVED rentals older than 24 hours. Safe to run twice."""
    now = now or timezone.now()
    cutoff = now - timedelta(hours=HOLD_EXPIRY_HOURS)
    stale = (
        Rental.objects.select_for_update()
        .select_related("copy")
        .filter(
            Q(status=RentalStatus.PENDING, requested_at__lte=cutoff)
            | Q(status=RentalStatus.APPROVED, approved_at__lte=cutoff)
        )
    )
    count = 0
    for rental in stale:
        rental.status = RentalStatus.EXPIRED
        rental.save(update_fields=["status"])
        rental.copy.status = CopyStatus.AVAILABLE
        rental.copy.save(update_fields=["status"])
        count += 1
    return count


def get_dashboard_totals(today=None):
    today = today or timezone.localdate()
    pending_requests = Rental.objects.filter(status=RentalStatus.PENDING).count()
    rented_books = Rental.objects.filter(status=RentalStatus.PICKED_UP).count()
    overdue_rentals = Rental.objects.filter(
        status=RentalStatus.PICKED_UP, due_date__lt=today
    ).count()

    billable = Rental.objects.filter(
        status__in=[RentalStatus.APPROVED, RentalStatus.PICKED_UP, RentalStatus.RETURNED]
    )
    unpaid_total = ZERO
    for rental in billable:
        balance = calculate_rental_fees(rental, today=today)["balance"]
        if balance > ZERO:
            unpaid_total += balance

    return {
        "pending_requests": pending_requests,
        "rented_books": rented_books,
        "overdue_rentals": overdue_rentals,
        "unpaid_total": str(_money(unpaid_total)),
    }
