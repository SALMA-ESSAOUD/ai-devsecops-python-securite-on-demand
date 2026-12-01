from django.urls import include, path

urlpatterns = [
    path("api/health/", include("apps.health.urls")),
    path("api/auth/", include("apps.auth.urls")),
    path("api/audit/", include("apps.audit.urls")),
]
