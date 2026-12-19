"""Signature HMAC-SHA512 des webhooks Hyperswitch (TP2, partie 5)."""
import hashlib
import hmac

import pytest
from django.conf import settings

from apps.payments.signature import InvalidWebhookSignature, verify_webhook_signature

CLE_TEST = "cle-de-test-webhook-" + "x" * 20  # >= 32 caractères
PAYLOAD = b'{"event_type": "payment_succeeded"}'


def _signer(payload: bytes, cle: str = CLE_TEST) -> str:
    return hmac.new(cle.encode(), payload, hashlib.sha512).hexdigest()


@pytest.fixture(autouse=True)
def cle_webhook(monkeypatch):
    monkeypatch.setattr(settings, "HYPERSWITCH_WEBHOOK_KEY", CLE_TEST)


def test_signature_valide_acceptee():
    verify_webhook_signature(PAYLOAD, _signer(PAYLOAD))


def test_signature_en_majuscules_acceptee():
    verify_webhook_signature(PAYLOAD, _signer(PAYLOAD).upper())


def test_signature_falsifiee_rejetee():
    with pytest.raises(InvalidWebhookSignature):
        verify_webhook_signature(PAYLOAD, "a" * 128)


def test_corps_modifie_apres_signature_rejete():
    signature = _signer(PAYLOAD)
    with pytest.raises(InvalidWebhookSignature):
        verify_webhook_signature(b'{"event_type": "refund_succeeded"}', signature)


def test_autre_cle_rejetee():
    with pytest.raises(InvalidWebhookSignature):
        verify_webhook_signature(PAYLOAD, _signer(PAYLOAD, "y" * 40))


def test_sha256_rejete():
    """L'ancien format (HMAC-SHA256) n'est pas accepté."""
    sha256 = hmac.new(CLE_TEST.encode(), PAYLOAD, hashlib.sha256).hexdigest()
    with pytest.raises(InvalidWebhookSignature):
        verify_webhook_signature(PAYLOAD, sha256)


def test_entete_absent_rejete():
    with pytest.raises(InvalidWebhookSignature):
        verify_webhook_signature(PAYLOAD, "")


@pytest.mark.parametrize("cle", ["", "trop-courte"])
def test_cle_absente_ou_faible_tout_est_refuse(monkeypatch, cle):
    """Fail closed : sans clé solide, même une signature « correcte » est refusée."""
    monkeypatch.setattr(settings, "HYPERSWITCH_WEBHOOK_KEY", cle)
    with pytest.raises(InvalidWebhookSignature):
        verify_webhook_signature(PAYLOAD, _signer(PAYLOAD, cle))
