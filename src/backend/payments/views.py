from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.settings import api_settings
from rest_framework.views import APIView

from accounts.permissions import IsActiveUser, IsLenderOrAdmin
from common.errors import ApiError

from .serializers import (
    CashPaymentSerializer,
    PaymentSerializer,
    RefundCreateSerializer,
    RefundSerializer,
)
from .services import (
    confirm_payment_idempotent,
    create_online_payment,
    get_payment_for_owner,
    list_payments,
    record_cash_payment,
    record_cash_refund,
    verify_webhook_signature,
    verify_with_chapa,
)


class OnlinePaymentCreateView(APIView):
    permission_classes = [IsActiveUser]

    def post(self, request, pk):
        result = create_online_payment(pk, request.user)
        return Response(result, status=201)


class CashPaymentCreateView(APIView):
    permission_classes = [IsLenderOrAdmin]

    def post(self, request, pk):
        serializer = CashPaymentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        payment = record_cash_payment(pk, request.user, serializer.validated_data["amount"])
        return Response(PaymentSerializer(payment).data, status=201)


class PaymentListView(APIView):
    permission_classes = [IsActiveUser]

    def get(self, request):
        paginator = api_settings.DEFAULT_PAGINATION_CLASS()
        payments = list_payments(request.user, rental_id=request.query_params.get("rental_id", ""))
        page = paginator.paginate_queryset(payments, request, view=self)
        return paginator.get_paginated_response(PaymentSerializer(page, many=True).data)


class PaymentVerifyView(APIView):
    permission_classes = [IsActiveUser]

    def get(self, request, tx_ref):
        payment = get_payment_for_owner(tx_ref, request.user)
        verified_status = verify_with_chapa(tx_ref, expected_amount=payment.amount)
        updated = confirm_payment_idempotent(payment.tx_ref, verified_status)
        return Response(PaymentSerializer(updated).data)


class PaymentWebhookView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        signature = (
            request.headers.get("Chapa-Signature")
            or request.headers.get("x-chapa-signature")
            or ""
        )
        if not verify_webhook_signature(request.body, signature):
            raise ApiError("FORBIDDEN", "Invalid webhook signature.", 403)
        tx_ref = request.data.get("tx_ref")
        if not tx_ref:
            raise ApiError("VALIDATION_ERROR", "tx_ref is required.")
        from .models import Payment

        payment = Payment.objects.filter(tx_ref=tx_ref).first()
        if payment is None:
            raise ApiError("NOT_FOUND", "Payment not found.", 404)
        verified_status = verify_with_chapa(tx_ref, expected_amount=payment.amount)
        confirm_payment_idempotent(tx_ref, verified_status)
        return Response(status=200)


class PaymentRefundView(APIView):
    permission_classes = [IsLenderOrAdmin]

    def post(self, request, pk):
        serializer = RefundCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        refund = record_cash_refund(
            pk, request.user, note=serializer.validated_data["note"]
        )
        return Response(RefundSerializer(refund).data, status=201)
