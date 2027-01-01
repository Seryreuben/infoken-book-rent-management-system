from django.urls import path

from . import views

urlpatterns = [
    path("rentals/<int:pk>/payments/online/", views.OnlinePaymentCreateView.as_view()),
    path("rentals/<int:pk>/payments/cash/", views.CashPaymentCreateView.as_view()),
    path("payments/", views.PaymentListView.as_view()),
    path("payments/verify/<str:tx_ref>/", views.PaymentVerifyView.as_view()),
    path("payments/webhook/", views.PaymentWebhookView.as_view()),
    path("payments/<int:pk>/refund/", views.PaymentRefundView.as_view()),
]
