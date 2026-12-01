"""
Vues d'authentification (tâche 2.1) avec journalisation d'audit (tâche 2.2).

Endpoints :
  POST /api/auth/inscription/   — crée un compte (public)
  POST /api/auth/connexion/     — retourne access + refresh JWT (public, rate-limited)
  POST /api/auth/deconnexion/   — révoque le refresh token (authentifié)
  POST /api/auth/refresh/       — émet un nouvel access token + rotation (public)
  GET  /api/auth/moi/           — profil de l'utilisateur connecté (authentifié)
"""
from typing import ClassVar

from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenRefreshView

from apps.audit.metrics import auth_login_total, auth_register_total
from apps.audit.models import ActionType, Result
from apps.audit.utils import log_action

from .serializers import LoginSerializer, RegisterSerializer, UserMeSerializer
from .throttles import LoginRateThrottle


class RegisterView(APIView):
    """
    Inscription — EF-01.
    Accès public (AllowAny) : seul endpoint qui échappe au refus par défaut.
    """

    authentication_classes: ClassVar[list] = []
    permission_classes: ClassVar[list] = [AllowAny]

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        log_action(
            request=request,
            action=ActionType.INSCRIPTION,
            actor=user,
            target_type="utilisateur",
            target_id=str(user.id),
            result=Result.SUCCES,
        )
        auth_register_total.labels(result="succes").inc()
        return Response(
            {"detail": "Compte créé. Vous pouvez maintenant vous connecter."},
            status=status.HTTP_201_CREATED,
        )


class LoginView(APIView):
    """
    Connexion — EF-02.
    Rate-limit : 5 tentatives / 15 min par IP (ENF-S02).
    Retourne access_token (15 min) et refresh_token (7 jours).
    """

    authentication_classes: ClassVar[list] = []
    permission_classes: ClassVar[list] = [AllowAny]
    throttle_classes: ClassVar[list] = [LoginRateThrottle]

    def post(self, request):
        serializer = LoginSerializer(
            data=request.data, context={"request": request}
        )
        if not serializer.is_valid():
            log_action(
                request=request,
                action=ActionType.ECHEC_CONNEXION,
                actor=None,
                target_type="email",
                target_id=str(request.data.get("email", ""))[:128],
                result=Result.ECHEC,
            )
            auth_login_total.labels(result="echec").inc()
            return Response(
                serializer.errors, status=status.HTTP_400_BAD_REQUEST
            )
        user = serializer.user
        log_action(
            request=request,
            action=ActionType.CONNEXION,
            actor=user,
            target_type="utilisateur",
            target_id=str(user.id),
            result=Result.SUCCES,
        )
        auth_login_total.labels(result="succes").inc()
        return Response(serializer.validated_data, status=status.HTTP_200_OK)


class LogoutView(APIView):
    """
    Déconnexion — EF-06.
    Révoque le refresh token fourni (blacklist SimpleJWT).
    L'access token reste valide jusqu'à son expiration (15 min max).
    """

    permission_classes: ClassVar[list] = [IsAuthenticated]

    def post(self, request):
        refresh_token = request.data.get("refresh")
        if not refresh_token:
            return Response(
                {"detail": "Le champ 'refresh' est requis."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            token = RefreshToken(refresh_token)
            token.blacklist()
        except TokenError:
            return Response(
                {"detail": "Token invalide ou déjà révoqué."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        log_action(
            request=request,
            action=ActionType.DECONNEXION,
            actor=request.user,
            target_type="utilisateur",
            target_id=str(request.user.id),
            result=Result.SUCCES,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class TokenRefreshSecureView(TokenRefreshView):
    """
    Rafraîchissement du token — rotation activée via SIMPLE_JWT.
    L'ancien refresh token est révoqué, un nouveau est émis.
    """

    authentication_classes: ClassVar[list] = []
    permission_classes: ClassVar[list] = [AllowAny]


class MeView(APIView):
    """
    Profil de l'utilisateur connecté — EF-06.
    Retourne uniquement les champs non-sensibles.
    """

    permission_classes: ClassVar[list] = [IsAuthenticated]

    def get(self, request):
        serializer = UserMeSerializer(request.user)
        return Response(serializer.data)
