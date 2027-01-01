from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from rest_framework import serializers
from rest_framework.validators import UniqueValidator

from .models import AccountStatus, Department, Role, StudentProfile, User


class DepartmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Department
        fields = ["id", "name"]


class UserSerializer(serializers.ModelSerializer):
    department = serializers.SerializerMethodField()
    dorm_block = serializers.CharField(source="profile.dorm_block", default=None)
    dorm_number = serializers.CharField(source="profile.dorm_number", default=None)

    class Meta:
        model = User
        fields = ["id", "id_number", "full_name", "phone", "role", "account_status",
                  "must_change_password", "department", "dorm_block", "dorm_number"]

    def get_department(self, user):
        profile = getattr(user, "profile", None)
        return DepartmentSerializer(profile.department).data if profile else None


class RegisterSerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=120)
    id_number = serializers.CharField(
        max_length=30, validators=[UniqueValidator(User.objects.all())]
    )
    phone = serializers.CharField(max_length=20)
    dorm_block = serializers.CharField(max_length=10)
    dorm_number = serializers.CharField(max_length=10)
    department_id = serializers.PrimaryKeyRelatedField(
        queryset=Department.objects.all(), source="department"
    )
    password = serializers.CharField(write_only=True, validators=[validate_password])

    @transaction.atomic
    def create(self, data):
        profile = {k: data.pop(k) for k in ("department", "dorm_block", "dorm_number")}
        user = User.objects.create_user(**data)
        StudentProfile.objects.create(user=user, **profile)
        return user


class StudentCreateSerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=120)
    id_number = serializers.CharField(
        max_length=30, validators=[UniqueValidator(User.objects.all())]
    )
    phone = serializers.CharField(max_length=20)
    dorm_block = serializers.CharField(max_length=10)
    dorm_number = serializers.CharField(max_length=10)
    department_id = serializers.PrimaryKeyRelatedField(
        queryset=Department.objects.all(), source="department"
    )


class StudentUpdateSerializer(serializers.Serializer):
    account_status = serializers.ChoiceField(choices=AccountStatus.choices, required=False)
    phone = serializers.CharField(max_length=20, required=False)
    dorm_block = serializers.CharField(max_length=10, required=False)
    dorm_number = serializers.CharField(max_length=10, required=False)
    department_id = serializers.PrimaryKeyRelatedField(
        queryset=Department.objects.all(), source="department", required=False
    )


class StaffCreateSerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=120)
    id_number = serializers.CharField(
        max_length=30, validators=[UniqueValidator(User.objects.all())]
    )
    phone = serializers.CharField(max_length=20)
    role = serializers.ChoiceField(choices=[Role.LENDER, Role.ADMIN])
