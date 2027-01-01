import secrets
from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from common.errors import ApiError

from .models import AccountStatus, Department, Role, StudentProfile, User

TEMP_PASSWORD_TTL = timedelta(days=7)


def generate_temp_password():
    return secrets.token_urlsafe(9)


def list_students(search="", account_status=""):
    queryset = User.objects.filter(role=Role.STUDENT).select_related("profile__department")
    if account_status:
        queryset = queryset.filter(account_status=account_status)
    if search:
        queryset = queryset.filter(
            Q(id_number__icontains=search)
            | Q(full_name__icontains=search)
            | Q(phone__icontains=search)
        )
    return queryset.order_by("-created_at", "-id")


def get_student(student_id):
    student = (
        User.objects.filter(pk=student_id, role=Role.STUDENT)
        .select_related("profile__department")
        .first()
    )
    if student is None:
        raise ApiError("NOT_FOUND", "Student not found.", 404)
    return student


@transaction.atomic
def create_student_at_desk(data):
    profile_data = {
        "department": data["department"],
        "dorm_block": data["dorm_block"],
        "dorm_number": data["dorm_number"],
    }
    temp_password = generate_temp_password()
    user = User.objects.create_user(
        id_number=data["id_number"],
        password=temp_password,
        full_name=data["full_name"],
        phone=data["phone"],
        role=Role.STUDENT,
        account_status=AccountStatus.ACTIVE,
        must_change_password=True,
        temp_password_expires_at=timezone.now() + TEMP_PASSWORD_TTL,
    )
    StudentProfile.objects.create(user=user, **profile_data)
    return user, temp_password


@transaction.atomic
def update_student(student, data):
    user_changed = False
    for field in ("account_status", "phone"):
        if field in data:
            setattr(student, field, data[field])
            user_changed = True
    if user_changed:
        student.save()

    profile = getattr(student, "profile", None)
    if profile is not None:
        profile_changed = False
        for field in ("department", "dorm_block", "dorm_number"):
            if field in data:
                setattr(profile, field, data[field])
                profile_changed = True
        if profile_changed:
            profile.save()
    return student


def reset_student_password(student):
    temp_password = generate_temp_password()
    student.set_password(temp_password)
    student.must_change_password = True
    student.temp_password_expires_at = timezone.now() + TEMP_PASSWORD_TTL
    student.save()
    return temp_password


def list_staff():
    return User.objects.filter(role__in=[Role.LENDER, Role.ADMIN]).order_by("-created_at", "-id")


def create_staff(data):
    temp_password = generate_temp_password()
    user = User.objects.create_user(
        id_number=data["id_number"],
        password=temp_password,
        full_name=data["full_name"],
        phone=data["phone"],
        role=data["role"],
        account_status=AccountStatus.ACTIVE,
        must_change_password=True,
        temp_password_expires_at=timezone.now() + TEMP_PASSWORD_TTL,
    )
    return user, temp_password


def create_department(name):
    return Department.objects.create(name=name)
