from rest_framework.response import Response
from rest_framework.settings import api_settings
from rest_framework.views import APIView

from accounts.permissions import IsActiveUser, IsAdmin, IsLenderOrAdmin

from .serializers import (
    BookCopyCreateSerializer,
    BookCopySerializer,
    BookCopyUpdateSerializer,
    BookCreateSerializer,
    BookSerializer,
    BookUpdateSerializer,
)
from .services import (
    create_book,
    create_copy,
    get_book,
    get_copy,
    list_books,
    list_copies,
    update_book,
    update_copy,
)


class BookListCreateView(APIView):
    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAdmin()]
        return [IsActiveUser()]

    def get(self, request):
        paginator = api_settings.DEFAULT_PAGINATION_CLASS()
        books = list_books(
            search=request.query_params.get("search", ""),
            category=request.query_params.get("category", ""),
            available=request.query_params.get("available", ""),
        )
        page = paginator.paginate_queryset(books, request, view=self)
        return paginator.get_paginated_response(BookSerializer(page, many=True).data)

    def post(self, request):
        serializer = BookCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        book = create_book(serializer.validated_data)
        return Response(BookSerializer(book).data, status=201)


class BookDetailView(APIView):
    def get_permissions(self):
        if self.request.method == "PATCH":
            return [IsAdmin()]
        return [IsActiveUser()]

    def get(self, request, pk):
        book = get_book(pk)
        return Response(BookSerializer(book).data)

    def patch(self, request, pk):
        book = get_book(pk)
        serializer = BookUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = update_book(book, serializer.validated_data)
        return Response(BookSerializer(updated).data)


class BookCopyListCreateView(APIView):
    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAdmin()]
        return [IsLenderOrAdmin()]

    def get(self, request, pk):
        book = get_book(pk)
        copies = list_copies(book)
        return Response(BookCopySerializer(copies, many=True).data)

    def post(self, request, pk):
        book = get_book(pk)
        serializer = BookCopyCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        copy = create_copy(book, serializer.validated_data)
        return Response(BookCopySerializer(copy).data, status=201)


class CopyDetailView(APIView):
    permission_classes = [IsAdmin]

    def patch(self, request, pk):
        copy = get_copy(pk)
        serializer = BookCopyUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = update_copy(copy, serializer.validated_data)
        return Response(BookCopySerializer(updated).data)
