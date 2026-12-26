from django.urls import path

from .mfa import (
    MFAActivateView,
    MFAConfirmView,
    MFADeactivateView,
    MFAVerifyView,
)
from .views import (
    ChangementEmailView,
    ChangementMotDePasseView,
    ConfirmationEmailView,
    LoginView,
    LogoutView,
    MFALoginView,
    MeView,
    PasswordResetConfirmView,
    PasswordResetRequestView,
    RegisterView,
    TokenRefreshSecureView,
)

urlpatterns = [
    path("inscription/", RegisterView.as_view(), name="auth-inscription"),
    path("connexion/", LoginView.as_view(), name="auth-connexion"),
    path("deconnexion/", LogoutView.as_view(), name="auth-deconnexion"),
    path("refresh/", TokenRefreshSecureView.as_view(), name="auth-refresh"),
    path("moi/", MeView.as_view(), name="auth-moi"),
    path(
        "reinitialisation/",
        PasswordResetRequestView.as_view(),
        name="auth-reinit-request",
    ),
    path(
        "reinitialisation/confirmer/",
        PasswordResetConfirmView.as_view(),
        name="auth-reinit-confirm",
    ),
    path(
        "mot-de-passe/",
        ChangementMotDePasseView.as_view(),
        name="auth-mot-de-passe",
    ),
    path("email/", ChangementEmailView.as_view(), name="auth-email"),
    path(
        "email/confirmer/",
        ConfirmationEmailView.as_view(),
        name="auth-email-confirmer",
    ),
    # MFA TOTP
    path("mfa/activer/", MFAActivateView.as_view(), name="mfa-activer"),
    path("mfa/confirmer/", MFAConfirmView.as_view(), name="mfa-confirmer"),
    path("mfa/verifier/", MFAVerifyView.as_view(), name="mfa-verifier"),
    path("mfa/connexion/", MFALoginView.as_view(), name="mfa-connexion"),
    path("mfa/desactiver/", MFADeactivateView.as_view(), name="mfa-desactiver"),
]
