"""
Tests : IP réelle derrière le proxy (T04/T01), journalisation et métriques des
paiements (T17), journaux JSON masqués (ENF-S13), purge 90 jours.
"""
import hashlib
import hmac
import json
import logging
import secrets
from datetime import timedelta
from io import StringIO

import pytest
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
from tests.outils_audit import vieillir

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


# ── Webhook Hyperswitch journalisé ────────────────────────────────────────────


@pytest.fixture
def cle_webhook(settings):
    settings.HYPERSWITCH_WEBHOOK_KEY = "cle-webhook-" + secrets.token_hex(24)
    return settings.HYPERSWITCH_WEBHOOK_KEY


def _evenement(event_type, payment_id="pay_sup"):
    return json.dumps(
        {
            "event_id": f"evt_{secrets.token_hex(8)}",
            "event_type": event_type,
            "content": {"object": {"payment_id": payment_id, "metadata": {}}},
        }
    ).encode()


def _poster_webhook(payload, cle):
    signature = hmac.new(cle.encode(), payload, hashlib.sha512).hexdigest()
    return APIClient().post(
        URL_WEBHOOK,
        data=payload,
        content_type="application/json",
        HTTP_X_WEBHOOK_SIGNATURE_512=signature,
    )


def test_webhook_signature_invalide_journalisee(cle_webhook):
    rep = _poster_webhook(_evenement("payment_succeeded"), "mauvaise-cle")
    assert rep.status_code == 400
    assert AuditLog.objects.filter(
        action=ActionType.PAIEMENT_ECHEC,
        target_type="webhook",
        detail="signature webhook invalide",
    ).exists()


def test_webhook_signature_invalide_comptee(cle_webhook):
    avant = _valeur("secondemand_payment_total", result="echec")
    _poster_webhook(_evenement("payment_succeeded"), "mauvaise-cle")
    assert _valeur("secondemand_payment_total", result="echec") == avant + 1


def test_webhook_paiement_refuse_journalise(cle_webhook):
    rep = _poster_webhook(_evenement("payment_failed"), cle_webhook)
    assert rep.status_code == 200
    assert AuditLog.objects.filter(
        action=ActionType.PAIEMENT_ECHEC,
        target_type="paiement",
        target_id="pay_sup",
        result=Result.ECHEC,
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
        # Fausse clé assemblée à l'exécution : rien qui ressemble à un secret
        # dans le dépôt (Gitleaks).
        "clé " + "sk" + "_test_" + "51Habcdefghij" + "KLMN",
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
        vieillir(
            AuditLog.objects.filter(pk=entree.pk),
            maintenant - timedelta(days=jours),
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


def test_series_prometheus_initialisees_a_zero():
    """Une série absente puis à 1 a un increase() nul : les alertes « compte
    verrouillé » et « anomalie de paiement » exigent des séries à 0 dès le
    démarrage."""
    for nom, label in [
        ("secondemand_auth_login_total", "verrouille"),
        ("secondemand_payment_total", "echec"),
        ("secondemand_payment_total", "confirme"),
    ]:
        assert REGISTRY.get_sample_value(nom, {"result": label}) is not None
