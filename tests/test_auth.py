import pytest

from accounts.models import Department, User

pytestmark = pytest.mark.django_db


def payload():
    return {"full_name": "Sample Student", "id_number": "ID-1", "phone": "+251900000000",
            "dorm_block": "1", "dorm_number": "2", "password": "Str0ng-pass!",
            "department_id": Department.objects.get_or_create(name="SE")[0].id}


def test_register_is_pending_and_cannot_log_in(client):
    assert client.post("/api/v1/auth/register/", payload()).status_code == 415
    res = client.post("/api/v1/auth/register/", payload(), content_type="application/json")
    assert res.status_code == 201
    assert res.json()["account_status"] == "PENDING_APPROVAL"
    login = client.post("/api/v1/auth/login/", {"id_number": "ID-1", "password": "Str0ng-pass!"},
                        content_type="application/json")
    assert login.json()["code"] == "ACCOUNT_NOT_ACTIVE"


def test_duplicate_id_number(client):
    for _ in range(2):
        res = client.post("/api/v1/auth/register/", payload(), content_type="application/json")
    assert res.json()["code"] == "VALIDATION_ERROR"
    assert "id_number" in res.json()["fields"]


def test_login_then_me(client):
    User.objects.create_superuser("A-1", "Str0ng-pass!", full_name="A", phone="1")
    res = client.post("/api/v1/auth/login/", {"id_number": "A-1", "password": "Str0ng-pass!"},
                      content_type="application/json")
    token = res.json()["access"]
    me = client.get("/api/v1/auth/me/", HTTP_AUTHORIZATION=f"Bearer {token}")
    assert me.json()["role"] == "ADMIN"
    assert me.json()["department"] is None
    bad = client.get("/api/v1/auth/me/", HTTP_AUTHORIZATION="Bearer nonsense")
    assert bad.status_code == 401 and bad.json()["code"] == "TOKEN_EXPIRED"
