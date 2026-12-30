from rest_framework import serializers

from .models import Rental
from .services import calculate_rental_fees


class RentalSerializer(serializers.ModelSerializer):
    student = serializers.SerializerMethodField()
    book = serializers.SerializerMethodField()
    copy_code = serializers.CharField(source="copy.copy_code", read_only=True)
    days_held = serializers.SerializerMethodField()
    days_left = serializers.SerializerMethodField()
    is_overdue = serializers.SerializerMethodField()
    fee_total = serializers.SerializerMethodField()
    amount_paid = serializers.SerializerMethodField()
    balance = serializers.SerializerMethodField()

    class Meta:
        model = Rental
        fields = [
            "id",
            "status",
            "source",
            "student",
            "book",
            "copy_code",
            "rental_days",
            "requested_at",
            "picked_up_at",
            "due_date",
            "returned_at",
            "days_held",
            "days_left",
            "is_overdue",
            "fee_total",
            "amount_paid",
            "balance",
        ]

    def _fees(self, obj):
        cache = getattr(self, "_fees_cache", None)
        if cache is None:
            cache = {}
            self._fees_cache = cache
        if obj.pk not in cache:
            cache[obj.pk] = calculate_rental_fees(obj)
        return cache[obj.pk]

    def get_student(self, obj):
        return {
            "id": obj.student_id,
            "id_number": obj.student.id_number,
            "full_name": obj.student.full_name,
        }

    def get_book(self, obj):
        return {"id": obj.book_id, "title": obj.book.title}

    def get_days_held(self, obj):
        return self._fees(obj)["days_held"]

    def get_days_left(self, obj):
        return self._fees(obj)["days_left"]

    def get_is_overdue(self, obj):
        return self._fees(obj)["is_overdue"]

    def get_fee_total(self, obj):
        return str(self._fees(obj)["fee_total"])

    def get_amount_paid(self, obj):
        return str(self._fees(obj)["amount_paid"])

    def get_balance(self, obj):
        return str(self._fees(obj)["balance"])


class RentalRequestSerializer(serializers.Serializer):
    book_id = serializers.IntegerField()
    rental_days = serializers.IntegerField(min_value=1, max_value=15)


class WalkInRentalSerializer(serializers.Serializer):
    student_id = serializers.IntegerField()
    copy_code = serializers.CharField(max_length=40)
    rental_days = serializers.IntegerField(min_value=1, max_value=15)


class RejectRentalSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, default="")


class ReturnRentalSerializer(serializers.Serializer):
    damaged = serializers.BooleanField(required=False, default=False)
    condition_note = serializers.CharField(required=False, allow_blank=True, default="")
