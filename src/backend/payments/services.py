import hashlib
import hmac
import json
import os
import secrets
import urllib.error
import urllib.request

from django.db import transaction
from django.utils import timezone

from accounts.models import Role
from common.errors import ApiError
from rentals.services import calculate_rental_fees, get_rental

from .models import Payment, PaymentMethod, PaymentStatus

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
        # Development fallback when CHAPA_SECRET_KEY is not configured.
        return return_url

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


def verify_with_chapa(tx_ref):
    """Confirm transaction status with Chapa. Returns 'SUCCESS' or 'FAILED'."""
    secret_key = os.getenv("CHAPA_SECRET_KEY", "")
    if not secret_key:
        return PaymentStatus.SUCCESS

    req = urllib.request.Request(
        f"{CHAPA_VERIFY_URL}{tx_ref}",
        headers={"Authorization": f"Bearer {secret_key}"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        provider_status = data.get("data", {}).get("status", "").lower()
        return PaymentStatus.SUCCESS if provider_status == "success" else PaymentStatus.FAILED
    except (urllib.error.URLError, ValueError):
        raise ApiError("PAYMENT_PROVIDER_ERROR", "Could not verify payment.", 502)


def verify_webhook_signature(raw_body, signature):
    secret = os.getenv("CHAPA_WEBHOOK_SECRET", "")
    if not secret:
        return True
    if not signature:
        return False
    expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


@transaction.atomic
def create_online_payment(rental_id, user):
    rental = get_rental(rental_id)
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
    rental = get_rental(rental_id)
    fees = calculate_rental_fees(rental)
    if fees["balance"] <= 0:
        raise ApiError("NOTHING_TO_PAY", "This rental has no balance due.", 409)
    return Payment.objects.create(
        rental=rental,
        amount=amount,
        method=PaymentMethod.CASH,
        status=PaymentStatus.SUCCESS,
        tx_ref=generate_tx_ref(rental.id),
        paid_at=timezone.now(),
        received_by=staff_user,
    )


@transaction.atomic
def confirm_payment_idempotent(tx_ref, verified_status):
    payment = Payment.objects.select_for_update().filter(tx_ref=tx_ref).first()
    if payment is None:
        raise ApiError("NOT_FOUND", "Payment not found.", 404)
    # Already finalized as SUCCESS -> never count twice
    if payment.status == PaymentStatus.SUCCESS:
        return payment
    payment.status = verified_status
    if verified_status == PaymentStatus.SUCCESS:
        payment.paid_at = timezone.now()
    payment.save(update_fields=["status", "paid_at"])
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
