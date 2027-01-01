from django.db.models import Count, Q

from common.errors import ApiError

from .models import Book, BookCopy, CopyStatus


def books_with_counts():
    return Book.objects.annotate(
        total_copies=Count("copies"),
        available_copies=Count("copies", filter=Q(copies__status=CopyStatus.AVAILABLE)),
    ).order_by("title", "id")


def list_books(search="", category="", available=""):
    queryset = books_with_counts()
    if search:
        queryset = queryset.filter(
            Q(title__icontains=search)
            | Q(author__icontains=search)
            | Q(isbn__icontains=search)
        )
    if category:
        queryset = queryset.filter(category__iexact=category)
    if available.lower() == "true":
        queryset = queryset.filter(available_copies__gt=0)
    return queryset


def get_book(book_id):
    book = books_with_counts().filter(pk=book_id).first()
    if book is None:
        raise ApiError("NOT_FOUND", "Book not found.", 404)
    return book


def create_book(data):
    book = Book.objects.create(**data)
    return get_book(book.pk)


def update_book(book, data):
    for field, value in data.items():
        setattr(book, field, value)
    book.save()
    return get_book(book.pk)


def list_copies(book):
    return BookCopy.objects.filter(book=book)


def get_copy(copy_id):
    copy = BookCopy.objects.filter(pk=copy_id).first()
    if copy is None:
        raise ApiError("NOT_FOUND", "Book copy not found.", 404)
    return copy


def create_copy(book, data):
    return BookCopy.objects.create(book=book, **data)


def update_copy(copy, data):
    if "status" in data and data["status"] != copy.status:
        from rentals.models import OPEN_STATUSES

        if copy.rentals.filter(status__in=OPEN_STATUSES).exists():
            raise ApiError(
                "INVALID_STATUS",
                "Cannot change status of a copy with an open rental.",
                409,
            )
    for field, value in data.items():
        setattr(copy, field, value)
    copy.save()
    return copy
