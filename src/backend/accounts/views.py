from django.contrib.auth import authenticate
from django.utils import timezone
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.settings import api_settings
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from common.errors import ApiError

from .models import Department
from .permissions import IsAdmin, IsLenderOrAdmin
from .serializers import (
    DepartmentSerializer,
    RegisterSerializer,
    StaffCreateSerializer,
    StudentCreateSerializer,
    StudentUpdateSerializer,
    UserSerializer,
)
from .services import (
    create_department,
    create_staff,
    create_student_at_desk,
    get_student,
    list_staff,
    list_students,
    reset_student_password,
    update_student,
)


def check_temp_password(user):
    expires = user.temp_password_expires_at
    if user.must_change_password and expires and expires < timezone.now():
        raise ApiError("TEMP_PASSWORD_EXPIRED", "Ask the desk for a new password.", 401)


class RegisterView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(UserSerializer(serializer.save()).data, status=201)


class LoginView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        user = authenticate(
            id_number=request.data.get("id_number"), password=request.data.get("password")
        )
        if user is None:
            raise ApiError("INVALID_CREDENTIALS", "Wrong ID number or password.", 401)
        if user.account_status != "ACTIVE":
            raise ApiError("ACCOUNT_NOT_ACTIVE", "Your account is not active.", 403)
        check_temp_password(user)
        refresh = RefreshToken.for_user(user)
        return Response({"access": str(refresh.access_token), "refresh": str(refresh),
                         "user": UserSerializer(user).data})


class ChangePasswordView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        user = request.user
        check_temp_password(user)
        if not user.check_password(request.data.get("old_password", "")):
            raise ApiError("VALIDATION_ERROR", "Old password is wrong.")
        new = request.data.get("new_password", "")
        RegisterSerializer().fields["password"].run_validation(new)
        user.set_password(new)
        user.must_change_password = False
        user.temp_password_expires_at = None
        user.save()
        return Response(status=204)


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(UserSerializer(request.user).data)


class DepartmentListView(APIView):
    def get_authenticators(self):
        if self.request and self.request.method == "GET":
            return []
        return super().get_authenticators()

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAdmin()]
        return [AllowAny()]

    def get(self, request):
        departments = Department.objects.order_by("name")
        return Response(DepartmentSerializer(departments, many=True).data)

    def post(self, request):
        serializer = DepartmentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        department = create_department(serializer.validated_data["name"])
        return Response(DepartmentSerializer(department).data, status=201)


class StudentListCreateView(APIView):
    permission_classes = [IsLenderOrAdmin]

    def get(self, request):
        paginator = api_settings.DEFAULT_PAGINATION_CLASS()
        students = list_students(
            search=request.query_params.get("search", ""),
            account_status=request.query_params.get("account_status", ""),
        )
        page = paginator.paginate_queryset(students, request, view=self)
        return paginator.get_paginated_response(UserSerializer(page, many=True).data)

    def post(self, request):
        serializer = StudentCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user, temp_password = create_student_at_desk(serializer.validated_data)
        return Response(
            {"user": UserSerializer(user).data, "temporary_password": temp_password},
            status=201,
        )


class StudentDetailView(APIView):
    permission_classes = [IsLenderOrAdmin]

    def patch(self, request, pk):
        student = get_student(pk)
        serializer = StudentUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = update_student(student, serializer.validated_data)
        return Response(UserSerializer(updated).data)


class StudentResetPasswordView(APIView):
    permission_classes = [IsLenderOrAdmin]

    def post(self, request, pk):
        student = get_student(pk)
        temp_password = reset_student_password(student)
        return Response({"temporary_password": temp_password})


class StaffListCreateView(APIView):
    permission_classes = [IsAdmin]

    def get(self, request):
        paginator = api_settings.DEFAULT_PAGINATION_CLASS()
        staff = list_staff()
        page = paginator.paginate_queryset(staff, request, view=self)
        return paginator.get_paginated_response(UserSerializer(page, many=True).data)

    def post(self, request):
        serializer = StaffCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user, temp_password = create_staff(serializer.validated_data)
        return Response(
            {"user": UserSerializer(user).data, "temporary_password": temp_password},
            status=201,
        )
