from django.urls import path

from .views import (
    LoginView,
    LogoutView,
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
]
