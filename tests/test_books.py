import pytest
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import AccountStatus, Role, User
from books.models import Book, BookCopy, CopyStatus

pytestmark = pytest.mark.django_db


def auth_headers(user):
    token = str(RefreshToken.for_user(user).access_token)
    return {"HTTP_AUTHORIZATION": f"Bearer {token}"}


def make_user(id_number, role):
    return User.objects.create_user(
        id_number=id_number,
        password="Str0ng-pass!",
        full_name=f"User {id_number}",
        phone="+251900000000",
        role=role,
        account_status=AccountStatus.ACTIVE,
    )


def test_list_filter_and_copy_counts(client):
    student = make_user("STU-1", Role.STUDENT)
    b1 = Book.objects.create(
        title="Clean Code", author="Robert Martin", category="Software", isbn="111"
    )
    b2 = Book.objects.create(
        title="Calculus", author="James Stewart", category="Math", isbn="222"
    )
    BookCopy.objects.create(book=b1, copy_code="BK1-01", status=CopyStatus.AVAILABLE)
    BookCopy.objects.create(book=b1, copy_code="BK1-02", status=CopyStatus.RENTED)
    BookCopy.objects.create(book=b2, copy_code="BK2-01", status=CopyStatus.DAMAGED)

    res = client.get("/api/v1/books/", **auth_headers(student))
    assert res.status_code == 200
    assert res.json()["count"] == 2
    by_id = {row["id"]: row for row in res.json()["results"]}
    assert by_id[b1.id]["total_copies"] == 2
    assert by_id[b1.id]["available_copies"] == 1
    assert by_id[b2.id]["total_copies"] == 1
    assert by_id[b2.id]["available_copies"] == 0

    assert client.get("/api/v1/books/?available=true", **auth_headers(student)).json()["count"] == 1
    assert client.get("/api/v1/books/?category=math", **auth_headers(student)).json()["count"] == 1
    assert client.get("/api/v1/books/?search=clean", **auth_headers(student)).json()["count"] == 1

    detail = client.get(f"/api/v1/books/{b1.id}/", **auth_headers(student))
    assert detail.status_code == 200
    assert set(detail.json().keys()) == {
        "id",
        "title",
        "author",
        "isbn",
        "edition",
        "category",
        "description",
        "total_copies",
        "available_copies",
    }

    assert client.get("/api/v1/books/9999/", **auth_headers(student)).status_code == 404


def test_books_and_copies_permissions_and_crud(client):
    admin = make_user("ADM-1", Role.ADMIN)
    lender = make_user("LEN-1", Role.LENDER)
    student = make_user("STU-2", Role.STUDENT)

    payload = {"title": "Django 5", "author": "Author", "category": "Web", "edition": "1"}

    for user in (student, lender):
        res = client.post(
            "/api/v1/books/", payload, content_type="application/json", **auth_headers(user)
        )
        assert res.status_code == 403
        assert res.json()["code"] == "FORBIDDEN"

    created = client.post(
        "/api/v1/books/", payload, content_type="application/json", **auth_headers(admin)
    )
    assert created.status_code == 201
    book_id = created.json()["id"]
    assert created.json()["total_copies"] == 0
    assert created.json()["available_copies"] == 0

    updated = client.patch(
        f"/api/v1/books/{book_id}/",
        {"edition": "2"},
        content_type="application/json",
        **auth_headers(admin),
    )
    assert updated.status_code == 200
    assert updated.json()["edition"] == "2"

    # Copies: student forbidden, lender can GET only, admin can POST and PATCH
    assert (
        client.get(f"/api/v1/books/{book_id}/copies/", **auth_headers(student)).status_code == 403
    )
    assert client.get(f"/api/v1/books/{book_id}/copies/", **auth_headers(lender)).status_code == 200
    assert (
        client.post(
            f"/api/v1/books/{book_id}/copies/",
            {"copy_code": "DJ-01"},
            content_type="application/json",
            **auth_headers(lender),
        ).status_code
        == 403
    )

    copy_res = client.post(
        f"/api/v1/books/{book_id}/copies/",
        {"copy_code": "DJ-01", "condition_note": "New"},
        content_type="application/json",
        **auth_headers(admin),
    )
    assert copy_res.status_code == 201
    copy_data = copy_res.json()
    assert copy_data["book_id"] == book_id
    assert copy_data["status"] == "AVAILABLE"

    dup_res = client.post(
        f"/api/v1/books/{book_id}/copies/",
        {"copy_code": "DJ-01"},
        content_type="application/json",
        **auth_headers(admin),
    )
    assert dup_res.status_code == 400
    assert dup_res.json()["code"] == "VALIDATION_ERROR"

    list_copies_res = client.get(f"/api/v1/books/{book_id}/copies/", **auth_headers(lender))
    assert list_copies_res.status_code == 200
    assert isinstance(list_copies_res.json(), list)
    assert len(list_copies_res.json()) == 1

    patch_copy = client.patch(
        f"/api/v1/copies/{copy_data['id']}/",
        {"status": "DAMAGED", "condition_note": "Torn cover"},
        content_type="application/json",
        **auth_headers(admin),
    )
    assert patch_copy.status_code == 200
    assert patch_copy.json()["status"] == "DAMAGED"
    assert patch_copy.json()["condition_note"] == "Torn cover"

    # Available count reflects the damaged copy automatically
    refreshed = client.get(f"/api/v1/books/{book_id}/", **auth_headers(student)).json()
    assert refreshed["total_copies"] == 1
    assert refreshed["available_copies"] == 0
