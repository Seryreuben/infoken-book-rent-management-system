import hashlib
import hmac
import json
import os
import secrets
import urllib.error
import urllib.request
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from accounts.models import Role
from common.errors import ApiError
from notifications.models import NotificationType
from notifications.services import create_notification
from rentals.models import Rental, RentalStatus
from rentals.services import calculate_rental_fees

from .models import Payment, PaymentMethod, PaymentStatus, Refund

CHAPA_INIT_URL = "https://api.chapa.co/v1/transaction/initialize"
CHAPA_VERIFY_URL = "https://api.chapa.co/v1/transaction/verify/"


def generate_tx_ref(rental_id):
    return f"INF-{rental_id}-{secrets.token_hex(4)}"


def initialize_chapa_checkout(payment, user):
    """Initialize a Chapa test checkout session; returns checkout_url."""
    secret_key = os.getenv("CHAPA_SECRET_KEY", "")
    frontend_url = os.getenv("FRONTEND_URL", "http://localhost:5173").rstrip("/")
    return_url = f"{frontend_url}/payment-result?tx_ref={payment.tx_ref}"

    if not secret_key:
        if settings.DEBUG:
            return return_url
        raise ApiError("PAYMENT_PROVIDER_ERROR", "Payment gateway is not configured.", 503)

    payload = {
        "amount": str(payment.amount),
        "currency": "ETB",
        "tx_ref": payment.tx_ref,
        "return_url": return_url,
        "first_name": user.full_name,
        "phone_number": user.phone,
    }
    req = urllib.request.Request(
        CHAPA_INIT_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {secret_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data["data"]["checkout_url"]
    except (urllib.error.URLError, KeyError, ValueError):
        raise ApiError("PAYMENT_PROVIDER_ERROR", "Could not reach payment provider.", 502)


def _fetch_chapa_verify(tx_ref):
    secret_key = os.getenv("CHAPA_SECRET_KEY", "")
    req = urllib.request.Request(
        f"{CHAPA_VERIFY_URL}{tx_ref}",
        headers={"Authorization": f"Bearer {secret_key}"},
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def verify_with_chapa(tx_ref, expected_amount=None):
    """Confirm status, currency ('ETB'), and amount with Chapa."""
    secret_key = os.getenv("CHAPA_SECRET_KEY", "")
    if not secret_key:
        if settings.DEBUG:
            return PaymentStatus.SUCCESS
        raise ApiError("PAYMENT_PROVIDER_ERROR", "Payment gateway is not configured.", 503)

    try:
        response = _fetch_chapa_verify(tx_ref)
    except (urllib.error.URLError, ValueError):
        raise ApiError("PAYMENT_PROVIDER_ERROR", "Could not verify payment.", 502)

    data = response.get("data") or {}
    provider_status = str(data.get("status", "")).lower()
    currency = str(data.get("currency", "")).upper()
    if provider_status != "success" or currency != "ETB":
        return PaymentStatus.FAILED

    if expected_amount is not None:
        try:
            paid_amount = Decimal(str(data.get("amount", "")))
        except (InvalidOperation, ValueError):
            return PaymentStatus.FAILED
        if paid_amount < Decimal(expected_amount):
            return PaymentStatus.FAILED

    return PaymentStatus.SUCCESS


def verify_webhook_signature(raw_body, signature):
    secret = os.getenv("CHAPA_WEBHOOK_SECRET", "")
    if not secret:
        return bool(settings.DEBUG)
    if not signature:
        return False
    expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


@transaction.atomic
def create_online_payment(rental_id, user):
    rental = (
        Rental.objects.select_for_update()
        .select_related("student", "book", "copy")
        .filter(pk=rental_id)
        .first()
    )
    if rental is None:
        raise ApiError("NOT_FOUND", "Rental not found.", 404)
    if rental.student_id != user.id:
        raise ApiError("FORBIDDEN", "Only the rental owner can pay online.", 403)
    fees = calculate_rental_fees(rental)
    if fees["balance"] <= 0:
        raise ApiError("NOTHING_TO_PAY", "This rental has no balance due.", 409)

    payment = Payment.objects.create(
        rental=rental,
        amount=fees["balance"],
        method=PaymentMethod.ONLINE,
        status=PaymentStatus.PENDING,
        tx_ref=generate_tx_ref(rental.id),
    )
    checkout_url = initialize_chapa_checkout(payment, user)
    return {"tx_ref": payment.tx_ref, "checkout_url": checkout_url}


@transaction.atomic
def record_cash_payment(rental_id, staff_user, amount):
    rental = (
        Rental.objects.select_for_update()
        .select_related("student", "book", "copy")
        .filter(pk=rental_id)
        .first()
    )
    if rental is None:
        raise ApiError("NOT_FOUND", "Rental not found.", 404)
    fees = calculate_rental_fees(rental)
    if fees["balance"] <= 0:
        raise ApiError("NOTHING_TO_PAY", "This rental has no balance due.", 409)
    if Decimal(amount) > fees["balance"]:
        raise ApiError(
            "VALIDATION_ERROR",
            f"Cash amount cannot exceed the balance ({fees['balance']}).",
            400,
        )
    payment = Payment.objects.create(
        rental=rental,
        amount=amount,
        method=PaymentMethod.CASH,
        status=PaymentStatus.SUCCESS,
        tx_ref=generate_tx_ref(rental.id),
        paid_at=timezone.now(),
        received_by=staff_user,
    )
    create_notification(
        user=rental.student,
        notif_type=NotificationType.PAYMENT,
        message=f'Payment of {payment.amount:.2f} birr received for "{rental.book.title}".',
        rental=rental,
        also_sms=False,
    )
    return payment


@transaction.atomic
def confirm_payment_idempotent(tx_ref, verified_status):
    payment = (
        Payment.objects.select_for_update()
        .select_related("rental__student", "rental__book")
        .filter(tx_ref=tx_ref)
        .first()
    )
    if payment is None:
        raise ApiError("NOT_FOUND", "Payment not found.", 404)
    # Already finalized as SUCCESS -> never count twice
    if payment.status == PaymentStatus.SUCCESS:
        return payment
    payment.status = verified_status
    if verified_status == PaymentStatus.SUCCESS:
        payment.paid_at = timezone.now()
    payment.save(update_fields=["status", "paid_at"])
    if verified_status == PaymentStatus.SUCCESS:
        create_notification(
            user=payment.rental.student,
            notif_type=NotificationType.PAYMENT,
            message=(
                f"Payment of {payment.amount:.2f} birr confirmed for "
                f'"{payment.rental.book.title}".'
            ),
            rental=payment.rental,
            also_sms=False,
        )
    return payment


def list_payments(user, rental_id=""):
    queryset = Payment.objects.select_related("rental")
    if user.role == Role.STUDENT:
        queryset = queryset.filter(rental__student=user)
    if rental_id:
        queryset = queryset.filter(rental_id=rental_id)
    return queryset


def get_payment_for_owner(tx_ref, user):
    payment = Payment.objects.select_related("rental").filter(tx_ref=tx_ref).first()
    if payment is None:
        raise ApiError("NOT_FOUND", "Payment not found.", 404)
    if payment.rental.student_id != user.id:
        raise ApiError("FORBIDDEN", "Only the rental owner can verify this payment.", 403)
    return payment


@transaction.atomic
def record_cash_refund(payment_id, staff_user, note=""):
    payment = (
        Payment.objects.select_for_update()
        .select_related("rental__student", "rental__book")
        .filter(pk=payment_id)
        .first()
    )
    if payment is None:
        raise ApiError("NOT_FOUND", "Payment not found.", 404)
    if payment.method != PaymentMethod.ONLINE or payment.status != PaymentStatus.SUCCESS:
        raise ApiError(
            "INVALID_STATUS", "Only successful online payments can be refunded.", 409
        )
    if payment.rental.status not in (RentalStatus.EXPIRED, RentalStatus.CANCELLED):
        raise ApiError(
            "INVALID_STATUS",
            "Only payments for cancelled or expired rentals can be refunded.",
            409,
        )
    if Refund.objects.filter(payment=payment).exists():
        raise ApiError("INVALID_STATUS", "This payment has already been refunded.", 409)

    refund = Refund.objects.create(
        payment=payment,
        amount=payment.amount,
        refunded_by=staff_user,
        note=note,
    )
    create_notification(
        user=payment.rental.student,
        notif_type=NotificationType.PAYMENT,
        message=(
            f"Cash refund of {refund.amount:.2f} birr recorded for "
            f'"{payment.rental.book.title}".'
        ),
        rental=payment.rental,
        also_sms=False,
    )
    return refund
