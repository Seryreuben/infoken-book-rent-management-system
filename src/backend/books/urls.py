from django.urls import path

from . import views

urlpatterns = [
    path("books/", views.BookListCreateView.as_view()),
    path("books/<int:pk>/", views.BookDetailView.as_view()),
    path("books/<int:pk>/copies/", views.BookCopyListCreateView.as_view()),
    path("copies/<int:pk>/", views.CopyDetailView.as_view()),
]
