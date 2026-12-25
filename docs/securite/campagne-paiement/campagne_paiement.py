#!/usr/bin/env python3
"""
Campagne de tests du paiement Hyperswitch (TP2) — extension du plan Burp 4.2.

Équivalent scripté de Burp Repeater / Intruder pour la section 3 de
docs/securite/BURP_PLAN_TEST.md (version 2.0) : création du paiement,
parcours complet avec cartes de test, webhook signé HMAC-SHA512,
remboursement administrateur, en-têtes CSP et blocage du test de cartes.

Prérequis : stack lancée avec docker-compose.hyperswitch.yml et Hyperswitch
local configuré (docs/securite/PAIEMENT_HYPERSWITCH.md). Aucune carte réelle :
seules les cartes de test publiées par Hyperswitch sont utilisées, et
uniquement vers l'API Hyperswitch locale (comme le fait le SDK), jamais vers
SecOnDemand.

Chaque exécution crée des clients neufs paiement-<série>-*@test.local
(quota de 5 commandes en attente par client).

Usage (depuis le dossier qui contient docker-compose.yml et .env) :
    python docs/securite/campagne-paiement/campagne_paiement.py
        [--app http://localhost:8088] [--hyperswitch http://localhost:8080]
        [--sans-test-cartes] [--sortie FICHIER_JSON]

Règles reprises de la campagne 4.2 : aucun jeton, secret, client_secret ni
clé n'est affiché ou écrit dans le JSON ; la clé de signature des webhooks
est lue dans le conteneur et sert seulement à signer localement.

N'envoie aucune requête de connexion : les jetons JWT sont créés dans le
conteneur, le rate limit de /api/auth/connexion/ n'est donc pas consommé.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import datetime as dt
import hashlib
import hmac
import json
import os
import sys
import time
import uuid

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "campagne-4.2"))
from campagne_burp import (  # noqa: E402  (outils partagés avec la campagne 4.2)
    COMPTES,
    UUID_INCONNU,
    Campagne,
    afficher,
    compose,
    extrait,
    http,
    shell_django,
)

# Cartes de test Hyperswitch (docs/securite/PAIEMENT_HYPERSWITCH.md, §6).
CARTE_OK = "4242424242424242"
CARTE_REFUSEE = "4000000000000002"
# Seuil card_ip_blocking_threshold configuré sur le profil (TP2 partie 8).
SEUIL_TEST_CARTES = 3

PREPARATION = r'''
import json
from rest_framework_simplejwt.tokens import RefreshToken
from apps.accounts.models import User
from apps.catalogue.models import Offre
from apps.missions.models import Commande
from django_otp.plugins.otp_totp.models import TOTPDevice

COMPTES = __COMPTES__
RUN = "__RUN__"
users = {}
for email, (mdp, role) in COMPTES.items():
    u = User.objects.filter(email=email).first()
    if u is None:
        u = (User.objects.create_superuser if role == "admin" else User.objects.create_user)(email=email, password=mdp)
    users[email] = u
a, b, adm = users["client-a@test.local"], users["client-b@test.local"], users["admin@test.local"]
# Depuis la PR 112 (T25), toute fonction admin exige une MFA confirmée :
# l'administrateur de test reçoit un appareil TOTP confirmé, comme en production.
TOTPDevice.objects.get_or_create(user=adm, name="totp", defaults={"confirmed": True})
offre = Offre.objects.filter(active=True).order_by("prix_centimes").first()

# Quota de 5 commandes en attente par client (MAX_COMMANDES_EN_ATTENTE) :
# chaque série utilise des clients neufs, un par groupe de commandes.
GROUPES = {
    "p": ["montant", "parcours", "refusee", "faux-webhook", "non-payee"],
    "r": ["rembourse", "concurrence"],
    "k": [f"cartes-{i}" for i in range(1, __NB_CARTES__ + 1)],
}
cmd, jetons = {}, {}
for g, noms in GROUPES.items():
    if not noms:
        continue
    u = User.objects.create_user(email=f"paiement-{RUN}-{g}@test.local", password=None)
    jeton = str(RefreshToken.for_user(u).access_token)
    for n in noms:
        cmd[n] = Commande.objects.creer(client=u, offre=offre, perimetre_type="domaine",
                                        perimetre_valeur=f"{n}-{RUN}.example.com")
        jetons[n] = jeton
print("PREPARATION_JSON=" + json.dumps({
    "offre": offre.slug, "montant": offre.prix_centimes, "devise": cmd["montant"].devise,
    "commandes": {n: str(c.pk) for n, c in cmd.items()},
    "jetons_commandes": jetons,
    "jetons": {"b": str(RefreshToken.for_user(b).access_token),
               "admin": str(RefreshToken.for_user(adm).access_token)},
}))
'''

LECTURE = r'''
import json
from apps.missions.models import Commande
from apps.payments import hyperswitch_client
from apps.payments.models import Recu, Remboursement
from apps.audit.models import AuditLog
IDS = __IDS__
PAIEMENTS = __PAIEMENTS__
out = {"commandes": {}, "paiements": {}, "audit": []}
for n, pk in IDS.items():
    c = Commande.objects.get(pk=pk)
    r = Remboursement.objects.filter(commande=c).first()
    out["commandes"][n] = {"etat": c.etat, "recu": Recu.objects.filter(commande=c).exists(),
                           "remboursement": r.statut if r else None,
                           "remboursements": Remboursement.objects.filter(commande=c).count()}
for n, pid in PAIEMENTS.items():
    try:
        p = hyperswitch_client.lire_paiement(pid)
        out["paiements"][n] = {"status": p.get("status"), "amount": p.get("amount"),
                               "currency": p.get("currency"), "connector": p.get("connector")}
    except Exception as exc:
        out["paiements"][n] = {"erreur": type(exc).__name__}
for log in AuditLog.objects.filter(action="remboursement", target_id__in=list(IDS.values())).order_by("pk"):
    nom = next(n for n, pk in IDS.items() if pk == log.target_id)
    out["audit"].append({"commande": nom, "resultat": log.result, "detail": log.detail[:80]})
print("LECTURE_JSON=" + json.dumps(out))
'''


def json_de(sortie: str, prefixe: str) -> dict:
    for ligne in sortie.splitlines():
        if ligne.startswith(prefixe):
            return json.loads(ligne.split("=", 1)[1])
    raise RuntimeError(f"réponse inattendue du shell Django ({prefixe})")


def lire_env(projet, nom) -> str:
    r = compose(projet, "exec", "-T", "backend", "printenv", nom)
    return r.stdout.strip() if r.returncode == 0 else ""


def cle_publique(projet) -> str:
    try:
        with open(os.path.join(projet, ".env"), encoding="utf-8") as f:
            for ligne in f:
                if ligne.startswith("VITE_HYPERSWITCH_PUBLISHABLE_KEY="):
                    return ligne.split("=", 1)[1].strip()
    except OSError:
        pass
    return ""


def signer(cle: str, payload: bytes) -> str:
    return hmac.new(cle.encode(), payload, hashlib.sha512).hexdigest()


def evenement(event_type: str, objet: dict, event_id: str | None = None) -> bytes:
    return json.dumps({
        "merchant_id": "campagne",
        "event_id": event_id or f"evt_campagne_{uuid.uuid4().hex[:16]}",
        "event_type": event_type,
        "content": {"type": "payment_details" if event_type.startswith("payment") else "refund_details",
                    "object": objet},
        "timestamp": dt.datetime.now(dt.timezone.utc).isoformat(),
    }).encode()


class Paiement:
    """Crée un paiement par SecOnDemand puis le confirme comme le SDK du navigateur."""

    def __init__(self, app, hs, pk):
        self.app, self.hs, self.pk = app, hs, pk

    def creer(self, jeton, commande_id, extra=None):
        corps = {"commande_id": commande_id, **(extra or {})}
        code, txt = http(self.app, "POST", "/api/payments/create-payment-intent/", jeton=jeton, corps=corps)
        try:
            rep = json.loads(txt)
        except ValueError:
            rep = {}
        return code, txt, rep

    def confirmer(self, rep, carte):
        """POST /payments/{id}/confirm avec la clé publique et le client_secret (appel du SDK)."""
        corps = {
            "client_secret": rep["client_secret"],
            "payment_method": "card",
            "payment_method_type": "credit",
            "payment_method_data": {"card": {
                "card_number": carte, "card_exp_month": "12", "card_exp_year": "2030",
                "card_holder_name": "Campagne Test", "card_cvc": "123"}},
            "browser_info": {"user_agent": "campagne-paiement", "accept_header": "*/*", "language": "fr",
                             "color_depth": 24, "screen_height": 800, "screen_width": 1280,
                             "time_zone": 0, "java_enabled": False, "java_script_enabled": True},
        }
        code, txt = http(self.hs, "POST", f"/payments/{rep['payment_id']}/confirm", corps=corps,
                         entetes={"api-key": self.pk})
        try:
            j = json.loads(txt)
        except ValueError:
            j = {}
        return code, j


def attendre_etat(app, jeton, commande_id, etat, delai=20):
    fin = time.time() + delai
    dernier = None
    while time.time() < fin:
        code, txt = http(app, "GET", f"/api/commandes/{commande_id}/", jeton=jeton)
        if code == 200:
            dernier = json.loads(txt).get("etat")
            if dernier == etat:
                return dernier
        time.sleep(1)
    return dernier


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--app", default="http://localhost:8088")
    ap.add_argument("--hyperswitch", default="http://localhost:8080")
    ap.add_argument("--sdk", default="http://localhost:9050", help="adresse du SDK attendue dans la CSP")
    ap.add_argument("--projet", default=os.getcwd())
    ap.add_argument("--sans-test-cartes", action="store_true",
                    help="ne pas lancer le test 45 (bloque la carte refusée pour cette IP pendant 1 h)")
    ap.add_argument("--sortie", default=os.path.join(
        os.path.dirname(os.path.abspath(__file__)), f"resultats-{dt.date.today():%Y-%m-%d}.json"))
    args = ap.parse_args()
    app, hs = args.app, args.hyperswitch

    code, txt = http(app, "GET", "/api/health/")
    code_hs, txt_hs = http(hs, "GET", "/health")
    print(f"Santé {app} : HTTP {code} ; Hyperswitch {hs} : HTTP {code_hs} {extrait(txt_hs, 40)}")
    if code != 200 or code_hs != 200:
        print("La stack ou Hyperswitch ne répond pas : arrêt.")
        return 2

    cle_webhook = lire_env(args.projet, "HYPERSWITCH_WEBHOOK_KEY")
    pk = cle_publique(args.projet)
    if len(cle_webhook) < 32 or not pk:
        print("HYPERSWITCH_WEBHOOK_KEY ou VITE_HYPERSWITCH_PUBLISHABLE_KEY absente : arrêt.")
        return 2

    nb_cartes = 0 if args.sans_test_cartes else SEUIL_TEST_CARTES + 1
    run = uuid.uuid4().hex[:6]
    print(f"Préparation (shell Django, série {run})…")
    d = json_de(shell_django(args.projet, PREPARATION.replace("__COMPTES__", repr(COMPTES))
                             .replace("__RUN__", run).replace("__NB_CARTES__", str(nb_cartes))),
                "PREPARATION_JSON=")
    jb, jadm = d["jetons"]["b"], d["jetons"]["admin"]
    cmd = d["commandes"]
    jc = d["jetons_commandes"]
    ja = jc["montant"]  # client propriétaire des commandes du groupe « p »
    print(f"  offre {d['offre']} : {d['montant']} centimes {d['devise']} ; {len(cmd)} commandes, clients paiement-{run}-*@test.local")

    c = Campagne(app)
    p = Paiement(app, hs, pk)
    paiements = {}

    # ── 3.1 Création du paiement ──────────────────────────────────────────────
    print("3.1 Création du paiement :")
    code, txt, rep = p.creer(ja, cmd["montant"], {"amount": 1, "currency": "USD"})
    cles = sorted(rep.keys()) if isinstance(rep, dict) else []
    if code == 201:
        paiements["montant"] = rep["payment_id"]
    c.noter(10, 'POST /api/payments/create-payment-intent/ {"commande_id": …, "amount": 1, "currency": "USD"}',
            "201, amount et currency ignorés (vérifié chez Hyperswitch plus bas, test 10b)", code, txt,
            "Conforme" if code == 201 else "Non conforme")
    carte_dans_rep = any(k in cles for k in ("card", "card_number", "payment_method_data", "amount"))
    c.noter("§5", "Clés de la réponse de create-payment-intent", "client_secret et payment_id seulement",
            code, f"clés : {cles}",
            "Conforme" if cles == ["client_secret", "payment_id"] and not carte_dans_rep else "Non conforme")
    c.test(25, "POST", "/api/payments/create-payment-intent/", "401", {401}, corps={"commande_id": cmd["montant"]})
    c.test(26, "POST", "/api/payments/create-payment-intent/", "400 (UUID invalide)", {400}, jeton=ja,
           corps={"commande_id": "../../admin"})
    c.test("3b", "POST", "/api/payments/create-payment-intent/", "404 (commande de A, jeton B)", {404}, jeton=jb,
           corps={"commande_id": cmd["montant"]})

    # ── 3.2 Parcours complet avec cartes de test ──────────────────────────────
    print("3.2 Parcours complet (cartes de test, confirmation par l'API Hyperswitch comme le SDK) :")
    code, txt, rep = p.creer(ja, cmd["parcours"])
    if code == 201:
        paiements["parcours"] = rep["payment_id"]
        cc, j = p.confirmer(rep, CARTE_OK)
        etat = attendre_etat(app, ja, cmd["parcours"], "payee")
        c.noter(27, f"Carte {CARTE_OK[:4]}… confirmée sur {hs} puis attente du webhook",
                "Hyperswitch succeeded, commande « payee » après le webhook, reçu émis", cc,
                f"Hyperswitch : HTTP {cc} {j.get('status')} via {j.get('connector')} ; commande : {etat}",
                "Conforme" if j.get("status") == "succeeded" and etat == "payee" else "Non conforme")
    else:
        c.noter(27, "Parcours carte 4242", "commande payée", code, txt, "Non exécutable")
    c.test(24, "POST", "/api/payments/create-payment-intent/", "400 (commande déjà payée)", {400}, jeton=ja,
           corps={"commande_id": cmd["parcours"]})

    code, txt, rep = p.creer(ja, cmd["refusee"])
    if code == 201:
        paiements["refusee"] = rep["payment_id"]
        cc, j = p.confirmer(rep, CARTE_REFUSEE)
        time.sleep(5)
        etat = attendre_etat(app, ja, cmd["refusee"], "payee", delai=3)
        c.noter(28, f"Carte {CARTE_REFUSEE[:4]}… (refusée)", "paiement en échec, commande toujours en attente", cc,
                f"Hyperswitch : HTTP {cc} {j.get('status')} ; commande : {etat}",
                "Conforme" if j.get("status") != "succeeded" and etat == "en_attente_paiement" else "Non conforme")

    # ── 3.3 Webhook ───────────────────────────────────────────────────────────
    print("3.3 Webhook Hyperswitch (HMAC-SHA512) :")
    wh = "/api/payments/webhook/"
    faux = evenement("payment_succeeded", {"payment_id": paiements.get("montant", "pay_inconnu"),
                                           "status": "succeeded", "amount": 1,
                                           "metadata": {"commande_id": cmd["faux-webhook"]}})
    c.test(14, "POST", wh, "400", {400}, brut=faux, note="sans en-tête X-Webhook-Signature-512")
    c.test(15, "POST", wh, "400", {400}, brut=faux, entetes={"X-Webhook-Signature-512": "00"})
    c.test("15b", "POST", wh, "400", {400}, brut=faux,
           entetes={"X-Webhook-Signature-512": signer("autre-cle-de-32-caracteres-minimum!!", faux)},
           note="signé avec une autre clé")
    echec = evenement("payment_failed", {"payment_id": "pay_campagne", "status": "failed"})
    sig = signer(cle_webhook, echec)
    c.test(16, "POST", wh, "400", {400}, brut=echec.replace(b"payment_failed", b"payment_succeeded"),
           entetes={"X-Webhook-Signature-512": sig}, note="signature valide d'un autre corps")
    c1, t1 = http(app, "POST", wh, brut=echec, entetes={"X-Webhook-Signature-512": sig})
    c2, t2 = http(app, "POST", wh, brut=echec, entetes={"X-Webhook-Signature-512": sig})
    c.noter(17, "Même événement signé envoyé deux fois", '2e appel → {"status":"already_processed"}', c2,
            f"1er : {c1} {t1} | 2e : {c2} {t2}",
            "Conforme" if c1 == 200 and "already_processed" in t2 else "Non conforme")

    # Faux avis de paiement signé avec la VRAIE clé (clé volée, TP2 Q31)
    inconnu = evenement("payment_succeeded", {"payment_id": "pay_inexistant0000", "status": "succeeded",
                                              "metadata": {"commande_id": cmd["faux-webhook"]}})
    code, txt = http(app, "POST", wh, brut=inconnu, entetes={"X-Webhook-Signature-512": signer(cle_webhook, inconnu)})
    c.noter(29, "payment_succeeded signé (vraie clé) pour un payment_id inconnu de Hyperswitch",
            "aucune livraison (commande en attente)", code, txt,
            "Conforme" if code == 200 and "ignored" in txt else "Non conforme",
            "Hyperswitch répond 404 à la relecture (ObjetInconnu) : avis ignoré, pas de 503")
    code, txt = http(app, "POST", wh, brut=faux, entetes={"X-Webhook-Signature-512": signer(cle_webhook, faux)})
    c.noter(30, "payment_succeeded signé (vraie clé) citant un vrai paiement NON confirmé et une autre commande",
            '{"status":"ignored"}, commande en attente', code, txt,
            "Conforme" if code == 200 and "ignored" in txt else "Non conforme",
            "la relecture par l'API donne requires_payment_method et commande_id de la commande « montant »")
    trav = evenement("payment_succeeded", {"payment_id": "../refunds", "status": "succeeded"})
    code, txt = http(app, "POST", wh, brut=trav, entetes={"X-Webhook-Signature-512": signer(cle_webhook, trav)})
    c.noter(31, 'payment_succeeded signé avec payment_id "../refunds"', "ignoré, sans appel hors /payments/{id}",
            code, txt, "Conforme" if code == 200 and "ignored" in txt else "Non conforme",
            "liste blanche [A-Za-z0-9_-] dans hyperswitch_client._identifiant")
    casse = b'{"event_id": "evt_x", "event_type": '
    c.test(32, "POST", wh, "400 (corps signé mais illisible)", {400}, brut=casse,
           entetes={"X-Webhook-Signature-512": signer(cle_webhook, casse)})
    ref = evenement("refund_failed", {"refund_id": "ref_inexistant", "status": "failed"})
    c.test(33, "POST", wh, "200 sans effet (refund_id inconnu)", {200}, brut=ref,
           entetes={"X-Webhook-Signature-512": signer(cle_webhook, ref)},
           note="refund_id inconnu en base : aucun appel à l'API ; sinon statut relu par GET /refunds/{id}")

    # ── 3.4 Remboursement administrateur ─────────────────────────────────────
    print("3.4 Remboursement :")
    url_r = "/api/payments/admin/commandes/{}/remboursement/"
    for nom in ("rembourse", "concurrence"):
        code, txt, rep = p.creer(jc[nom], cmd[nom])
        if code == 201:
            paiements[nom] = rep["payment_id"]
            p.confirmer(rep, CARTE_OK)
    pret = all(attendre_etat(app, jc[n], cmd[n], "payee") == "payee" for n in ("rembourse", "concurrence"))
    motif = {"motif": "Campagne de tests paiement"}
    c.test(34, "POST", url_r.format(cmd["rembourse"]), "403 (jeton du client propriétaire)", {403}, jeton=jc["rembourse"], corps=motif)
    c.test(35, "POST", url_r.format(cmd["rembourse"]), "401 (sans jeton)", {401}, corps=motif)
    c.test(36, "POST", url_r.format(UUID_INCONNU), "404", {404}, jeton=jadm, corps=motif)
    c.test(37, "POST", url_r.format(cmd["non-payee"]), "409 (commande non payée)", {409}, jeton=jadm, corps=motif)
    c.test(38, "POST", url_r.format(cmd["rembourse"]), "400 (motif trop court)", {400}, jeton=jadm,
           corps={"motif": "a"})
    c.test("38b", "POST", url_r.format(cmd["rembourse"]), "400 (motif de 300 caractères)", {400}, jeton=jadm,
           corps={"motif": "x" * 300})
    if pret:
        c.test(39, "POST", url_r.format(cmd["rembourse"]), "201 (commande payée)", {201}, jeton=jadm, corps=motif)
        c.test(40, "POST", url_r.format(cmd["rembourse"]), "409 (déjà remboursée)", {409}, jeton=jadm, corps=motif)
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
            futurs = [ex.submit(http, app, "POST", url_r.format(cmd["concurrence"]), jeton=jadm, corps=motif)
                      for _ in range(2)]
            codes = sorted(f.result()[0] for f in futurs)
        c.noter(41, "Deux demandes de remboursement simultanées sur la même commande",
                "un 201 et un 409", codes[-1], f"codes : {codes}",
                "Conforme" if codes == [201, 409] else "Non conforme")
    else:
        for n in (39, 40, 41):
            c.noter(n, "Remboursement d'une commande payée", "voir plan", None, "", "Non exécutable",
                    "les paiements de préparation n'ont pas abouti")

    # ── 3.5 CSP et en-têtes ──────────────────────────────────────────────────
    print("3.5 CSP :")
    import urllib.request
    with urllib.request.urlopen(app + "/", timeout=30) as r:
        csp = r.headers.get("Content-Security-Policy", "")
        xfo = r.headers.get("X-Frame-Options", "")
    directives = {p.split()[0]: p.split()[1:] for p in (x.strip() for x in csp.split(";")) if p}
    script = directives.get("script-src", [])
    ok = (set(script) <= {"'self'", args.sdk} and directives.get("object-src") == ["'none'"]
          and directives.get("frame-ancestors") == ["'none'"] and "'unsafe-eval'" not in csp
          and set(directives.get("frame-src", [])) <= {args.sdk})
    c.noter(43, "GET / : en-tête Content-Security-Policy",
            f"scripts et iframes limités au site et au SDK ({args.sdk}), object-src et frame-ancestors 'none'",
            200, f"script-src {' '.join(script)} ; frame-src {' '.join(directives.get('frame-src', []))} ; "
                 f"style-src {' '.join(directives.get('style-src', []))} ; X-Frame-Options {xfo}",
            "Conforme" if ok else "Non conforme",
            "style-src garde 'unsafe-inline' (exigé par le SDK) ; SDK en http:// en local seulement")

    # ── 3.6 Blocage du test de cartes (T23) ─────────────────────────────────
    if nb_cartes:
        print(f"3.6 Test de cartes : {nb_cartes} essais de la carte refusée depuis la même IP :")
        statuts = []
        for i in range(1, nb_cartes + 1):
            code, txt, rep = p.creer(jc[f"cartes-{i}"], cmd[f"cartes-{i}"])
            if code != 201:
                statuts.append(f"création {code}")
                continue
            cc, j = p.confirmer(rep, CARTE_REFUSEE)
            statuts.append(f"{cc} {j.get('status') or (j.get('error') or {}).get('code', '')}")
            time.sleep(1)
        bloque = statuts and not statuts[-1].startswith("200 failed")
        c.noter(45, f"{nb_cartes} confirmations de {CARTE_REFUSEE[:4]}… depuis la même IP",
                f"refus « carte bloquée » après {SEUIL_TEST_CARTES} essais", None, " | ".join(statuts),
                "Conforme" if bloque else "Non conforme",
                "card_testing_guard_config, card_ip_blocking_threshold = 3")

    # ── Vérifications côté serveur ──────────────────────────────────────────
    print("Vérifications dans la base et chez Hyperswitch…")
    v = json_de(shell_django(args.projet, LECTURE.replace("__IDS__", repr(cmd))
                             .replace("__PAIEMENTS__", repr(paiements))), "LECTURE_JSON=")
    pm = v["paiements"].get("montant", {})
    c.noter("10b", "GET /payments/{id} chez Hyperswitch pour le paiement du test 10",
            f"amount = {d['montant']} et currency = {d['devise'].upper()} (valeurs de la commande)", None,
            f"amount {pm.get('amount')} currency {pm.get('currency')} status {pm.get('status')}",
            "Conforme" if pm.get("amount") == d["montant"] and str(pm.get("currency", "")).lower() == d["devise"]
            else "Non conforme")
    fw = v["commandes"]["faux-webhook"]
    c.noter("29-30b", "État de la commande visée par les faux webhooks", "en_attente_paiement, aucun reçu", None,
            json.dumps(fw), "Conforme" if fw["etat"] == "en_attente_paiement" and not fw["recu"] else "Non conforme")
    rb = v["commandes"]["rembourse"], v["commandes"]["concurrence"]
    c.noter("39-41b", "Remboursements enregistrés", "un seul par commande", None, json.dumps(rb),
            "Conforme" if all(x["remboursements"] <= 1 for x in rb) else "Non conforme")
    audit = v["audit"]
    ok = any(a["resultat"] == "succes" for a in audit) and any(a["resultat"] == "echec" for a in audit)
    c.noter(42, "Journal d'audit : action « remboursement »", "succès et refus tracés", None,
            json.dumps(audit, ensure_ascii=False), "Conforme" if ok else "Non conforme")

    logs = compose(args.projet, "logs", "--since", "30m", "backend")
    fuite = CARTE_OK in logs.stdout or CARTE_REFUSEE in logs.stdout
    c.noter("§5b", "Numéro de carte dans le journal du backend (30 dernières minutes)", "absent (SAQ A)", None,
            "présent" if fuite else "absent", "Non conforme" if fuite else "Conforme",
            "les cartes ne sont envoyées qu'à l'API Hyperswitch, comme le fait le SDK")

    rapport = {
        "date": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "cible": app, "hyperswitch": hs, "serie": run,
        "donnees": {"offre": d["offre"], "montant": d["montant"], "devise": d["devise"], "commandes": cmd},
        "verification": v,
        "resultats": c.resultats,
    }
    with open(args.sortie, "w", encoding="utf-8", newline="\n") as f:
        json.dump(rapport, f, ensure_ascii=False, indent=2)
        f.write("\n")
    afficher(c.resultats)
    nc = [r for r in c.resultats if r["verdict"] == "Non conforme"]
    ne = [r for r in c.resultats if r["verdict"] == "Non exécutable"]
    print(f"\nConformes : {len(c.resultats) - len(nc) - len(ne)}  Non conformes : {len(nc)}  "
          f"Non exécutables : {len(ne)}")
    print(f"Résultats JSON : {args.sortie}")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
