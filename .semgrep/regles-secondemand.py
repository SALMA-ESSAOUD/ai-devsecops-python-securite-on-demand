# Cas de test des règles Semgrep du projet : `semgrep --test .semgrep/`.
# « ruleid: X » = la ligne suivante DOIT déclencher la règle X ;
# « ok: X » = la ligne suivante ne doit PAS la déclencher.
# Ce fichier n'est jamais importé ni exécuté.
# ruff: noqa
# fmt: off

import hmac
import os

import jwt
import requests
from django.db.models.expressions import RawSQL
from django.shortcuts import get_object_or_404
from django.utils.safestring import SafeString, mark_safe
from django.views.decorators.csrf import csrf_exempt
from rest_framework.decorators import permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated

from apps.common.permissions import EstClient
from apps.missions.models import Commande


class VuePubliqueNonRevue:
    # ruleid: secondemand-allowany-hors-liste
    permission_classes = [AllowAny]


class VueTypee:
    # ruleid: secondemand-allowany-hors-liste
    permission_classes: list = [IsAuthenticated, AllowAny]


class VueProtegee:
    # ok: secondemand-allowany-hors-liste
    permission_classes = [IsAuthenticated, EstClient]


# ruleid: secondemand-allowany-hors-liste
@permission_classes([AllowAny])
def vue_fonction(request):
    return None


def lire_commande(request, pk):
    # ruleid: secondemand-commande-sans-proprietaire
    commande = Commande.objects.get(pk=pk)
    # ruleid: secondemand-commande-sans-proprietaire
    autres = Commande.objects.filter(etat="payee")
    # ruleid: secondemand-commande-sans-proprietaire
    objet = get_object_or_404(Commande, pk=pk)
    # ok: secondemand-commande-sans-proprietaire
    sienne = Commande.objects.du_client(request.user).get(pk=pk)
    # ok: secondemand-commande-sans-proprietaire
    nouvelle = Commande.objects.creer(client=request.user, offre=None)
    return commande, autres, objet, sienne, nouvelle


def creer_paiement(request):
    # ruleid: secondemand-montant-depuis-requete
    montant = request.data["montant_centimes"]
    # ruleid: secondemand-montant-depuis-requete
    prix = request.data.get("prix")
    # ruleid: secondemand-montant-depuis-requete
    total = request.query_params.get("total", 0)
    # ok: secondemand-montant-depuis-requete
    offre = request.data.get("offre")
    return montant, prix, total, offre


def requetes_sql(cursor, nom, Offre):
    # ruleid: secondemand-sql-brut
    cursor.execute(f"SELECT * FROM offre WHERE slug = '{nom}'")
    # ruleid: secondemand-sql-brut
    cursor.execute("SELECT * FROM offre WHERE slug = '%s'" % nom)
    # ruleid: secondemand-sql-brut
    cursor.execute("SELECT * FROM offre WHERE slug = '" + nom + "'")
    # ruleid: secondemand-sql-brut
    Offre.objects.raw("SELECT * FROM catalogue_offre")
    # ruleid: secondemand-sql-brut
    Offre.objects.annotate(x=RawSQL("SELECT 1", []))
    # ok: secondemand-sql-brut
    cursor.execute("SELECT * FROM offre WHERE slug = %s", [nom])


def rendu(texte):
    # ruleid: secondemand-mark-safe
    html = mark_safe(texte)
    # ruleid: secondemand-mark-safe
    autre = SafeString(texte)
    return html, autre


# ruleid: secondemand-csrf-exempt-hors-webhook
@csrf_exempt
def vue_sans_csrf(request):
    return None


def decoder(jeton, cle):
    # ruleid: secondemand-jwt-sans-verification
    a = jwt.decode(jeton, cle, algorithms=["HS256"], options={"verify_signature": False})
    # ruleid: secondemand-jwt-sans-verification
    b = jwt.decode(jeton, cle, algorithms=["HS256"], options={"verify_exp": False})
    # ok: secondemand-jwt-sans-verification
    c = jwt.decode(jeton, cle, algorithms=["HS256"])
    return a, b, c


def verifier(signature_recue, attendue, jeton_hash):
    # ruleid: secondemand-comparaison-secret
    if signature_recue == attendue:
        return True
    # ruleid: secondemand-comparaison-secret
    if jeton_hash != attendue:
        return False
    # ok: secondemand-comparaison-secret
    if signature_recue is None or signature_recue == "":
        return False
    # ok: secondemand-comparaison-secret
    return hmac.compare_digest(signature_recue, attendue)


def appels_http(url):
    # ruleid: secondemand-http-sans-timeout
    a = requests.get(url)
    # ruleid: secondemand-http-sans-timeout
    b = requests.post(url, json={}, timeout=5, verify=False)
    # ok: secondemand-http-sans-timeout
    c = requests.get(url, timeout=5)
    return a, b, c


# ruleid: secondemand-config-prod-dangereuse
DEBUG = True
# ruleid: secondemand-config-prod-dangereuse
ALLOWED_HOSTS = ["localhost", "*"]
# ok: secondemand-config-prod-dangereuse
CSRF_COOKIE_SECURE = True


def telecharger(request, base):
    # ruleid: secondemand-chemin-depuis-requete
    f = open(request.data["chemin"], "rb")
    # ruleid: secondemand-chemin-depuis-requete
    p = os.path.join(base, request.query_params["nom"])
    # ok: secondemand-chemin-depuis-requete
    g = open(os.path.join(base, "fixe.pdf"), "rb")
    return f, p, g
