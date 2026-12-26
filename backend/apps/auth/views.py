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

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenRefreshView

from apps.accounts.models import AppareilTOTP, Role
from apps.audit.metrics import auth_login_total, auth_register_total
from apps.audit.models import ActionType, Result
from apps.audit.utils import log_action

from . import verrouillage
from .authentification import revoquer_session
from .email import (
    envoyer_confirmation_email,
    prevenir_ancienne_adresse,
    send_reset_email,
)
from .mfa import (
    emettre_ticket_mfa,
    lire_ticket_mfa,
    mfa_active,
    refus_code_trop_rapide,
    refus_mot_de_passe,
    reponse_compte_verrouille,
)
from .serializers import (
    ChangementEmailSerializer,
    ChangementMotDePasseSerializer,
    ConfirmationEmailSerializer,
    LoginSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    RegisterSerializer,
    UserMeSerializer,
    valider_nouveau_mot_de_passe,
)
from .throttles import ChangementEmailThrottle, LoginRateThrottle
from .tokens import (
    generate_reset_token,
    generer_jeton_email,
    jeton_email_actuel,
    lire_jeton_email,
    verify_reset_token,
)

User = get_user_model()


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


class CompteBlocagesIP:
    """Compte les connexions bloquées par ``LoginRateThrottle``.

    La vue n'est alors pas exécutée : sans ce compteur, une attaque depuis une
    seule adresse IP reste invisible pour l'alerte T01."""

    def throttled(self, request, wait):
        auth_login_total.labels(result="bloque").inc()
        super().throttled(request, wait)


class LoginView(CompteBlocagesIP, APIView):
    """
    Connexion — EF-02, EF-03.

    Protections (ENF-S02, T01) :
      - throttle par IP : 5 requêtes / 15 min (LoginRateThrottle) ;
      - verrouillage par compte : 5 échecs / 15 min, puis 429 même avec le
        bon mot de passe (apps.auth.verrouillage).

    Réponse :
      - MFA activé : ``{"mfa_requis": true, "mfa_jeton": ...}`` et AUCUN jeton
        JWT ; le client termine par POST /api/auth/mfa/connexion/ ;
      - sinon : access (15 min) + refresh (7 jours). Un administrateur sans
        MFA reçoit en plus ``"mfa_configuration_requise": true``.
    """

    authentication_classes: ClassVar[list] = []
    permission_classes: ClassVar[list] = [AllowAny]
    throttle_classes: ClassVar[list] = [LoginRateThrottle]

    def post(self, request):
        email = str(request.data.get("email", ""))[:254]
        if verrouillage.est_verrouille(email):
            return reponse_compte_verrouille(request, email)

        serializer = LoginSerializer(
            data=request.data, context={"request": request}
        )
        if not serializer.is_valid():
            verrouillage.enregistrer_echec(email)
            # Pas de log_action ici : authenticate() émet user_login_failed,
            # déjà journalisé par apps/audit/signals.py (une seule entrée par
            # échec, sinon compteurs et alertes seraient doublés).
            auth_login_total.labels(result="echec").inc()
            return Response(
                serializer.errors, status=status.HTTP_400_BAD_REQUEST
            )

        user = serializer.user
        if mfa_active(user):
            # Premier facteur validé : on ne délivre pas encore de JWT.
            log_action(
                request=request,
                action=ActionType.CONNEXION,
                actor=user,
                target_type="mfa",
                target_id=str(user.id),
                result=Result.SUCCES,
                detail="mot de passe valide, code TOTP attendu",
            )
            return Response(
                {"mfa_requis": True, "mfa_jeton": emettre_ticket_mfa(user)},
                status=status.HTTP_200_OK,
            )

        verrouillage.reinitialiser(email)
        log_action(
            request=request,
            action=ActionType.CONNEXION,
            actor=user,
            target_type="utilisateur",
            target_id=str(user.id),
            result=Result.SUCCES,
        )
        auth_login_total.labels(result="succes").inc()
        data = dict(serializer.validated_data)
        if user.role == Role.ADMIN:
            data["mfa_configuration_requise"] = True
        return Response(data, status=status.HTTP_200_OK)


class MFALoginView(CompteBlocagesIP, APIView):
    """
    Deuxième étape de la connexion (EF-03) : ``{"mfa_jeton", "code"}``.

    Les échecs comptent dans le verrouillage par compte : 5 codes faux en
    15 minutes bloquent le compte. django-otp refuse la réutilisation d'un
    code déjà accepté (rejeu).
    """

    authentication_classes: ClassVar[list] = []
    permission_classes: ClassVar[list] = [AllowAny]
    throttle_classes: ClassVar[list] = [LoginRateThrottle]

    def post(self, request):
        ticket = str(request.data.get("mfa_jeton", ""))
        code = str(request.data.get("code", "")).replace(" ", "").strip()
        user = lire_ticket_mfa(ticket) if ticket else None
        if user is None:
            return Response(
                {"detail": "Session de connexion expirée. Reconnectez-vous."},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        if verrouillage.est_verrouille(user.email):
            return reponse_compte_verrouille(request, user.email)

        device = AppareilTOTP.objects.filter(user=user, confirmed=True).first()
        refus = refus_code_trop_rapide(device) if device is not None else None
        if refus or device is None or not code or not device.verify_token(code):
            verrouillage.enregistrer_echec(user.email)
            log_action(
                request=request,
                action=ActionType.ECHEC_CONNEXION,
                actor=user,
                target_type="mfa",
                target_id=str(user.id),
                result=Result.ECHEC,
                detail="code TOTP incorrect à la connexion",
            )
            auth_login_total.labels(result="echec").inc()
            return refus or Response(
                {"detail": "Code incorrect."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        verrouillage.reinitialiser(user.email)
        refresh = LoginSerializer.get_token(user)
        log_action(
            request=request,
            action=ActionType.CONNEXION,
            actor=user,
            target_type="utilisateur",
            target_id=str(user.id),
            result=Result.SUCCES,
            detail="connexion avec MFA",
        )
        auth_login_total.labels(result="succes").inc()
        return Response(
            {"access": str(refresh.access_token), "refresh": str(refresh)},
            status=status.HTTP_200_OK,
        )


class LogoutView(APIView):
    """
    Déconnexion — EF-06.
    Révoque le refresh token fourni (blacklist SimpleJWT) et ferme la session :
    le jeton d'accès est refusé immédiatement, sans attendre son expiration.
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
            revoquer_session(request.auth)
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


class ChangementMotDePasseView(APIView):
    """
    Changement du mot de passe par l'utilisateur connecté (ASVS V6.2.2, V6.2.3).

    Demande le mot de passe actuel. Toutes les sessions sont fermées ; une
    nouvelle paire de jetons garde l'utilisateur connecté sur cet appareil.
    """

    permission_classes: ClassVar[list] = [IsAuthenticated]

    def post(self, request):
        serializer = ChangementMotDePasseSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        refus = refus_mot_de_passe(request, "mot_de_passe")
        if refus is not None:
            return refus
        user = request.user
        nouveau = serializer.validated_data["new_password"]
        valider_nouveau_mot_de_passe(nouveau, user, champ="new_password")
        user.set_password(nouveau)
        user.save()
        log_action(
            request=request,
            action=ActionType.REINIT_MDP,
            actor=user,
            target_type="utilisateur",
            target_id=str(user.id),
            result=Result.SUCCES,
            detail="mot de passe changé, autres sessions fermées",
        )
        refresh = LoginSerializer.get_token(user)
        return Response(
            {"access": str(refresh.access_token), "refresh": str(refresh)},
            status=status.HTTP_200_OK,
        )


class ChangementEmailView(APIView):
    """
    Demande de changement d'adresse e-mail — EF-06.

    Exige le mot de passe actuel. L'adresse ne change qu'après un clic sur le
    lien envoyé à la nouvelle : elle sert à se connecter et à réinitialiser le
    mot de passe. La réponse ne révèle pas si l'adresse est déjà prise.
    """

    permission_classes: ClassVar[list] = [IsAuthenticated]
    throttle_classes: ClassVar[list] = [ChangementEmailThrottle]

    def post(self, request):
        serializer = ChangementEmailSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        refus = refus_mot_de_passe(request, "email")
        if refus is not None:
            return refus
        user = request.user
        nouvel_email = serializer.validated_data["email"]
        if nouvel_email == user.email:
            return Response(
                {"email": ["C'est déjà votre adresse."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not User.objects.filter(email=nouvel_email).exists():
            envoyer_confirmation_email(
                nouvel_email, generer_jeton_email(user, nouvel_email)
            )
        return Response(
            {
                "detail": (
                    "Si cette adresse est disponible, un lien de confirmation "
                    "valable 15 minutes vient d'y être envoyé."
                )
            }
        )


class ConfirmationEmailView(APIView):
    """
    Confirmation du changement d'adresse — EF-06.

    Public : le lien peut être ouvert sur un autre appareil. Le jeton signé, à
    usage unique, est la seule preuve demandée.
    """

    authentication_classes: ClassVar[list] = []
    permission_classes: ClassVar[list] = [AllowAny]

    def post(self, request):
        serializer = ConfirmationEmailSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        ancien_email = self._changer(serializer.validated_data["jeton"], request)
        if ancien_email is None:
            return Response(
                {"detail": "Lien invalide ou expiré."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        prevenir_ancienne_adresse(ancien_email)
        return Response({"detail": "Adresse e-mail modifiée."})

    @staticmethod
    def _changer(jeton, request):
        """Applique le changement ; renvoie l'ancienne adresse, ou None."""
        contenu = lire_jeton_email(jeton)
        if contenu is None:
            return None
        uid, nouvel_email, empreinte = contenu
        try:
            with transaction.atomic():
                # Verrou : le même lien ouvert deux fois ne sert qu'une fois.
                user = User.objects.select_for_update().filter(pk=uid).first()
                if (
                    user is None
                    or not user.is_active
                    or not jeton_email_actuel(user, empreinte)
                ):
                    return None
                ancien_email = user.email
                user.email = nouvel_email
                user.save(update_fields=["email"])
        except IntegrityError:
            # Adresse prise par un autre compte entre-temps.
            return None
        log_action(
            request=request,
            action=ActionType.EMAIL_MODIFIE,
            actor=user,
            target_type="utilisateur",
            target_id=str(user.id),
            result=Result.SUCCES,
            detail="adresse e-mail changée après confirmation",
        )
        return ancien_email


class PasswordResetRequestView(APIView):
    """
    Demande de réinitialisation du mot de passe — EF-05.

    Répond toujours avec le même message quel que soit le résultat
    (ne révèle pas si l'email existe).
    """

    authentication_classes: ClassVar[list] = []
    permission_classes: ClassVar[list] = [AllowAny]
    throttle_classes: ClassVar[list] = [LoginRateThrottle]

    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]

        try:
            user = User.objects.get(email=email.strip().lower())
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
    change, ce qui invalide la signature), comme tous les JWT déjà émis.
    """

    authentication_classes: ClassVar[list] = []
    permission_classes: ClassVar[list] = [AllowAny]

    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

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

        valider_nouveau_mot_de_passe(serializer.validated_data["password"], user)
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
