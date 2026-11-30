"""Tests de la vérification de signature webhook Stripe (tâche 1.4)."""
import hashlib
import hmac
import time

import pytest
from django.conf import settings

from apps.payments.signature import InvalidWebhookSignature, verify_webhook_signature

pytestmark = pytest.mark.django_db

SECRET_TEST = "whsec_test_secret"
PAYLOAD = b'{"type": "payment_intent.created"}'


def _build_header(payload: bytes, secret: str, timestamp: int) -> str:
    signed_payload = f"{timestamp}.{payload.decode()}"
    sig = hmac.new(
        secret.encode(),
        signed_payload.encode(),
        hashlib.sha256,
    ).hexdigest()
    return f"t={timestamp},v1={sig}"


@pytest.fixture(autouse=True)
def patch_webhook_secret(monkeypatch):
    monkeypatch.setattr(settings, "STRIPE_WEBHOOK_SECRET", SECRET_TEST)


def test_signature_valide_acceptee():
    timestamp = int(time.time())
    header = _build_header(PAYLOAD, SECRET_TEST, timestamp)
    event = verify_webhook_signature(PAYLOAD, header)
    assert event is not None


def test_signature_falsifiee_rejetee():
    timestamp = int(time.time())
    bad_sig = "a" * 64
    header = f"t={timestamp},v1={bad_sig}"
    with pytest.raises(InvalidWebhookSignature):
        verify_webhook_signature(PAYLOAD, header)


def test_corps_modifie_apres_signature_rejete():
    timestamp = int(time.time())
    header = _build_header(PAYLOAD, SECRET_TEST, timestamp)
    tampered = b'{"type": "charge.succeeded"}'
    with pytest.raises(InvalidWebhookSignature):
        verify_webhook_signature(tampered, header)


def test_horodatage_trop_ancien_rejete():
    timestamp = int(time.time()) - 400
    header = _build_header(PAYLOAD, SECRET_TEST, timestamp)
    with pytest.raises(InvalidWebhookSignature):
        verify_webhook_signature(PAYLOAD, header)


def test_entete_absent_rejete():
    with pytest.raises(InvalidWebhookSignature):
        verify_webhook_signature(PAYLOAD, "")


def test_entete_mal_forme_rejete():
    with pytest.raises(InvalidWebhookSignature):
        verify_webhook_signature(PAYLOAD, "INVALID")
