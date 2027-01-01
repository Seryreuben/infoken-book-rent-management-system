import pytest
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import AccountStatus, Department, Role, StudentProfile, User

pytestmark = pytest.mark.django_db


def auth_headers(user):
    token = str(RefreshToken.for_user(user).access_token)
    return {"HTTP_AUTHORIZATION": f"Bearer {token}"}


def make_staff(id_number, role):
    return User.objects.create_user(
        id_number=id_number,
        password="Str0ng-pass!",
        full_name=f"Staff {id_number}",
        phone="+251900000000",
        role=role,
        account_status=AccountStatus.ACTIVE,
    )


def make_student(id_number, full_name="Sample Student", status=AccountStatus.ACTIVE, dept=None):
    dept = dept or Department.objects.get_or_create(name="SE")[0]
    user = User.objects.create_user(
        id_number=id_number,
        password="Str0ng-pass!",
        full_name=full_name,
        phone="+251911000000",
        role=Role.STUDENT,
        account_status=status,
    )
    StudentProfile.objects.create(user=user, department=dept, dorm_block="12", dorm_number="204")
    return user


def test_list_students_filter_and_permissions(client):
    lender = make_staff("LEN-1", Role.LENDER)
    student = make_student("STU-1", full_name="Abebe Kebede", status=AccountStatus.ACTIVE)
    make_student("STU-2", full_name="Marta Alemu", status=AccountStatus.PENDING_APPROVAL)

    assert client.get("/api/v1/students/", **auth_headers(student)).status_code == 403

    all_res = client.get("/api/v1/students/", **auth_headers(lender))
    assert all_res.status_code == 200
    assert all_res.json()["count"] == 2

    search_res = client.get("/api/v1/students/?search=abebe", **auth_headers(lender))
    assert search_res.json()["count"] == 1
    assert search_res.json()["results"][0]["id_number"] == "STU-1"

    pending_res = client.get(
        "/api/v1/students/?account_status=PENDING_APPROVAL", **auth_headers(lender)
    )
    assert pending_res.json()["count"] == 1
    assert pending_res.json()["results"][0]["id_number"] == "STU-2"


def test_create_student_at_desk_returns_temp_password(client):
    lender = make_staff("LEN-2", Role.LENDER)
    dept = Department.objects.create(name="Computer Science")
    payload = {
        "full_name": "Desk Student",
        "id_number": "DESK-1",
        "phone": "+251922000000",
        "dorm_block": "5",
        "dorm_number": "101",
        "department_id": dept.id,
    }

    res = client.post(
        "/api/v1/students/", payload, content_type="application/json", **auth_headers(lender)
    )
    assert res.status_code == 201
    data = res.json()
    assert data["user"]["account_status"] == "ACTIVE"
    assert data["user"]["must_change_password"] is True
    assert data["user"]["department"] == {"id": dept.id, "name": "Computer Science"}
    temp_password = data["temporary_password"]
    assert temp_password

    login = client.post(
        "/api/v1/auth/login/",
        {"id_number": "DESK-1", "password": temp_password},
        content_type="application/json",
    )
    assert login.status_code == 200
    token = login.json()["access"]
    blocked = client.get("/api/v1/news/", HTTP_AUTHORIZATION=f"Bearer {token}")
    assert blocked.status_code == 403
    assert blocked.json()["code"] == "PASSWORD_CHANGE_REQUIRED"


def test_update_and_reset_student_password(client):
    lender = make_staff("LEN-3", Role.LENDER)
    dept2 = Department.objects.create(name="IT")
    student = make_student("STU-3", status=AccountStatus.PENDING_APPROVAL)

    patch_res = client.patch(
        f"/api/v1/students/{student.id}/",
        {"account_status": "ACTIVE", "dorm_block": "9", "department_id": dept2.id},
        content_type="application/json",
        **auth_headers(lender),
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["account_status"] == "ACTIVE"
    assert patch_res.json()["dorm_block"] == "9"
    assert patch_res.json()["department"]["id"] == dept2.id

    reset_res = client.post(
        f"/api/v1/students/{student.id}/reset-password/", **auth_headers(lender)
    )
    assert reset_res.status_code == 200
    new_temp = reset_res.json()["temporary_password"]
    assert new_temp

    old_login = client.post(
        "/api/v1/auth/login/",
        {"id_number": "STU-3", "password": "Str0ng-pass!"},
        content_type="application/json",
    )
    assert old_login.status_code == 401

    new_login = client.post(
        "/api/v1/auth/login/",
        {"id_number": "STU-3", "password": new_temp},
        content_type="application/json",
    )
    assert new_login.status_code == 200

    missing = client.patch(
        f"/api/v1/students/{lender.id}/",
        {"account_status": "BLOCKED"},
        content_type="application/json",
        **auth_headers(lender),
    )
    assert missing.status_code == 404
    assert missing.json()["code"] == "NOT_FOUND"


def test_staff_and_departments_admin_only(client):
    admin = make_staff("ADM-1", Role.ADMIN)
    lender = make_staff("LEN-4", Role.LENDER)

    assert client.get("/api/v1/staff/", **auth_headers(lender)).status_code == 403
    assert client.get("/api/v1/staff/", **auth_headers(admin)).json()["count"] == 2

    bad_role = client.post(
        "/api/v1/staff/",
        {"full_name": "Bad", "id_number": "BAD-1", "phone": "1", "role": "STUDENT"},
        content_type="application/json",
        **auth_headers(admin),
    )
    assert bad_role.status_code == 400
    assert bad_role.json()["code"] == "VALIDATION_ERROR"

    created_staff = client.post(
        "/api/v1/staff/",
        {"full_name": "New Lender", "id_number": "LEN-5", "phone": "2", "role": "LENDER"},
        content_type="application/json",
        **auth_headers(admin),
    )
    assert created_staff.status_code == 201
    assert created_staff.json()["user"]["role"] == "LENDER"
    assert created_staff.json()["user"]["department"] is None
    assert created_staff.json()["temporary_password"]

    assert (
        client.post(
            "/api/v1/departments/",
            {"name": "Law"},
            content_type="application/json",
            **auth_headers(lender),
        ).status_code
        == 403
    )

    dept_res = client.post(
        "/api/v1/departments/",
        {"name": "Law"},
        content_type="application/json",
        **auth_headers(admin),
    )
    assert dept_res.status_code == 201
    assert dept_res.json()["name"] == "Law"

    dup_res = client.post(
        "/api/v1/departments/",
        {"name": "Law"},
        content_type="application/json",
        **auth_headers(admin),
    )
    assert dup_res.status_code == 400
    assert dup_res.json()["code"] == "VALIDATION_ERROR"

    public_list = client.get("/api/v1/departments/")
    assert public_list.status_code == 200
    assert any(d["name"] == "Law" for d in public_list.json())
