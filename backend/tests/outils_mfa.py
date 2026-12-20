"""Outil de test : administrateur avec MFA confirmée.

Depuis que la MFA est exigée côté serveur pour toute fonction
d'administration (``EstAdministrateur``, menace T25), un administrateur de
test doit posséder un appareil TOTP confirmé, comme en production."""

from django_otp.plugins.otp_totp.models import TOTPDevice


def avec_mfa(user):
    """Confirme un appareil TOTP pour ``user`` et le renvoie."""
    TOTPDevice.objects.get_or_create(
        user=user, name="totp", defaults={"confirmed": True}
    )
    return user
