from rest_framework import serializers

from .models import Notification


class NotificationSerializer(serializers.ModelSerializer):
    rental_id = serializers.IntegerField(read_only=True, allow_null=True)

    class Meta:
        model = Notification
        fields = ["id", "rental_id", "type", "message", "is_read", "created_at"]
