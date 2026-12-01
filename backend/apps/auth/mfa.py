"""
Vues MFA TOTP (tâche 2.7) — EF-03.

Endpoints :
  POST /api/auth/mfa/activer/      — génère le secret TOTP et renvoie le QR code
  POST /api/auth/mfa/confirmer/    — valide le premier code et active le MFA
  POST /api/auth/mfa/verifier/     — vérifie un code TOTP lors de la connexion
  POST /api/auth/mfa/desactiver/   — désactive le MFA (mot de passe requis)

Flux :
  1. L'utilisateur appelle /activer/ → reçoit un QR code base64 à scanner.
  2. Il saisit le premier code dans /confirmer/ → le device est confirmé.
  3. À chaque connexion, /verifier/ est appelé avec le code TOTP.

Sécurité :
  - MFA obligatoire pour l'admin (ENF requis).
  - Le secret TOTP est stocké par django-otp, jamais renvoyé après activation.
  - Le QR code est généré en mémoire, jamais stocké.
"""
import base64
import io
from typing import ClassVar

import qrcode
from django_otp.plugins.otp_totp.models import TOTPDevice
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.models import ActionType, Result
from apps.audit.utils import log_action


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
    otpauth_url = device.config_url.replace(
        "otpauth://totp/",
        f"otpauth://totp/SecOnDemand:{user.email}?issuer=SecOnDemand&",
    )
    # Reconstruit proprement l'URL
    otpauth_url = (
        f"otpauth://totp/SecOnDemand:{user.email}"
        f"?secret={device.bin_key.hex()}&issuer=SecOnDemand"
    )
    img = qrcode.make(device.config_url)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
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
                "qr_code": f"data:image/png;base64,{qr_b64}",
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
