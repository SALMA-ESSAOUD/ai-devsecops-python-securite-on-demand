"""Tests pour le modèle Recu et les endpoints API associés (tâche 3.3)."""
import uuid

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.missions.models import Commande, EtatCommande
from apps.payments.models import Recu
from apps.payments.services import mark_commande_paid

User = get_user_model()


# ── Helpers ──────────────────────────────────────────────────────────────────

def make_user(username):
    return User.objects.create_user(email=f"{username}@test.local", password="pw")


def _make_offre(prefix="test"):
    from apps.catalogue.models import Offre

    return Offre.objects.create(
        intitule="Test",
        slug=f"{prefix}-{uuid.uuid4().hex[:8]}",
        description="desc",
        prix_centimes=1000,
        devise="eur",
        duree_jours=7,
        active=True,
    )


def make_commande(client):
    commande = Commande.objects.creer(
        client=client,
        offre=_make_offre(),
        perimetre_type="domaine",
        perimetre_valeur="exemple-fictif.com",
    )
    Commande.objects.filter(pk=commande.pk).update(etat=EtatCommande.PAYEE)
    commande.refresh_from_db()
    return commande


# ── Tests de création du reçu ─────────────────────────────────────────────────

class RecuCreationTest(TestCase):
    def test_recu_cree_apres_paiement(self):
        user = make_user("alice")
        commande = Commande.objects.creer(
            client=user,
            offre=_make_offre("alice"),
            perimetre_type="domaine",
            perimetre_valeur="exemple-fictif.com",
        )
        mark_commande_paid(commande, "pay_alice")
        self.assertEqual(Recu.objects.filter(commande=commande).count(), 1)

    def test_recu_idempotent(self):
        user = make_user("bob")
        commande = Commande.objects.creer(
            client=user,
            offre=_make_offre("bob"),
            perimetre_type="domaine",
            perimetre_valeur="exemple-fictif.com",
        )
        mark_commande_paid(commande, "pay_bob")
        commande.refresh_from_db()
        mark_commande_paid(commande, "pay_bob")  # second appel idempotent
        self.assertEqual(Recu.objects.filter(commande=commande).count(), 1)


# ── Tests API ─────────────────────────────────────────────────────────────────

class RecuAPITest(TestCase):
    def setUp(self):
        self.client_a = make_user("client_a")
        self.client_b = make_user("client_b")
        self.api = APIClient()

    def _make_recu(self, user):
        commande = Commande.objects.creer(
            client=user,
            offre=_make_offre("api"),
            perimetre_type="domaine",
            perimetre_valeur="exemple-fictif.com",
        )
        return Recu.objects.create(
            commande=commande,
            user=user,
            montant_centimes=5000,
            devise="eur",
            reference_paiement="pay_test_123",
        )

    def test_liste_recus_authentifie(self):
        self._make_recu(self.client_a)
        self.api.force_authenticate(user=self.client_a)
        resp = self.api.get("/api/payments/recus/")
        self.assertEqual(resp.status_code, 200)
        self.assertGreaterEqual(len(resp.data["results"]), 1)

    def test_liste_recus_non_authentifie(self):
        resp = self.api.get("/api/payments/recus/")
        self.assertEqual(resp.status_code, 401)

    def test_detail_recu(self):
        recu = self._make_recu(self.client_a)
        self.api.force_authenticate(user=self.client_a)
        resp = self.api.get(f"/api/payments/recus/{recu.id}/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["numero"], recu.numero)

    def test_recu_isolation(self):
        recu = self._make_recu(self.client_a)
        self.api.force_authenticate(user=self.client_b)
        resp = self.api.get(f"/api/payments/recus/{recu.id}/")
        self.assertEqual(resp.status_code, 404)
