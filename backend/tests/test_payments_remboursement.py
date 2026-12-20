"""Remboursement par l'administrateur (TP2, partie 2, Q13).

Règles vérifiées : réservé à l'administrateur, au plus un remboursement par
commande, commande payée uniquement, trace d'audit, panne de Hyperswitch.
"""

import json
from unittest.mock import patch

import pytest
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import Role, User
from apps.audit.models import ActionType, AuditLog, Result
from apps.catalogue.models import Offre
from apps.missions.models import Commande
from apps.payments.hyperswitch_client import HyperswitchError
from apps.payments.models import Recu, Remboursement, StatutRemboursement
from apps.payments.services import maj_remboursement_depuis_webhook
from tests.outils_mfa import avec_mfa

pytestmark = pytest.mark.django_db

REMBOURSER = "apps.payments.services.hyperswitch_client.rembourser"
LIRE_REMBOURSEMENT = "apps.payments.services.hyperswitch_client.lire_remboursement"
INCONNU = "00000000-0000-4000-8000-000000000000"


def _api(user=None):
    api = APIClient()
    if user is not None:
        api.credentials(
            HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}"
        )
    return api


def _url(commande_id):
    return f"/api/payments/admin/commandes/{commande_id}/remboursement/"


@pytest.fixture
def client_user():
    return User.objects.create_user(email="client@test.com", password="Pass1234!")


@pytest.fixture
def admin():
    return avec_mfa(User.objects.create_user(
        email="admin@test.com", password="AdminPass1", role=Role.ADMIN
    ))


@pytest.fixture
def commande_payee(client_user):
    commande = Commande.objects.creer(
        client=client_user,
        offre=Offre.objects.get(slug="test-intrusion"),
        perimetre_type="domaine",
        perimetre_valeur="exemple-fictif.com",
    )
    commande.marquer_payee()
    Recu.objects.create(
        commande=commande,
        user=client_user,
        montant_centimes=commande.montant_centimes,
        devise=commande.devise,
        reference_paiement="pay_abc",
    )
    return commande


def _reponse_ok(statut="succeeded"):
    return {"refund_id": "ref_123", "payment_id": "pay_abc", "status": statut}


@patch(REMBOURSER, return_value=_reponse_ok())
def test_admin_rembourse(mock_rembourser, admin, commande_payee):
    rep = _api(admin).post(
        _url(commande_payee.pk), {"motif": "Retour client"}, format="json"
    )

    assert rep.status_code == 201, rep.data
    assert rep.data["statut"] == StatutRemboursement.REUSSI
    assert rep.data["reference_remboursement"] == "ref_123"
    # Montant pris côté serveur (le reçu), jamais dans la requête.
    mock_rembourser.assert_called_once_with(
        payment_id="pay_abc",
        montant_centimes=commande_payee.montant_centimes,
        motif="Retour client",
    )
    log = AuditLog.objects.get(action=ActionType.REMBOURSEMENT)
    assert log.result == Result.SUCCES
    assert log.actor == admin


@patch(REMBOURSER, return_value=_reponse_ok())
def test_double_remboursement_refuse(mock_rembourser, admin, commande_payee):
    api = _api(admin)
    assert (
        api.post(
            _url(commande_payee.pk), {"motif": "Retour"}, format="json"
        ).status_code
        == 201
    )
    rep = api.post(_url(commande_payee.pk), {"motif": "Encore"}, format="json")

    assert rep.status_code == 409
    assert mock_rembourser.call_count == 1
    assert Remboursement.objects.filter(commande=commande_payee).count() == 1
    assert (
        AuditLog.objects.filter(
            action=ActionType.REMBOURSEMENT, result=Result.ECHEC
        ).count()
        == 1
    )


def test_client_ne_peut_pas_rembourser(client_user, commande_payee):
    with patch(REMBOURSER) as mock_rembourser:
        rep = _api(client_user).post(
            _url(commande_payee.pk), {"motif": "Moi"}, format="json"
        )
    assert rep.status_code == 403
    mock_rembourser.assert_not_called()


def test_anonyme_ne_peut_pas_rembourser(commande_payee):
    rep = _api().post(_url(commande_payee.pk), {"motif": "Anonyme"}, format="json")
    assert rep.status_code == 401


def test_admin_desactive_ne_peut_plus_rembourser(admin, commande_payee):
    """
    Départ d'un employé (T27) : désactiver le compte coupe tout de suite
    l'accès, même avec un jeton d'accès encore valide, et le refresh token
    ne permet plus d'en obtenir un nouveau.
    """
    refresh = RefreshToken.for_user(admin)
    api = APIClient()
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {refresh.access_token}")
    admin.is_active = False
    admin.save()

    with patch(REMBOURSER) as mock_rembourser:
        rep = api.post(_url(commande_payee.pk), {"motif": "Parti"}, format="json")
    assert rep.status_code == 401
    mock_rembourser.assert_not_called()

    rep = APIClient().post(
        "/api/auth/refresh/", {"refresh": str(refresh)}, format="json"
    )
    assert rep.status_code == 401
    assert "access" not in rep.data


def test_commande_non_payee_refusee(admin, client_user):
    commande = Commande.objects.creer(
        client=client_user,
        offre=Offre.objects.get(slug="test-intrusion"),
        perimetre_type="domaine",
        perimetre_valeur="exemple-fictif.com",
    )
    with patch(REMBOURSER) as mock_rembourser:
        rep = _api(admin).post(_url(commande.pk), {"motif": "Rien"}, format="json")
    assert rep.status_code == 409
    mock_rembourser.assert_not_called()
    assert AuditLog.objects.filter(
        action=ActionType.REMBOURSEMENT, result=Result.ECHEC
    ).exists()


def test_commande_inconnue_404(admin):
    rep = _api(admin).post(_url(INCONNU), {"motif": "Rien"}, format="json")
    assert rep.status_code == 404


@pytest.mark.parametrize("corps", [{}, {"motif": ""}, {"motif": "x" * 300}])
def test_motif_obligatoire(admin, commande_payee, corps):
    with patch(REMBOURSER) as mock_rembourser:
        rep = _api(admin).post(_url(commande_payee.pk), corps, format="json")
    assert rep.status_code == 400
    mock_rembourser.assert_not_called()


def test_panne_hyperswitch_puis_nouvel_essai(admin, commande_payee):
    api = _api(admin)
    with patch(REMBOURSER, side_effect=HyperswitchError("panne")):
        rep = api.post(_url(commande_payee.pk), {"motif": "Retour"}, format="json")
    assert rep.status_code == 503
    remboursement = Remboursement.objects.get(commande=commande_payee)
    assert remboursement.statut == StatutRemboursement.ECHEC
    assert AuditLog.objects.filter(
        action=ActionType.REMBOURSEMENT, result=Result.ECHEC
    ).exists()

    # Un remboursement en échec peut être retenté, sur la même ligne.
    with patch(REMBOURSER, return_value=_reponse_ok()):
        rep = api.post(_url(commande_payee.pk), {"motif": "Retour"}, format="json")
    assert rep.status_code == 201
    assert Remboursement.objects.filter(commande=commande_payee).count() == 1


def test_statut_mis_a_jour_par_webhook(admin, commande_payee):
    with patch(REMBOURSER, return_value=_reponse_ok(statut="pending")):
        _api(admin).post(_url(commande_payee.pk), {"motif": "Retour"}, format="json")
    remboursement = Remboursement.objects.get(commande=commande_payee)
    assert remboursement.statut == StatutRemboursement.EN_COURS

    with patch(LIRE_REMBOURSEMENT, return_value=_reponse_ok()) as mock_lire:
        maj_remboursement_depuis_webhook(
            json.loads('{"refund_id": "ref_123", "status": "succeeded"}')
        )
    mock_lire.assert_called_once_with("ref_123")
    remboursement.refresh_from_db()
    assert remboursement.statut == StatutRemboursement.REUSSI


def test_webhook_remboursement_relu_par_api(admin, commande_payee):
    """Vuln-08 : le corps d'un webhook refund_* ne fait pas foi. Avec la clé de
    signature volée, un faux « échec » ne rouvre pas le remboursement."""
    with patch(REMBOURSER, return_value=_reponse_ok()):
        _api(admin).post(_url(commande_payee.pk), {"motif": "Retour"}, format="json")

    with patch(LIRE_REMBOURSEMENT, return_value=_reponse_ok(statut="succeeded")):
        maj_remboursement_depuis_webhook({"refund_id": "ref_123", "status": "failed"})
    remboursement = Remboursement.objects.get(commande=commande_payee)
    assert remboursement.statut == StatutRemboursement.REUSSI

    with patch(REMBOURSER) as mock_rembourser:
        rep = _api(admin).post(
            _url(commande_payee.pk), {"motif": "Retour"}, format="json"
        )
    assert rep.status_code == 409
    mock_rembourser.assert_not_called()


def test_webhook_remboursement_inconnu_sans_appel_api():
    with patch(LIRE_REMBOURSEMENT) as mock_lire:
        maj_remboursement_depuis_webhook(
            {"refund_id": "ref_inconnu", "status": "failed"}
        )
    mock_lire.assert_not_called()


def test_webhook_remboursement_api_injoignable_503(admin, commande_payee):
    import hashlib
    import hmac
    import secrets

    from django.conf import settings

    from apps.payments.models import ProcessedPaymentEvent

    settings.HYPERSWITCH_WEBHOOK_KEY = "cle-webhook-" + secrets.token_hex(24)
    with patch(REMBOURSER, return_value=_reponse_ok(statut="pending")):
        _api(admin).post(_url(commande_payee.pk), {"motif": "Retour"}, format="json")
    payload = json.dumps({
        "event_id": "evt_refund_1", "event_type": "refund_succeeded",
        "content": {"type": "refund_details",
                    "object": {"refund_id": "ref_123", "status": "succeeded"}},
    }).encode()
    signature = hmac.new(
        settings.HYPERSWITCH_WEBHOOK_KEY.encode(), payload, hashlib.sha512
    ).hexdigest()
    with patch(LIRE_REMBOURSEMENT, side_effect=HyperswitchError("panne")):
        rep = APIClient().post(
            "/api/payments/webhook/", data=payload, content_type="application/json",
            HTTP_X_WEBHOOK_SIGNATURE_512=signature,
        )
    assert rep.status_code == 503
    assert not ProcessedPaymentEvent.objects.filter(event_id="evt_refund_1").exists()
    remboursement = Remboursement.objects.get(commande=commande_payee)
    assert remboursement.statut == StatutRemboursement.EN_COURS
