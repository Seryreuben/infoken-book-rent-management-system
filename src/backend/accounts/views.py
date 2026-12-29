from django.contrib.auth import authenticate
from django.utils import timezone
from rest_framework import generics
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from common.errors import ApiError

from .models import Department
from .serializers import DepartmentSerializer, RegisterSerializer, UserSerializer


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


class DepartmentListView(generics.ListAPIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    pagination_class = None
    queryset = Department.objects.order_by("name")
    serializer_class = DepartmentSerializer
