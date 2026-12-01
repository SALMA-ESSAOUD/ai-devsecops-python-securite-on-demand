"""Tests du modèle ProcessedStripeEvent et de record_stripe_event (tâche 1.4)."""
import uuid

import pytest

from apps.payments.models import ProcessedStripeEvent, record_stripe_event

pytestmark = pytest.mark.django_db


def test_record_stripe_event_premier_enregistrement():
    result = record_stripe_event("evt_001", "payment_intent.created")
    assert result is True
    assert ProcessedStripeEvent.objects.filter(event_id="evt_001").exists()


def test_record_stripe_event_doublon_retourne_false():
    assert record_stripe_event("evt_002", "payment_intent.created") is True
    assert record_stripe_event("evt_002", "payment_intent.created") is False
    assert ProcessedStripeEvent.objects.filter(event_id="evt_002").count() == 1


def test_record_stripe_event_event_ids_differents():
    assert record_stripe_event("evt_003", "payment_intent.created") is True
    assert record_stripe_event("evt_004", "payment_intent.succeeded") is True
    assert ProcessedStripeEvent.objects.filter(
        event_id__in=["evt_003", "evt_004"]
    ).count() == 2


def test_processed_stripe_event_champs():
    record_stripe_event("evt_005", "charge.succeeded")
    obj = ProcessedStripeEvent.objects.get(event_id="evt_005")
    assert isinstance(obj.id, uuid.UUID)
    assert obj.event_id == "evt_005"
    assert obj.event_type == "charge.succeeded"
    assert obj.received_at is not None
