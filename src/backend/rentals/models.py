from decimal import Decimal

from django.conf import settings
from django.db import models

from books.models import Book, BookCopy


class RentalStatus(models.TextChoices):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    PICKED_UP = "PICKED_UP"
    RETURNED = "RETURNED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"
    EXPIRED = "EXPIRED"


class RentalSource(models.TextChoices):
    ONLINE = "ONLINE"
    WALK_IN = "WALK_IN"


OPEN_STATUSES = [RentalStatus.PENDING, RentalStatus.APPROVED, RentalStatus.PICKED_UP]


class Rental(models.Model):
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="rentals"
    )
    book = models.ForeignKey(Book, on_delete=models.PROTECT, related_name="rentals")
    copy = models.ForeignKey(BookCopy, on_delete=models.PROTECT, related_name="rentals")
    status = models.CharField(
        max_length=15, choices=RentalStatus.choices, default=RentalStatus.PENDING
    )
    source = models.CharField(
        max_length=10, choices=RentalSource.choices, default=RentalSource.ONLINE
    )
    rental_days = models.PositiveSmallIntegerField()
    approval_fee = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("5.00"))
    daily_rate = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("1.00"))
    requested_at = models.DateTimeField(auto_now_add=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    picked_up_at = models.DateTimeField(null=True, blank=True)
    due_date = models.DateField(null=True, blank=True)
    returned_at = models.DateTimeField(null=True, blank=True)
    final_fee = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    handled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="handled_rentals",
        null=True,
        blank=True,
    )
    rejection_reason = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["-requested_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["copy"],
                condition=models.Q(status__in=OPEN_STATUSES),
                name="unique_open_rental_per_copy",
            )
        ]

    def __str__(self):
        return f"Rental #{self.pk} ({self.status})"
