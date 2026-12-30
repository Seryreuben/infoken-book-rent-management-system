from django.urls import path

from . import views

urlpatterns = [
    path("rentals/", views.RentalListCreateView.as_view()),
    path("rentals/walk-in/", views.RentalWalkInView.as_view()),
    path("rentals/<int:pk>/", views.RentalDetailView.as_view()),
    path("rentals/<int:pk>/approve/", views.RentalApproveView.as_view()),
    path("rentals/<int:pk>/reject/", views.RentalRejectView.as_view()),
    path("rentals/<int:pk>/cancel/", views.RentalCancelView.as_view()),
    path("rentals/<int:pk>/hand-over/", views.RentalHandOverView.as_view()),
    path("rentals/<int:pk>/return/", views.RentalReturnView.as_view()),
    path("dashboard/", views.DashboardView.as_view()),
]
