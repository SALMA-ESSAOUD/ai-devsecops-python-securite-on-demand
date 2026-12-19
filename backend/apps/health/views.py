from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response


@extend_schema(responses={200: OpenApiTypes.OBJECT})
@api_view(["GET"])
@permission_classes([AllowAny])
# Pas de quota : le healthcheck Docker l'appelle toutes les 30 s (2 880 fois
# par jour, au-delà du quota anonyme de 100/jour), et la vue ne doit dépendre
# ni de la base ni du cache partagé.
@throttle_classes([])
def health_check(request):
    """Renvoie {"status": "ok"} — utilisée par les health-checks des orchestrateurs."""
    return Response({"status": "ok"})
