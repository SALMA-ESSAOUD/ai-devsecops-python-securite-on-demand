from django.conf import settings
from django.urls import include, path
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
)
from rest_framework.permissions import AllowAny

urlpatterns = [
    path("api/health/", include("apps.health.urls")),
    path("api/auth/", include("apps.auth.urls")),
    path("api/audit/", include("apps.audit.urls")),
    path("api/catalogue/", include("apps.catalogue.urls")),
    path("api/commandes/", include("apps.missions.urls")),
    path("api/rapports/", include("apps.rapports.urls")),
    path("api/chat/", include("apps.chatbot.urls")),
    path("api/payments/", include("apps.payments.urls")),
    # Endpoint Prometheus — exposé uniquement sur le réseau interne Docker,
    # jamais directement vers Internet (nginx ne le proxifie pas).
    path("", include("django_prometheus.urls")),
]

# Documentation OpenAPI : publique en développement et en CI (Schemathesis
# tourne avec config.settings.dev), désactivée par défaut en production pour
# ne pas publier la carte complète de l'API (API9, inventaire). Pour
# l'activer quand même, définir API_DOCS_PUBLIQUES = True dans les settings.
if settings.DEBUG or getattr(settings, "API_DOCS_PUBLIQUES", False):
    urlpatterns += [
        path(
            "api/schema/",
            SpectacularAPIView.as_view(permission_classes=[AllowAny]),
            name="schema",
        ),
        path(
            "api/schema/swagger-ui/",
            SpectacularSwaggerView.as_view(permission_classes=[AllowAny]),
            name="swagger-ui",
        ),
        path(
            "api/schema/redoc/",
            SpectacularRedocView.as_view(permission_classes=[AllowAny]),
            name="redoc",
        ),
    ]
