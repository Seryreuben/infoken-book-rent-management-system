from django.conf import settings
from django.db import models

from rentals.models import Rental


class NotificationType(models.TextChoices):
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    DUE_SOON = "DUE_SOON"
    DUE_TODAY = "DUE_TODAY"
    OVERDUE = "OVERDUE"
    PAYMENT = "PAYMENT"


class Notification(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications"
    )
    rental = models.ForeignKey(
        Rental, on_delete=models.CASCADE, related_name="notifications", null=True, blank=True
    )
    type = models.CharField(max_length=15, choices=NotificationType.choices)
    message = models.TextField()
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.type} for {self.user_id}"


class SmsLog(models.Model):
    notification = models.ForeignKey(
        Notification, on_delete=models.CASCADE, related_name="sms_logs"
    )
    phone = models.CharField(max_length=20)
    status = models.CharField(max_length=20, default="SENT")
    sent_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-sent_at", "-id"]

    def __str__(self):
        return f"SMS to {self.phone} ({self.status})"
