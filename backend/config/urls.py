from django.urls import include, path

urlpatterns = [
    path("api/health/", include("apps.health.urls")),
    path("api/auth/", include("apps.auth.urls")),
    path("api/audit/", include("apps.audit.urls")),
    # Endpoint Prometheus — exposé uniquement sur le réseau interne Docker,
    # jamais directement vers Internet (nginx ne le proxifie pas).
    path("", include("django_prometheus.urls")),
]
