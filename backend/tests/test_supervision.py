"""
Tests : IP réelle derrière le proxy (T04/T01), journalisation et métriques des
paiements (T17), journaux JSON masqués (ENF-S13), purge 90 jours.
"""
import json
import logging
from datetime import timedelta
from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import stripe
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import RequestFactory, override_settings
from django.utils import timezone
from prometheus_client import REGISTRY
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.audit.journalisation import (
    MASQUE,
    FiltreDonneesSensibles,
    JsonFormatter,
    masquer_texte,
)
from apps.audit.models import ActionType, AuditLog, Result
from apps.audit.utils import get_client_ip, log_action

pytestmark = pytest.mark.django_db

URL_WEBHOOK = "/api/payments/webhook/"


# ── IP du client derrière le reverse proxy ────────────────────────────────────


def _requete(xff=None, remote="10.0.0.2"):
    meta = {"REMOTE_ADDR": remote}
    if xff is not None:
        meta["HTTP_X_FORWARDED_FOR"] = xff
    return RequestFactory().get("/", **meta)


@override_settings(NUM_PROXIES=1)
def test_ip_ajoutee_par_notre_proxy():
    assert get_client_ip(_requete("203.0.113.7")) == "203.0.113.7"


@override_settings(NUM_PROXIES=1)
def test_ip_falsifiee_par_le_client_ignoree():
    """Le client envoie « X-Forwarded-For: 1.2.3.4 », nginx y ajoute la vraie."""
    assert get_client_ip(_requete("1.2.3.4, 203.0.113.7")) == "203.0.113.7"


@override_settings(NUM_PROXIES=2)
def test_ip_deux_proxies():
    assert get_client_ip(_requete("1.2.3.4, 203.0.113.7, 10.0.0.5")) == "203.0.113.7"


@override_settings(NUM_PROXIES=1)
def test_ip_valeur_non_ip_repli_remote_addr():
    assert get_client_ip(_requete("<script>")) == "10.0.0.2"


@override_settings(NUM_PROXIES=0)
def test_sans_proxy_en_tete_ignore():
    assert get_client_ip(_requete("1.2.3.4")) == "10.0.0.2"


@override_settings(NUM_PROXIES=1)
def test_sans_en_tete_remote_addr():
    assert get_client_ip(_requete()) == "10.0.0.2"


# ── Métriques alimentées par log_action ───────────────────────────────────────


def _valeur(nom, **labels):
    return REGISTRY.get_sample_value(nom, labels) or 0.0


@pytest.mark.parametrize(
    ("action", "result", "label"),
    [
        (ActionType.PAIEMENT_CONFIRME, Result.SUCCES, "confirme"),
        (ActionType.PAIEMENT_ECHEC, Result.ECHEC, "echec"),
    ],
)
def test_log_action_compte_les_paiements(action, result, label):
    avant = _valeur("secondemand_payment_total", result=label)
    log_action(None, action=action, result=result)
    assert _valeur("secondemand_payment_total", result=label) == avant + 1


def test_log_action_compte_les_telechargements_reussis():
    nom = "secondemand_report_download_total"
    avant = _valeur(nom)
    log_action(None, action=ActionType.RAPPORT_TELECHARGE, result=Result.SUCCES)
    log_action(None, action=ActionType.RAPPORT_TELECHARGE, result=Result.ECHEC)
    assert _valeur(nom) == avant + 1


# ── Webhook Stripe journalisé ─────────────────────────────────────────────────


def _evenement(type_, metadata=None):
    return SimpleNamespace(
        id=f"evt_{type_}",
        type=type_,
        data=SimpleNamespace(
            object=SimpleNamespace(id="pi_sup", metadata=metadata or {})
        ),
    )


def _poster_webhook():
    return APIClient().post(
        URL_WEBHOOK,
        data=b"{}",
        content_type="application/json",
        HTTP_STRIPE_SIGNATURE="t=1,v1=sig",
    )


@patch("apps.payments.views.stripe.Webhook.construct_event")
def test_webhook_signature_invalide_journalisee(mock_construct):
    mock_construct.side_effect = stripe.error.SignatureVerificationError(
        "Invalid signature", "sig_header"
    )
    assert _poster_webhook().status_code == 400
    assert AuditLog.objects.filter(
        action=ActionType.PAIEMENT_ECHEC,
        target_type="webhook",
        detail="signature webhook invalide",
    ).exists()


@patch("apps.payments.views.mark_commande_paid")
@patch("apps.payments.views.stripe.Webhook.construct_event")
def test_webhook_paiement_confirme_journalise(mock_construct, _mark):
    mock_construct.return_value = _evenement(
        "payment_intent.succeeded", {"commande_id": "c-123"}
    )
    assert _poster_webhook().status_code == 200
    entree = AuditLog.objects.get(action=ActionType.PAIEMENT_CONFIRME)
    assert entree.target_id == "c-123"
    assert entree.result == Result.SUCCES
    assert "pi_sup" in entree.detail


@patch("apps.payments.views.stripe.Webhook.construct_event")
def test_webhook_paiement_refuse_journalise(mock_construct):
    mock_construct.return_value = _evenement("payment_intent.payment_failed")
    assert _poster_webhook().status_code == 200
    assert AuditLog.objects.filter(
        action=ActionType.PAIEMENT_ECHEC, target_id="pi_sup", result=Result.ECHEC
    ).exists()


# ── Journaux JSON sans données sensibles ──────────────────────────────────────


def _formater(message, *args, **extra):
    record = logging.LogRecord("test", logging.INFO, __file__, 1, message, args, None)
    for cle, valeur in extra.items():
        setattr(record, cle, valeur)
    FiltreDonneesSensibles().filter(record)
    return json.loads(JsonFormatter().format(record))


def test_json_structure():
    ligne = _formater("commande %s créée", "abc")
    assert ligne["message"] == "commande abc créée"
    assert ligne["niveau"] == "INFO"
    assert ligne["journal"] == "test"
    assert "horodatage" in ligne


@pytest.mark.parametrize(
    "secret",
    [
        "Authorization: Bearer eyJhbGciOi.eyJzdWIiOjF9.c2lnbmF0dXJl",
        "password=MotdepasseA1",
        '{"refresh": "x", "token": "abcdef123"}',
        "carte 4242 4242 4242 4242",
        "clé sk_test_51HabcdefghijKLMN",
    ],
)
def test_message_masque(secret):
    ligne = _formater("requête : %s", secret)
    assert MASQUE in ligne["message"]
    for fragment in ("MotdepasseA1", "abcdef123", "4242 4242", "51Habcdefghij"):
        assert fragment not in ligne["message"]
    assert "c2lnbmF0dXJl" not in ligne["message"]


def test_champs_extra_sensibles_masques():
    ligne = _formater(
        "connexion",
        password="MotdepasseA1",
        donnees={"email": "a@b.fr", "mfa_jeton": "secret-ticket"},
        commande_id="c-1",
    )
    assert ligne["password"] == MASQUE
    assert ligne["donnees"] == {"email": "a@b.fr", "mfa_jeton": MASQUE}
    assert ligne["commande_id"] == "c-1"


def test_texte_anodin_inchange():
    texte = "commande 3f2b1c9e-0000-4a1b-9c3d-123456789abc passée à EN_COURS"
    assert masquer_texte(texte) == texte


def test_logging_configure_en_json():
    from django.conf import settings

    assert settings.LOGGING["handlers"]["console"]["formatter"] == "json"
    assert "donnees_sensibles" in settings.LOGGING["handlers"]["console"]["filters"]


# ── Purge du journal d'audit ──────────────────────────────────────────────────


@pytest.fixture
def journal():
    user = User.objects.create_user(email="purge@exemple.com", password="Pass1234!")
    maintenant = timezone.now()
    for jours in (10, 89, 91, 400):
        entree = AuditLog.objects.create(action=ActionType.CONNEXION, actor=user)
        AuditLog.objects.filter(pk=entree.pk).update(
            created_at=maintenant - timedelta(days=jours)
        )
    return user


def _purger(*args):
    sortie = StringIO()
    call_command("purger_journal_audit", *args, stdout=sortie)
    return sortie.getvalue()


def test_purge_90_jours_par_defaut(journal):
    sortie = _purger()
    assert "2 entrée(s)" in sortie
    assert AuditLog.objects.count() == 2
    limite = timezone.now() - timedelta(days=90)
    assert not AuditLog.objects.filter(created_at__lt=limite).exists()


def test_purge_simulation_ne_supprime_rien(journal):
    assert "2 entrée(s)" in _purger("--simulation")
    assert AuditLog.objects.count() == 4


def test_purge_duree_personnalisee(journal):
    _purger("--jours", "365")
    assert AuditLog.objects.count() == 3


def test_purge_duree_trop_courte_refusee(journal):
    with pytest.raises(CommandError):
        _purger("--jours", "1")
    assert AuditLog.objects.count() == 4
