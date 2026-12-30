from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from . import views

urlpatterns = [
    path("auth/register/", views.RegisterView.as_view()),
    path("auth/login/", views.LoginView.as_view()),
    path("auth/refresh/", TokenRefreshView.as_view()),
    path("auth/change-password/", views.ChangePasswordView.as_view()),
    path("auth/me/", views.MeView.as_view()),
    path("departments/", views.DepartmentListView.as_view()),
    path("students/", views.StudentListCreateView.as_view()),
    path("students/<int:pk>/", views.StudentDetailView.as_view()),
    path("students/<int:pk>/reset-password/", views.StudentResetPasswordView.as_view()),
    path("staff/", views.StaffListCreateView.as_view()),
]
