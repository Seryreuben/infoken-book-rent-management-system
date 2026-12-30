import pytest
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import AccountStatus, Role, User
from news.models import NewsPost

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


def test_student_sees_only_published_news(client):
    admin = make_user("ADM-1", Role.ADMIN)
    lender = make_user("LEN-1", Role.LENDER)
    student = make_user("STU-1", Role.STUDENT)

    NewsPost.objects.create(title="Draft", body="Hidden", author=admin, is_published=False)
    published = NewsPost.objects.create(
        title="Published", body="Visible", author=admin, is_published=True
    )

    student_res = client.get("/api/v1/news/", **auth_headers(student))
    assert student_res.status_code == 200
    body = student_res.json()
    assert body["count"] == 1
    assert len(body["results"]) == 1
    assert body["results"][0]["id"] == published.id
    assert set(body["results"][0].keys()) == {
        "id",
        "title",
        "body",
        "is_published",
        "published_at",
    }

    lender_res = client.get("/api/v1/news/", **auth_headers(lender))
    assert lender_res.status_code == 200
    assert lender_res.json()["count"] == 2

    admin_res = client.get("/api/v1/news/", **auth_headers(admin))
    assert admin_res.status_code == 200
    assert admin_res.json()["count"] == 2


def test_only_admin_can_create_edit_or_delete(client):
    admin = make_user("ADM-2", Role.ADMIN)
    lender = make_user("LEN-2", Role.LENDER)
    student = make_user("STU-2", Role.STUDENT)

    payload = {"title": "Notice", "body": "Library closed Friday."}

    for user in (student, lender):
        res = client.post(
            "/api/v1/news/", payload, content_type="application/json", **auth_headers(user)
        )
        assert res.status_code == 403
        assert res.json()["code"] == "FORBIDDEN"

    created = client.post(
        "/api/v1/news/", payload, content_type="application/json", **auth_headers(admin)
    )
    assert created.status_code == 201
    post_id = created.json()["id"]

    for user in (student, lender):
        patch_res = client.patch(
            f"/api/v1/news/{post_id}/",
            {"title": "Hacked"},
            content_type="application/json",
            **auth_headers(user),
        )
        assert patch_res.status_code == 403
        assert patch_res.json()["code"] == "FORBIDDEN"

        del_res = client.delete(f"/api/v1/news/{post_id}/", **auth_headers(user))
        assert del_res.status_code == 403
        assert del_res.json()["code"] == "FORBIDDEN"

    updated = client.patch(
        f"/api/v1/news/{post_id}/",
        {"title": "Updated notice"},
        content_type="application/json",
        **auth_headers(admin),
    )
    assert updated.status_code == 200
    assert updated.json()["title"] == "Updated notice"

    deleted = client.delete(f"/api/v1/news/{post_id}/", **auth_headers(admin))
    assert deleted.status_code == 204
    assert NewsPost.objects.filter(pk=post_id).exists() is False

    missing = client.delete(f"/api/v1/news/{post_id}/", **auth_headers(admin))
    assert missing.status_code == 404
    assert missing.json()["code"] == "NOT_FOUND"


def test_published_at_lifecycle(client):
    admin = make_user("ADM-3", Role.ADMIN)
    headers = auth_headers(admin)

    # Create without is_published -> defaults to False, published_at is None
    draft_res = client.post(
        "/api/v1/news/",
        {"title": "Draft", "body": "Body"},
        content_type="application/json",
        **headers,
    )
    assert draft_res.status_code == 201
    draft = draft_res.json()
    assert draft["is_published"] is False
    assert draft["published_at"] is None
    post_id = draft["id"]

    # Publish -> sets published_at
    pub_res = client.patch(
        f"/api/v1/news/{post_id}/",
        {"is_published": True},
        content_type="application/json",
        **headers,
    )
    assert pub_res.status_code == 200
    original_published_at = pub_res.json()["published_at"]
    assert original_published_at is not None

    # Edit while still published -> keeps original published_at
    edit_res = client.patch(
        f"/api/v1/news/{post_id}/",
        {"title": "Edited", "is_published": True},
        content_type="application/json",
        **headers,
    )
    assert edit_res.status_code == 200
    assert edit_res.json()["title"] == "Edited"
    assert edit_res.json()["published_at"] == original_published_at

    # Unpublish -> resets published_at to None
    unpub_res = client.patch(
        f"/api/v1/news/{post_id}/",
        {"is_published": False},
        content_type="application/json",
        **headers,
    )
    assert unpub_res.status_code == 200
    assert unpub_res.json()["is_published"] is False
    assert unpub_res.json()["published_at"] is None

    # Create directly as published -> sets published_at immediately
    direct_res = client.post(
        "/api/v1/news/",
        {"title": "Live now", "body": "Details", "is_published": True},
        content_type="application/json",
        **headers,
    )
    assert direct_res.status_code == 201
    assert direct_res.json()["is_published"] is True
    assert direct_res.json()["published_at"] is not None


def test_unauthenticated_news_request_is_rejected(client):
    assert client.get("/api/v1/news/").status_code == 401
