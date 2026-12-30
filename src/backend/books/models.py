from django.db import models


class CopyStatus(models.TextChoices):
    AVAILABLE = "AVAILABLE"
    RESERVED = "RESERVED"
    RENTED = "RENTED"
    DAMAGED = "DAMAGED"
    LOST = "LOST"


class Book(models.Model):
    title = models.CharField(max_length=200)
    author = models.CharField(max_length=150)
    isbn = models.CharField(max_length=32, blank=True, default="")
    edition = models.CharField(max_length=32, blank=True, default="")
    category = models.CharField(max_length=100)
    description = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["title", "id"]

    def __str__(self):
        return self.title


class BookCopy(models.Model):
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="copies")
    copy_code = models.CharField(max_length=40, unique=True)
    status = models.CharField(
        max_length=15, choices=CopyStatus.choices, default=CopyStatus.AVAILABLE
    )
    condition_note = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["copy_code"]

    def __str__(self):
        return self.copy_code
