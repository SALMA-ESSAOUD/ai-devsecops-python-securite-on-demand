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

from .email import send_reset_email
from .serializers import (
    LoginSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    RegisterSerializer,
    UserMeSerializer,
)
from .throttles import LoginRateThrottle
from .tokens import generate_reset_token, verify_reset_token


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


class PasswordResetRequestView(APIView):
    """
    Demande de réinitialisation du mot de passe — EF-05.

    Répond toujours avec le même message quel que soit le résultat
    (ne révèle pas si l'email existe — menace T04).
    """

    authentication_classes: ClassVar[list] = []
    permission_classes: ClassVar[list] = [AllowAny]
    throttle_classes: ClassVar[list] = [LoginRateThrottle]

    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]

        # Import ici pour éviter la circularité
        from django.contrib.auth import get_user_model
        User = get_user_model()
        try:
            user = User.objects.get(email=email)
            token = generate_reset_token(user)
            send_reset_email(user, token)
            log_action(
                request=request,
                action=ActionType.REINIT_MDP,
                actor=user,
                target_type="utilisateur",
                target_id=str(user.id),
                result=Result.SUCCES,
            )
        except User.DoesNotExist:
            # Silence volontaire — même réponse si l'email n'existe pas
            pass

        return Response(
            {
                "detail": (
                    "Si un compte correspond à cette adresse, un lien de "
                    "réinitialisation valable 15 minutes vous a été envoyé."
                )
            },
            status=status.HTTP_200_OK,
        )


class PasswordResetConfirmView(APIView):
    """
    Confirmation de la réinitialisation du mot de passe.

    Vérifie le token et met à jour le mot de passe.
    Le token est invalidé immédiatement après usage (le hash du mot de passe
    change, ce qui invalide la signature).
    """

    authentication_classes: ClassVar[list] = []
    permission_classes: ClassVar[list] = [AllowAny]

    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        from django.contrib.auth import get_user_model
        User = get_user_model()
        try:
            user = User.objects.get(pk=serializer.validated_data["uid"])
        except (User.DoesNotExist, Exception):
            return Response(
                {"detail": "Lien invalide ou expiré."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not verify_reset_token(user, serializer.validated_data["token"]):
            return Response(
                {"detail": "Lien invalide ou expiré."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        user.set_password(serializer.validated_data["password"])
        user.save()
        log_action(
            request=request,
            action=ActionType.REINIT_MDP,
            actor=user,
            target_type="utilisateur",
            target_id=str(user.id),
            result=Result.SUCCES,
            detail="mot de passe réinitialisé",
        )
        return Response(
            {"detail": "Mot de passe réinitialisé avec succès."},
            status=status.HTTP_200_OK,
        )
