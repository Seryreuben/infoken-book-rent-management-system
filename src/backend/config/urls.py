from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

apps = ["accounts", "books", "rentals", "payments", "notifications", "news"]

urlpatterns = [
    path("api/schema/", SpectacularAPIView.as_view(permission_classes=[]), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema", permission_classes=[])),
    *[path("api/v1/", include(f"{app}.urls")) for app in apps],
]
