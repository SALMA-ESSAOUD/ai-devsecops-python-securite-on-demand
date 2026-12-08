"""
Vues MFA TOTP (tâche 2.7) — EF-03.

Endpoints :
  POST /api/auth/mfa/activer/      — génère le secret TOTP et renvoie le QR code
  POST /api/auth/mfa/confirmer/    — valide le premier code et active le MFA
  POST /api/auth/mfa/verifier/     — vérifie un code TOTP (session déjà ouverte)
  POST /api/auth/mfa/connexion/    — 2e étape de connexion : ticket + code → JWT
  POST /api/auth/mfa/desactiver/   — désactive le MFA (mot de passe requis)

Flux :
  1. L'utilisateur appelle /activer/ → reçoit un QR code base64 à scanner.
  2. Il saisit le premier code dans /confirmer/ → le device est confirmé.
  3. À chaque connexion, /connexion/ renvoie un ticket MFA (5 min) au lieu
     des JWT ; /mfa/connexion/ échange ticket + code TOTP contre les JWT.

Sécurité :
  - MFA obligatoire pour l'admin (ENF requis).
  - Le secret TOTP est stocké par django-otp, jamais renvoyé après activation.
  - Le QR code est généré en mémoire, jamais stocké.
"""
import base64
import hashlib
import io
from typing import ClassVar

import qrcode
import qrcode.image.svg
from django.contrib.auth import get_user_model
from django.core import signing
from django_otp.plugins.otp_totp.models import TOTPDevice
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from apps.audit.metrics import auth_login_total
from apps.audit.models import ActionType, Result
from apps.audit.utils import log_action

from . import verrouillage
from .throttles import LoginRateThrottle

# ── Ticket MFA (entre le mot de passe et le code TOTP) ────────────────────────

_SEL_TICKET = "secondemand.auth.mfa-connexion"
DUREE_TICKET_SECONDES = 5 * 60


def mfa_active(user) -> bool:
    return TOTPDevice.objects.filter(user=user, confirmed=True).exists()


def _empreinte_mdp(user) -> str:
    # Le ticket devient invalide si le mot de passe change entre-temps.
    return hashlib.sha256(user.password.encode()).hexdigest()[:16]


def emettre_ticket_mfa(user) -> str:
    """Ticket signé (HMAC, SECRET_KEY), valable 5 min. Il ne donne accès à
    aucune ressource : il prouve seulement que le mot de passe a été validé."""
    return signing.dumps(
        {"uid": str(user.pk), "h": _empreinte_mdp(user)}, salt=_SEL_TICKET
    )


def lire_ticket_mfa(ticket: str):
    """Renvoie l'utilisateur du ticket, ou None si invalide ou expiré."""
    try:
        data = signing.loads(
            ticket, salt=_SEL_TICKET, max_age=DUREE_TICKET_SECONDES
        )
        user = get_user_model().objects.get(pk=data["uid"], is_active=True)
    except (signing.BadSignature, KeyError, ValueError, TypeError):
        return None
    except get_user_model().DoesNotExist:
        return None
    if data.get("h") != _empreinte_mdp(user):
        return None
    return user


def reponse_compte_verrouille(request, identifiant: str) -> Response:
    log_action(
        request=request,
        action=ActionType.ECHEC_CONNEXION,
        actor=None,
        target_type="email",
        target_id=str(identifiant)[:128],
        result=Result.ECHEC,
        detail="compte temporairement verrouillé",
    )
    auth_login_total.labels(result="verrouille").inc()
    return Response(
        {
            "detail": (
                "Trop de tentatives. Réessayez dans 15 minutes."
            )
        },
        status=status.HTTP_429_TOO_MANY_REQUESTS,
    )


def _get_or_create_device(user) -> TOTPDevice:
    """Retourne le device TOTP existant ou en crée un nouveau non confirmé."""
    device = TOTPDevice.objects.filter(user=user).first()
    if device is None:
        device = TOTPDevice.objects.create(
            user=user,
            name=f"totp-{user.email}",
            confirmed=False,
        )
    return device


def _generate_qr_base64(device: TOTPDevice, user) -> str:
    """Génère le QR code de provisionnement et le retourne en base64."""
    img = qrcode.make(
        device.config_url,
        image_factory=qrcode.image.svg.SvgImage,
    )
    buf = io.BytesIO()
    img.save(buf)
    return base64.b64encode(buf.getvalue()).decode()


class MFAActivateView(APIView):
    """
    Génère un secret TOTP et renvoie le QR code (base64 PNG).
    L'utilisateur scanne le QR code dans son application TOTP.
    """

    permission_classes: ClassVar[list] = [IsAuthenticated]

    def post(self, request):
        device = _get_or_create_device(request.user)
        if device.confirmed:
            return Response(
                {"detail": "Le MFA est déjà activé."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        qr_b64 = _generate_qr_base64(device, request.user)
        return Response(
            {
                "qr_code": f"data:image/svg+xml;base64,{qr_b64}",
                "detail": (
                    "Scannez le QR code avec votre application TOTP, "
                    "puis confirmez avec /mfa/confirmer/."
                ),
            },
            status=status.HTTP_200_OK,
        )


class MFAConfirmView(APIView):
    """
    Valide le premier code TOTP et marque le device comme confirmé.
    """

    permission_classes: ClassVar[list] = [IsAuthenticated]

    def post(self, request):
        code = str(request.data.get("code", "")).strip()
        if not code:
            return Response(
                {"detail": "Le champ 'code' est requis."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        device = TOTPDevice.objects.filter(
            user=request.user, confirmed=False
        ).first()
        if device is None:
            return Response(
                {"detail": "Aucun MFA en attente de confirmation."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if device.verify_token(code):
            device.confirmed = True
            device.save()
            log_action(
                request=request,
                action=ActionType.CONNEXION,
                actor=request.user,
                target_type="mfa",
                target_id=str(request.user.id),
                result=Result.SUCCES,
                detail="MFA TOTP activé",
            )
            return Response(
                {"detail": "MFA activé avec succès."},
                status=status.HTTP_200_OK,
            )
        return Response(
            {"detail": "Code incorrect."},
            status=status.HTTP_400_BAD_REQUEST,
        )


class MFAVerifyView(APIView):
    """
    Vérifie un code TOTP lors de la connexion.
    Appelé après /connexion/ si le MFA est activé.
    """

    permission_classes: ClassVar[list] = [IsAuthenticated]

    def post(self, request):
        code = str(request.data.get("code", "")).strip()
        if not code:
            return Response(
                {"detail": "Le champ 'code' est requis."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        device = TOTPDevice.objects.filter(
            user=request.user, confirmed=True
        ).first()
        if device is None:
            return Response(
                {"detail": "Le MFA n'est pas activé."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if device.verify_token(code):
            log_action(
                request=request,
                action=ActionType.CONNEXION,
                actor=request.user,
                target_type="mfa",
                target_id=str(request.user.id),
                result=Result.SUCCES,
                detail="code TOTP vérifié",
            )
            return Response(
                {"detail": "Code TOTP valide."},
                status=status.HTTP_200_OK,
            )
        log_action(
            request=request,
            action=ActionType.ECHEC_CONNEXION,
            actor=request.user,
            target_type="mfa",
            target_id=str(request.user.id),
            result=Result.ECHEC,
            detail="code TOTP incorrect",
        )
        return Response(
            {"detail": "Code incorrect."},
            status=status.HTTP_400_BAD_REQUEST,
        )


class MFADeactivateView(APIView):
    """
    Désactive le MFA après vérification du mot de passe.
    """

    permission_classes: ClassVar[list] = [IsAuthenticated]

    def post(self, request):
        password = request.data.get("password", "")
        if not request.user.check_password(password):
            return Response(
                {"detail": "Mot de passe incorrect."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        TOTPDevice.objects.filter(user=request.user).delete()
        log_action(
            request=request,
            action=ActionType.CONNEXION,
            actor=request.user,
            target_type="mfa",
            target_id=str(request.user.id),
            result=Result.SUCCES,
            detail="MFA TOTP désactivé",
        )
        return Response(
            {"detail": "MFA désactivé."},
            status=status.HTTP_200_OK,
        )


class MFALoginView(APIView):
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
        code = str(request.data.get("code", "")).strip()
        user = lire_ticket_mfa(ticket) if ticket else None
        if user is None:
            return Response(
                {"detail": "Session de connexion expirée. Reconnectez-vous."},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        if verrouillage.est_verrouille(user.email):
            return reponse_compte_verrouille(request, user.email)

        device = TOTPDevice.objects.filter(user=user, confirmed=True).first()
        if device is None or not code or not device.verify_token(code):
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
            return Response(
                {"detail": "Code incorrect."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        verrouillage.reinitialiser(user.email)
        refresh = RefreshToken.for_user(user)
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
