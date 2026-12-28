from rest_framework.permissions import BasePermission

from common.errors import ApiError


class IsActiveUser(BasePermission):
    roles = None

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if user.account_status != "ACTIVE":
            raise ApiError("ACCOUNT_NOT_ACTIVE", "Your account is not active.", 403)
        if user.must_change_password:
            raise ApiError("PASSWORD_CHANGE_REQUIRED", "Change your password first.", 403)
        return self.roles is None or user.role in self.roles


class IsStudent(IsActiveUser):
    roles = ["STUDENT"]


class IsLenderOrAdmin(IsActiveUser):
    roles = ["LENDER", "ADMIN"]


class IsAdmin(IsActiveUser):
    roles = ["ADMIN"]
