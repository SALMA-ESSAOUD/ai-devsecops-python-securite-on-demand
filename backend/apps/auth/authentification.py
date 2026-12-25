"""
Authentification JWT avec révocation immédiate (menace T02, ASVS 3.3.1, 3.3.3).

Un JWT reste valable jusqu'à son expiration. Deux contrôles permettent de le
refuser avant :

- le mot de passe a changé : l'empreinte ``hash_password`` du jeton ne
  correspond plus (CHECK_REVOKE_TOKEN) ; toutes les sessions sont fermées ;
- l'utilisateur s'est déconnecté : le claim ``sid``, commun à tous les jetons
  d'une même connexion (rotations comprises), est dans ``SessionRevoquee``.
"""
import uuid
from datetime import timedelta

from django.utils import timezone
from drf_spectacular.contrib.rest_framework_simplejwt import SimpleJWTScheme
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import AuthenticationFailed, InvalidToken
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.settings import api_settings

from apps.accounts.models import SessionRevoquee

CLAIM_SESSION = "sid"


def ouvrir_session(refresh):
    """Attache un identifiant de session au refresh token (et à ses accès)."""
    refresh[CLAIM_SESSION] = str(uuid.uuid4())
    return refresh


def revoquer_session(jeton) -> None:
    """Ferme la session du jeton présenté : accès et refresh refusés aussitôt."""
    sid = jeton.get(CLAIM_SESSION) if jeton else None
    if not sid:
        return
    maintenant = timezone.now()
    SessionRevoquee.objects.filter(expire_le__lt=maintenant).delete()
    # Au-delà de la durée d'un refresh, tous les jetons de la session ont expiré.
    SessionRevoquee.objects.get_or_create(
        sid=sid,
        defaults={
            "expire_le": maintenant
            + api_settings.REFRESH_TOKEN_LIFETIME
            + timedelta(minutes=1)
        },
    )


class JWTSessionAuthentication(JWTAuthentication):
    def get_user(self, validated_token):
        sid = validated_token.get(CLAIM_SESSION)
        if sid and SessionRevoquee.objects.filter(sid=sid).exists():
            raise InvalidToken("Session fermée.")
        # Compte actif et mot de passe inchangé : vérifiés par SimpleJWT.
        return super().get_user(validated_token)


class JWTSessionScheme(SimpleJWTScheme):
    """Même déclaration OpenAPI que SimpleJWT (Schemathesis, ZAP)."""

    target_class = "apps.auth.authentification.JWTSessionAuthentication"


class RefreshSessionSerializer(TokenRefreshSerializer):
    """SimpleJWT ne contrôle pas le changement de mot de passe au refresh :
    un refresh volé redonnait des jetons valides après une réinitialisation."""

    def validate(self, attrs):
        refresh = self.token_class(attrs["refresh"])
        try:
            JWTSessionAuthentication().get_user(refresh)
        except AuthenticationFailed as exc:
            raise InvalidToken("Session expirée. Reconnectez-vous.") from exc
        return super().validate(attrs)
