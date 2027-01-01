from rest_framework import serializers
from rest_framework.validators import UniqueValidator

from .models import Book, BookCopy, CopyStatus


class BookSerializer(serializers.ModelSerializer):
    total_copies = serializers.IntegerField(read_only=True)
    available_copies = serializers.IntegerField(read_only=True)

    class Meta:
        model = Book
        fields = [
            "id",
            "title",
            "author",
            "isbn",
            "edition",
            "category",
            "description",
            "total_copies",
            "available_copies",
        ]


class BookCreateSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=200)
    author = serializers.CharField(max_length=150)
    isbn = serializers.CharField(max_length=32, required=False, allow_blank=True, default="")
    edition = serializers.CharField(max_length=32, required=False, allow_blank=True, default="")
    category = serializers.CharField(max_length=100)
    description = serializers.CharField(required=False, allow_blank=True, default="")


class BookUpdateSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=200, required=False)
    author = serializers.CharField(max_length=150, required=False)
    isbn = serializers.CharField(max_length=32, required=False, allow_blank=True)
    edition = serializers.CharField(max_length=32, required=False, allow_blank=True)
    category = serializers.CharField(max_length=100, required=False)
    description = serializers.CharField(required=False, allow_blank=True)


class BookCopySerializer(serializers.ModelSerializer):
    book_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = BookCopy
        fields = ["id", "book_id", "copy_code", "status", "condition_note"]


class BookCopyCreateSerializer(serializers.Serializer):
    copy_code = serializers.CharField(
        max_length=40, validators=[UniqueValidator(BookCopy.objects.all())]
    )
    condition_note = serializers.CharField(required=False, allow_blank=True, default="")


class BookCopyUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=CopyStatus.choices, required=False)
    condition_note = serializers.CharField(required=False, allow_blank=True)
