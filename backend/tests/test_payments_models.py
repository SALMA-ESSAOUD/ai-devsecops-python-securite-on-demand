"""Tests de l'anti-rejeu des webhooks (ProcessedPaymentEvent, record_payment_event)."""
import uuid

import pytest

from apps.payments.models import ProcessedPaymentEvent, record_payment_event

pytestmark = pytest.mark.django_db


def test_record_payment_event_premier_enregistrement():
    result = record_payment_event("evt_001", "payment_processing")
    assert result is True
    assert ProcessedPaymentEvent.objects.filter(event_id="evt_001").exists()


def test_record_payment_event_doublon_retourne_false():
    assert record_payment_event("evt_002", "payment_processing") is True
    assert record_payment_event("evt_002", "payment_processing") is False
    assert ProcessedPaymentEvent.objects.filter(event_id="evt_002").count() == 1


def test_record_payment_event_event_ids_differents():
    assert record_payment_event("evt_003", "payment_processing") is True
    assert record_payment_event("evt_004", "payment_succeeded") is True
    assert ProcessedPaymentEvent.objects.filter(
        event_id__in=["evt_003", "evt_004"]
    ).count() == 2


def test_processed_payment_event_champs():
    record_payment_event("evt_005", "refund_succeeded")
    obj = ProcessedPaymentEvent.objects.get(event_id="evt_005")
    assert isinstance(obj.id, uuid.UUID)
    assert obj.event_id == "evt_005"
    assert obj.event_type == "refund_succeeded"
    assert obj.received_at is not None
