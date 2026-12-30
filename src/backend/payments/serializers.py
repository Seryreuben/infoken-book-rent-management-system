from decimal import Decimal

from rest_framework import serializers

from .models import Payment


class PaymentSerializer(serializers.ModelSerializer):
    rental_id = serializers.IntegerField(read_only=True)
    amount = serializers.SerializerMethodField()

    class Meta:
        model = Payment
        fields = [
            "id",
            "rental_id",
            "amount",
            "method",
            "status",
            "tx_ref",
            "created_at",
            "paid_at",
        ]

    def get_amount(self, obj):
        return str(Decimal(obj.amount).quantize(Decimal("0.01")))


class CashPaymentSerializer(serializers.Serializer):
    amount = serializers.DecimalField(
        max_digits=8, decimal_places=2, min_value=Decimal("0.01")
    )
