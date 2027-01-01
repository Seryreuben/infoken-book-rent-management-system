import os

from django.utils import timezone

from common.errors import ApiError
from rentals.models import Rental, RentalStatus

from .models import Notification, NotificationType, SmsLog


def send_sms(phone, message):
    """Single SMS gateway hook. Prints in development when SMS_API_KEY is unset."""
    api_key = os.getenv("SMS_API_KEY", "")
    if not api_key:
        print(f"[DEV SMS] To {phone}: {message}")
        return "DEV_LOGGED"
    # Production provider (e.g. AfroMessage) plugs in here using SMS_API_KEY / SMS_SENDER_ID.
    return "SENT"


def create_notification(user, notif_type, message, rental=None, also_sms=False):
    notification = Notification.objects.create(
        user=user,
        rental=rental,
        type=notif_type,
        message=message,
    )
    if also_sms and user.phone:
        status = send_sms(user.phone, message)
        SmsLog.objects.create(notification=notification, phone=user.phone, status=status)
    return notification


def list_notifications(user):
    return Notification.objects.filter(user=user)


def get_unread_count(user):
    return Notification.objects.filter(user=user, is_read=False).count()


def mark_notification_read(notification_id, user):
    notification = Notification.objects.filter(pk=notification_id).first()
    if notification is None:
        raise ApiError("NOT_FOUND", "Notification not found.", 404)
    if notification.user_id != user.id:
        raise ApiError("FORBIDDEN", "You can only mark your own notifications as read.", 403)
    if not notification.is_read:
        notification.is_read = True
        notification.save(update_fields=["is_read"])
    return notification


def _already_sent_today(rental, notif_type, today):
    return Notification.objects.filter(
        rental=rental,
        type=notif_type,
        created_at__date=today,
    ).exists()


def run_daily_reminders(today=None):
    """Send due-date and overdue reminders. Safe to run twice on the same day."""
    today = today or timezone.localdate()
    active_rentals = Rental.objects.select_related("student", "book").filter(
        status=RentalStatus.PICKED_UP, due_date__isnull=False
    )
    sent = 0
    for rental in active_rentals:
        days_left = (rental.due_date - today).days
        if days_left in (3, 1):
            notif_type = NotificationType.DUE_SOON
            label = "1 day" if days_left == 1 else f"{days_left} days"
            message = f'"{rental.book.title}" is due in {label}.'
            also_sms = False
        elif days_left == 0:
            notif_type = NotificationType.DUE_TODAY
            message = f'"{rental.book.title}" is due today.'
            also_sms = True
        elif days_left < 0:
            overdue_days = abs(days_left)
            notif_type = NotificationType.OVERDUE
            day_word = "day" if overdue_days == 1 else "days"
            message = f'"{rental.book.title}" is overdue by {overdue_days} {day_word}.'
            also_sms = overdue_days % 3 == 0
        else:
            continue

        if _already_sent_today(rental, notif_type, today):
            continue
        create_notification(
            user=rental.student,
            notif_type=notif_type,
            message=message,
            rental=rental,
            also_sms=also_sms,
        )
        sent += 1
    return sent
