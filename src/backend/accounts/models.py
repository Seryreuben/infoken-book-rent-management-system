from django.contrib.auth.models import AbstractBaseUser, BaseUserManager
from django.db import models


class Role(models.TextChoices):
    STUDENT = "STUDENT"
    LENDER = "LENDER"
    ADMIN = "ADMIN"


class AccountStatus(models.TextChoices):
    PENDING_APPROVAL = "PENDING_APPROVAL"
    ACTIVE = "ACTIVE"
    BLOCKED = "BLOCKED"


class UserManager(BaseUserManager):
    def create_user(self, id_number, password, **extra):
        user = self.model(id_number=id_number, **extra)
        user.set_password(password)
        user.save()
        return user

    def create_superuser(self, id_number, password, **extra):
        extra.update(role=Role.ADMIN, account_status=AccountStatus.ACTIVE)
        return self.create_user(id_number, password, **extra)


class User(AbstractBaseUser):
    id_number = models.CharField(max_length=30, unique=True)
    full_name = models.CharField(max_length=120)
    phone = models.CharField(max_length=20)
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.STUDENT)
    account_status = models.CharField(
        max_length=20, choices=AccountStatus.choices, default=AccountStatus.PENDING_APPROVAL
    )
    must_change_password = models.BooleanField(default=False)
    temp_password_expires_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = UserManager()
    USERNAME_FIELD = "id_number"
    REQUIRED_FIELDS = ["full_name", "phone"]


class Department(models.Model):
    name = models.CharField(max_length=120, unique=True)


class StudentProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    department = models.ForeignKey(Department, on_delete=models.PROTECT)
    dorm_block = models.CharField(max_length=10)
    dorm_number = models.CharField(max_length=10)
