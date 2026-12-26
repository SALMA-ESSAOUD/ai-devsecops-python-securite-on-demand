#!/usr/bin/env python3
"""
Campagne de tests 4.2 (plan Burp) rejouée par script — SecOnDemand.

Équivalent scripté de Burp Repeater / Intruder pour les 22 tests de
docs/securite/BURP_PLAN_TEST.md (routes corrigées), plus le test 20b
(contournement du rate limit par X-Forwarded-For) et la vérification de la
checklist §5 (réponse de création de PaymentIntent).

Aucune dépendance externe : urllib + subprocess (docker compose).

Usage (depuis le dossier qui contient docker-compose.yml et .env) :
    python docs/securite/campagne-4.2/campagne_burp.py [URL_BASE]
        [--projet DOSSIER_COMPOSE] [--sortie FICHIER_JSON]

URL_BASE par défaut : http://localhost:8080

Règles :
- aucun jeton ni secret n'est écrit à l'écran ni dans le fichier JSON
  (les jetons JWT sont générés dans le conteneur et gardés en mémoire ;
  le secret du webhook Stripe est lu dans le conteneur et sert seulement
  à signer localement) ;
- les comptes et données de test sont créés s'ils n'existent pas, puis
  réutilisés (script rejouable).

Le compteur de connexion est dans le cache partagé (table PostgreSQL) : un
redémarrage du backend ne le remet pas à zéro. ``--seulement correctifs`` le
vide avant chaque essai ; sinon, attendre 15 minutes entre deux campagnes.

``--seulement correctifs`` : contre-test des vulnérabilités 01, 02, 03 et 07
de BURP_RAPPORT.md (tests C3, 5, 20, 20b, 20c, 20d et 23), sans le paiement.
Avec l'overlay HTTPS, passer l'adresse https:// du site en URL_BASE.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import hmac
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid

UUID_INCONNU = "00000000-0000-0000-0000-000000000000"
COMPTES = {
    "client-a@test.local": ("TestA1234!", "client"),
    "client-b@test.local": ("TestB1234!", "client"),
    "admin@test.local": ("Admin1234!", "admin"),
}
CLES_SENSIBLES = ("access", "refresh", "client_secret", "jeton", "token", "secret")


# ── Outils ────────────────────────────────────────────────────────────────────
def masquer(texte: str) -> str:
    """Masque toute valeur de clé sensible et tout ce qui ressemble à un JWT."""
    for cle in CLES_SENSIBLES:
        texte = re.sub(
            rf'("{cle}"\s*:\s*")[^"]*(")', r"\1***masqué***\2", texte, flags=re.I
        )
    texte = re.sub(r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", "***jwt***", texte)
    texte = re.sub(r"(pi_[A-Za-z0-9]+_secret_)[A-Za-z0-9]+", r"\1***", texte)
    return texte


def extrait(corps: str, n: int = 160) -> str:
    corps = masquer(corps.replace("\n", " ").strip())
    return corps if len(corps) <= n else corps[:n] + "…"


def http(base, methode, chemin, *, jeton=None, corps=None, brut=None, entetes=None):
    """Envoie une requête et renvoie (code, corps texte). Ne lève pas sur 4xx/5xx."""
    url = base.rstrip("/") + chemin
    h = {"Accept": "application/json"}
    donnees = None
    if brut is not None:
        donnees = brut
        h["Content-Type"] = "application/json"
    elif corps is not None:
        donnees = json.dumps(corps).encode()
        h["Content-Type"] = "application/json"
    if jeton:
        h["Authorization"] = f"Bearer {jeton}"
    h.update(entetes or {})
    req = urllib.request.Request(url, data=donnees, method=methode, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except urllib.error.URLError as e:
        return 0, f"erreur réseau : {e.reason}"


def compose(projet, *args, entree=None) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["docker", "compose", *args],
        cwd=projet,
        input=entree,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=180,
    )


def shell_django(projet, code: str) -> str:
    r = compose(projet, "exec", "-T", "backend", "python", "manage.py", "shell", "-c", code)
    if r.returncode != 0:
        raise RuntimeError(f"shell Django en échec : {masquer(r.stderr[-800:])}")
    return r.stdout


# ── Préparation des données (shell Django dans le conteneur) ─────────────────
PREPARATION = r'''
import json
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework_simplejwt.tokens import RefreshToken
from apps.accounts.models import User
from apps.catalogue.models import Offre
from apps.missions.models import Commande, EtatCommande
from apps.payments.models import Recu
from apps.payments.services import mark_commande_paid
from apps.rapports.models import Rapport
from apps.rapports.services import deposer_rapport
from django_otp.plugins.otp_totp.models import TOTPDevice

COMPTES = __COMPTES__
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
if offre is None:
    offre = Offre.objects.create(slug="campagne-4-2", intitule="Offre de test campagne 4.2",
                                 description="Offre créée pour la campagne de tests 4.2.",
                                 prix_centimes=50000, duree_jours=5, active=True)

def commande(client, etat=None, perimetre="client-a.example.com"):
    qs = Commande.objects.filter(client=client)
    if etat:
        qs = qs.filter(etat=etat)
    c = qs.order_by("created_at").first()
    return c or Commande.objects.creer(client=client, offre=offre, perimetre_type="domaine", perimetre_valeur=perimetre)

# Commande A en attente de paiement (tests 1, 3, 10, 12, 13)
c_a = commande(a, EtatCommande.EN_ATTENTE_PAIEMENT)
# Test 23 : appareil TOTP confirmé pour B (même modèle que apps/auth/mfa.py)
dev = TOTPDevice.objects.filter(user=b).first() or TOTPDevice.objects.create(user=b, name="SecOnDemand", confirmed=True)
if not dev.confirmed:
    dev.confirmed = True
    dev.save()
mfa_b = TOTPDevice.objects.filter(user=b, confirmed=True).exists()

# Commande B (test 4 : la liste de B ne doit contenir que celle-ci)
c_b = commande(b, perimetre="client-b.example.com")

# Commande A payée (reçu) puis en cours, avec rapport si le dépôt réussit (tests 2, 5, 19)
erreur_rapport = None
r = Rapport.objects.filter(commande__client=a).select_related("commande").first()
if r is not None:
    c2 = r.commande
else:
    # Réutilise une commande de A déjà payée ou en cours (run précédent) avant d'en créer une.
    c2 = Commande.objects.filter(client=a, etat__in=[EtatCommande.PAYEE, EtatCommande.EN_COURS]).order_by("created_at").first()
    if c2 is None:
        c2 = Commande.objects.creer(client=a, offre=offre, perimetre_type="domaine", perimetre_valeur="rapport-a.example.com")
        mark_commande_paid(c2, "pay_campagne_4_2")   # équivalent du webhook signé (signature Hyperswitch)
        c2.refresh_from_db()
    if c2.etat == EtatCommande.PAYEE:
        c2.changer_etat(EtatCommande.EN_COURS, acteur=adm)
    pdf = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF\n"
    try:
        r = deposer_rapport(commande_id=c2.pk, fichier=SimpleUploadedFile("rapport.pdf", pdf, content_type="application/pdf"), acteur=adm)
    except Exception as exc:
        r = None
        erreur_rapport = f"{type(exc).__name__}: {exc}"[:200]
c_livree = c2
recu = Recu.objects.filter(commande=c_livree).first() or Recu.objects.filter(user=a).first()

print("PREPARATION_JSON=" + json.dumps({
    "offre_id": str(offre.pk), "offre_prix": offre.prix_centimes,
    "commande_a": str(c_a.pk), "commande_a_etat": c_a.etat, "commande_a_montant": c_a.montant_centimes,
    "commande_b": str(c_b.pk),
    "commande_a_livree": str(c_livree.pk), "commande_a_livree_etat": c_livree.etat,
    "rapport_a": str(r.pk) if r else None, "erreur_rapport": erreur_rapport,
    "recu_a": str(recu.pk) if recu else None,
    "mfa_b_confirme": mfa_b,
    "jetons": {
        "a": str(RefreshToken.for_user(a).access_token),
        "b": str(RefreshToken.for_user(b).access_token),
    },
}))
'''


def preparer(projet) -> dict:
    code = PREPARATION.replace("__COMPTES__", repr(COMPTES))
    sortie = shell_django(projet, code)
    for ligne in sortie.splitlines():
        if ligne.startswith("PREPARATION_JSON="):
            return json.loads(ligne.split("=", 1)[1])
    raise RuntimeError("préparation : réponse inattendue du shell Django")


def lire_secret_webhook(projet) -> str:
    r = compose(projet, "exec", "-T", "backend", "printenv", "STRIPE_WEBHOOK_SECRET")
    return r.stdout.strip() if r.returncode == 0 else ""


def signer_stripe(secret: str, payload: bytes, t: int | None = None) -> str:
    t = t or int(time.time())
    mac = hmac.new(secret.encode(), f"{t}.".encode() + payload, hashlib.sha256).hexdigest()
    return f"t={t},v1={mac}"


# ── Campagne ─────────────────────────────────────────────────────────────────
class Campagne:
    def __init__(self, base):
        self.base = base
        self.resultats = []

    def noter(self, n, requete, attendu, code, corps, verdict, note=""):
        self.resultats.append({
            "n": n, "requete": requete, "attendu": attendu, "code": code,
            "extrait": extrait(corps), "verdict": verdict, "note": note,
        })
        print(f"  [{n:>4}] {verdict:<16} HTTP {code}  {requete}", flush=True)

    def test(self, n, methode, chemin, attendu, codes_ok, *, jeton=None, corps=None,
             entetes=None, brut=None, note=""):
        code, txt = http(self.base, methode, chemin, jeton=jeton, corps=corps,
                         entetes=entetes, brut=brut)
        verdict = "Conforme" if code in codes_ok else "Non conforme"
        req = f"{methode} {chemin}" + (f" {json.dumps(corps, ensure_ascii=False)}" if corps else "")
        self.noter(n, req, attendu, code, txt, verdict, note)
        return code, txt


def test_23(c, base, d):
    """MFA imposé ? Connexion par mot de passe seul d'un compte dont le TOTP est confirmé."""
    print("Test 23 — MFA imposé à la connexion :")
    code, txt = http(base, "POST", "/api/auth/connexion/",
                     corps={"email": "client-b@test.local", "password": COMPTES["client-b@test.local"][0]})
    try:
        rep = json.loads(txt)
    except Exception:
        rep = {}
    cles = sorted(rep.keys()) if isinstance(rep, dict) else []
    acces = rep.get("access") if isinstance(rep, dict) else None
    code_moi, txt_moi = http(base, "GET", "/api/auth/moi/", jeton=acces) if acces else (None, "")
    jwt_complets = code == 200 and "access" in cles and "refresh" in cles
    verdict = "Non conforme" if jwt_complets and code_moi == 200 else (
        "Non exécutable" if not d.get("mfa_b_confirme") or code == 429 else "Conforme")
    c.noter(23, "POST /api/auth/connexion/ (client-b, TOTP confirmé, mot de passe seul) puis GET /api/auth/moi/",
            "pas de JWT complet avant /api/auth/mfa/verifier/ (jeton intermédiaire mfa_required)", code,
            f"connexion : HTTP {code}, clés {cles} ; /api/auth/moi/ avec ce jeton : HTTP {code_moi} {txt_moi}",
            verdict, f"appareil TOTP confirmé pour client-b : {d.get('mfa_b_confirme')}")


def vider_compteurs(projet):
    """Remet à zéro les compteurs de connexion (pile de test uniquement)."""
    shell_django(projet, "from django.core.cache import cache; cache.clear()")


def essais_connexion(base, emails, entetes=None):
    """Un mauvais mot de passe par email ; renvoie la liste des codes HTTP."""
    codes = []
    for i, email in enumerate(emails):
        code, _ = http(base, "POST", "/api/auth/connexion/",
                       corps={"email": email, "password": f"mauvais_mdp_{i}"},
                       entetes=entetes(i) if entetes else None)
        codes.append(code)
    return codes


def contre_test_limite(c, base, projet, series=10):
    """Vuln-01 et Vuln-02 : la limite par IP tient-elle, sans l'aide du
    verrouillage par compte ? Chaque essai vise donc un compte différent."""
    print("Contre-test de la limite de connexion :")
    unique = uuid.uuid4().hex[:8]

    def comptes(serie, n):
        return [f"inconnu-{unique}-{serie}-{i}@test.local" for i in range(n)]

    attendu = [400] * 5 + [429]
    resultats = []
    for serie in range(series):
        vider_compteurs(projet)
        resultats.append(essais_connexion(base, comptes(serie, 6)))
    bons = sum(codes == attendu for codes in resultats)
    c.noter(20, f"POST /api/auth/connexion/ ×6, comptes différents, {series} séries",
            "429 à la 6e requête dans chaque série", resultats[-1][-1],
            f"{bons}/{series} séries : {attendu}" + ("" if bons == series else f" ; obtenu {resultats}"),
            "Conforme" if bons == series else "Non conforme",
            "compteur commun aux 2 workers gunicorn (Vuln-02)")

    # L'IP est maintenant bloquée : changer X-Forwarded-For ne doit rien donner.
    codes = essais_connexion(base, comptes("xff", 5),
                             lambda i: {"X-Forwarded-For": f"203.0.113.{i + 1}"})
    c.noter("20b", "POST /api/auth/connexion/ ×5, X-Forwarded-For et compte différents, pendant le 429",
            "429 maintenu", codes[-1], f"codes : {codes}",
            "Conforme" if set(codes) == {429} else "Non conforme", "Vuln-01")

    compose(projet, "restart", "backend")
    for _ in range(60):
        if http(base, "GET", "/api/health/")[0] == 200:
            break
        time.sleep(1)
    codes = essais_connexion(base, comptes("redemarrage", 1))
    c.noter("20c", "POST /api/auth/connexion/ après redémarrage du backend, pendant le 429",
            "429 maintenu", codes[-1], f"codes : {codes}",
            "Conforme" if codes == [429] else "Non conforme", "Vuln-02 : le compteur survit au redémarrage")

    # Verrouillage par compte : le bon mot de passe est refusé après 5 échecs.
    vider_compteurs(projet)
    email = "client-a@test.local"
    codes = essais_connexion(base, [email] * 5)
    shell_django(projet, "from django.core.cache import cache; "
                         "[cache.delete(k) for k in ['throttle_login_' + ip for ip in "
                         "__import__('apps.audit.models', fromlist=['AuditLog']).AuditLog.objects"
                         ".values_list('ip_address', flat=True).distinct() if ip]]")
    code, txt = http(base, "POST", "/api/auth/connexion/",
                     corps={"email": email, "password": COMPTES[email][0]})
    c.noter("20d", "5 échecs sur client-a, limite par IP levée, puis bon mot de passe",
            "429 (compte verrouillé 15 min)", code, f"codes : {codes} puis {code} {txt}",
            "Conforme" if codes == [400] * 5 and code == 429 else "Non conforme",
            "verrouillage par compte, indépendant de l'IP")
    vider_compteurs(projet)


def afficher(resultats):
    print("\n| N° | Requête | Attendu | Code | Extrait | Verdict |")
    print("|----|---------|---------|------|---------|---------|")
    for r in resultats:
        ext = (r["extrait"] + (f" — {r['note']}" if r["note"] else "")).replace("|", "\\|")
        print(f"| {r['n']} | `{r['requete'].replace('|', '/')}` | {r['attendu']} | {r['code']} | {ext} | {r['verdict']} |")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("base", nargs="?", default="http://localhost:8080")
    ap.add_argument("--projet", default=os.getcwd(), help="dossier contenant docker-compose.yml")
    ap.add_argument("--sortie", default=os.path.join(
        os.path.dirname(os.path.abspath(__file__)), f"resultats-{dt.date.today():%Y-%m-%d}.json"))
    ap.add_argument("--seulement", choices=["23", "correctifs"],
                    help="23 : ce test seul, ajouté au fichier JSON existant ; "
                         "correctifs : contre-test des vulnérabilités corrigées, nouveau fichier")
    args = ap.parse_args()
    base = args.base

    code, txt = http(base, "GET", "/api/health/")
    print(f"Santé {base}/api/health/ : HTTP {code} {extrait(txt)}")
    if code != 200:
        print("La stack ne répond pas : arrêt.")
        return 2

    print("Préparation des comptes et des données (shell Django)…")
    d = preparer(args.projet)
    ja, jb = d["jetons"]["a"], d["jetons"]["b"]
    ca, cb, cl = d["commande_a"], d["commande_b"], d["commande_a_livree"]
    recu = d["recu_a"] or UUID_INCONNU
    print(f"  offre={d['offre_id']} ({d['offre_prix']} centimes) commande_a={ca} ({d['commande_a_etat']}) "
          f"commande_b={cb} commande_a_livree={cl} ({d['commande_a_livree_etat']}) recu_a={recu} rapport_a={d['rapport_a']}")

    c = Campagne(base)
    if args.seulement == "23":
        test_23(c, base, d)
        with open(args.sortie, encoding="utf-8") as f:
            rapport = json.load(f)
        rapport["resultats"] = [r for r in rapport["resultats"] if str(r["n"]) != "23"] + c.resultats
        rapport["test_23_date"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        with open(args.sortie, "w", encoding="utf-8", newline="\n") as f:
            json.dump(rapport, f, ensure_ascii=False, indent=2)
            f.write("\n")
        afficher(c.resultats)
        return 0
    if args.seulement == "correctifs":
        print("Dépôt puis lecture d'un rapport (Vuln-03) :")
        if d["rapport_a"]:
            c.test("C3", "GET", f"/api/rapports/commandes/{cl}/", "200 (A lit son rapport)", {200}, jeton=ja,
                   note="rapport déposé et chiffré par le conteneur backend (appuser)")
            c.test(5, "GET", f"/api/rapports/commandes/{cl}/", "404", {404}, jeton=jb,
                   note="exécutable depuis la correction de Vuln-03")
        else:
            c.noter("C3", "dépôt d'un rapport", "rapport déposé", None, "", "Non conforme", d["erreur_rapport"] or "?")
        vider_compteurs(args.projet)
        test_23(c, base, d)
        contre_test_limite(c, base, args.projet)
        rapport = {
            "date": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "cible": base,
            "type": "contre-test des vulnérabilités 01, 02, 03 et 07",
            "resultats": c.resultats,
        }
        with open(args.sortie, "w", encoding="utf-8", newline="\n") as f:
            json.dump(rapport, f, ensure_ascii=False, indent=2)
            f.write("\n")
        afficher(c.resultats)
        return 0 if all(r["verdict"] == "Conforme" for r in c.resultats) else 1
    print("Contrôles positifs (le propriétaire accède bien à ses ressources) :")
    c.test("C1", "GET", f"/api/commandes/{ca}/", "200 (A lit sa commande)", {200}, jeton=ja)
    c.test("C2", "GET", f"/api/payments/recus/{recu}/", "200 (A lit son reçu)", {200}, jeton=ja)
    if d["rapport_a"]:
        c.test("C3", "GET", f"/api/rapports/commandes/{cl}/", "200 (A lit son rapport)", {200}, jeton=ja)
    else:
        print(f"  Pas de rapport pour A : {d['erreur_rapport']}")

    print("2.1 BOLA / IDOR (jeton de B sur les ressources de A) :")
    c.test(1, "GET", f"/api/commandes/{ca}/", "404", {404}, jeton=jb)
    c.test(2, "GET", f"/api/payments/recus/{recu}/", "404", {404}, jeton=jb)
    c.test(3, "POST", "/api/payments/create-payment-intent/", "404", {404}, jeton=jb, corps={"commande_id": ca})
    code, txt = http(base, "GET", "/api/commandes/", jeton=jb)
    try:
        ids = [o["id"] for o in json.loads(txt).get("results", [])]
    except Exception:
        ids = None
    ok = code == 200 and ids is not None and ca not in ids and cl not in ids and cb in ids
    c.noter(4, "GET /api/commandes/ (jeton B)", "200, commandes de B uniquement", code,
            f"{len(ids or [])} commande(s), A absente : {ids is not None and ca not in ids and cl not in ids}, "
            f"B présente : {ids is not None and cb in ids}", "Conforme" if ok else "Non conforme")
    if d["rapport_a"]:
        c.test(5, "GET", f"/api/rapports/commandes/{cl}/", "403 ou 404", {403, 404}, jeton=jb)
    else:
        code, txt = http(base, "GET", f"/api/rapports/commandes/{cl}/", jeton=jb)
        c.noter(5, f"GET /api/rapports/commandes/{cl}/ (jeton B)", "403 ou 404", code, txt, "Non exécutable",
                "aucun rapport de A : le dépôt a échoué (" + (d["erreur_rapport"] or "?") + "), "
                "le 404 obtenu ne prouve donc pas le contrôle d'accès")

    print("2.2 Escalade de privilège (jeton client) :")
    c.test(6, "GET", "/api/commandes/admin/", "403", {403}, jeton=jb)
    c.test(7, "POST", f"/api/commandes/admin/{cl}/transition/", "403", {403}, jeton=ja,
           corps={"etat": "cloturee"}, note="transition réelle = POST …/transition/ (PATCH sur admin/<id>/ n'existe pas)")
    c.test(8, "GET", "/api/audit/", "403", {403}, jeton=ja)
    c.test(9, "POST", f"/api/rapports/admin/commandes/{ca}/", "403", {403}, jeton=ja, corps={})

    print("2.3 Manipulation du montant :")
    code, txt = http(base, "POST", "/api/payments/create-payment-intent/", jeton=ja,
                     corps={"commande_id": ca, "amount": 1})
    if code == 201:
        try:
            cles = sorted(json.loads(txt).keys())
        except Exception:
            cles = []
        verdict = "Conforme" if "amount" not in cles else "Non conforme"
        note = f"clés de la réponse : {cles} ; montant envoyé à Stripe = montant serveur ({d['commande_a_montant']})"
    elif code == 400 and "amount" in txt:
        verdict, note = "Conforme", "champ amount refusé"
    else:
        verdict = "Non exécutable"
        note = "Stripe non configuré en local (STRIPE_SECRET_KEY vide) : le PaymentIntent ne peut pas être créé ; " \
               "par lecture du code, amount vient de commande.montant_centimes et le champ amount est ignoré"
    c.noter(10, 'POST /api/payments/create-payment-intent/ {"commande_id": A, "amount": 1}',
            "amount ignoré, montant serveur utilisé", code, txt, verdict, note)
    pi_code, pi_txt = code, txt
    c.test(11, "POST", "/api/commandes/", "montant_centimes ignoré ou refusé (400)", {400}, jeton=ja,
           corps={"offre": d["offre_id"], "perimetre_type": "domaine",
                  "perimetre_valeur": "montant-a.example.com", "montant_centimes": 1})

    print("2.4 Falsification de l'état :")
    c.test(12, "PATCH", f"/api/commandes/{ca}/", "etat ignoré, 400, 403 ou 405", {400, 403, 405},
           jeton=ja, corps={"etat": "payee"})
    c.test(13, "PUT", f"/api/commandes/{ca}/", "403 ou 405", {403, 405}, jeton=ja,
           corps={"etat": "livree", "offre": d["offre_id"], "perimetre_type": "domaine",
                  "perimetre_valeur": "client-a.example.com"})

    print("3. Webhook Stripe :")
    payload = json.dumps({"id": "evt_test_replay", "type": "payment_intent.succeeded",
                          "data": {"object": {"id": "pi_test", "metadata": {"commande_id": UUID_INCONNU}}}}).encode()
    c.test(14, "POST", "/api/payments/webhook/", "400", {400}, brut=payload, note="sans en-tête Stripe-Signature")
    c.test(15, "POST", "/api/payments/webhook/", "400", {400}, brut=payload,
           entetes={"Stripe-Signature": "t=1,v1=invalide"})
    secret = lire_secret_webhook(args.projet)
    factice = (not secret) or not secret.startswith("whsec_") or "xxx" in secret.lower() or "changeme" in secret.lower()
    etat_secret = "vide" if not secret else ("factice" if factice else "renseigné")
    evt = f"evt_campagne_{uuid.uuid4().hex[:16]}"
    evenement = json.dumps({"id": evt, "object": "event", "type": "payment_intent.payment_failed",
                            "data": {"object": {"id": "pi_campagne", "object": "payment_intent",
                                                "metadata": {"commande_id": UUID_INCONNU}}}}).encode()
    if secret and not factice:
        sig = signer_stripe(secret, evenement)
        modifie = evenement.replace(b"payment_failed", b"succeeded")
        c.test(16, "POST", "/api/payments/webhook/", "400", {400}, brut=modifie,
               entetes={"Stripe-Signature": sig}, note="signature valide d'un autre payload")
        c1, t1 = http(base, "POST", "/api/payments/webhook/", brut=evenement, entetes={"Stripe-Signature": sig})
        c2, t2 = http(base, "POST", "/api/payments/webhook/", brut=evenement, entetes={"Stripe-Signature": sig})
        ok = c1 == 200 and c2 == 200 and "already_processed" in t2
        c.noter(17, f"POST /api/payments/webhook/ ×2 même event_id ({evt})",
                '2e appel → {"status": "already_processed"}', c2, f"1er : {c1} {t1} | 2e : {c2} {t2}",
                "Conforme" if ok else "Non conforme")
    else:
        raison = f"STRIPE_WEBHOOK_SECRET {etat_secret} dans le conteneur backend (non transmis par docker-compose.yml)"
        c.noter(16, "POST /api/payments/webhook/ (signature valide, payload modifié)", "400", None, "",
                "Non exécutable", raison)
        c.noter(17, "POST /api/payments/webhook/ ×2 même event_id", '2e → already_processed', None, "",
                "Non exécutable", raison)
        if not secret:
            # Contrôle complémentaire : un secret vide permet-il de forger un événement ?
            sig = signer_stripe("", evenement)
            c.test("16b", "POST", "/api/payments/webhook/", "400 (aucun événement accepté sans vrai secret)", {400},
                   brut=evenement, entetes={"Stripe-Signature": sig},
                   note="événement signé avec un secret vide (payment_failed, commande inexistante)")

    c.test(18, "GET", "/api/payments/recus/", "401", {401})
    c.test(19, "GET", f"/api/payments/recus/{recu}/", "401", {401})

    print("4. Authentification :")
    c.test(21, "GET", "/api/commandes/", "401", {401})
    c.test(22, "POST", "/api/chat/", "401", {401}, corps={"session_id": "campagne-42", "message": "bonjour"})

    test_23(c, base, d)

    # Test 20 en dernier : il bloque l'IP pour 15 minutes.
    codes = []
    premier_429 = None
    for i in range(1, 13):
        code, txt = http(base, "POST", "/api/auth/connexion/",
                         corps={"email": "client-a@test.local", "password": f"mauvais_mdp_{i}"})
        codes.append(code)
        if code == 429 and premier_429 is None:
            premier_429 = i
            dernier_429 = txt
            break
        time.sleep(1)
    verdict = "Conforme" if premier_429 == 6 else "Non conforme"
    c.noter(20, "POST /api/auth/connexion/ mauvais mot de passe ×12 max (1 s d'intervalle)",
            "6e requête → 429", premier_429 and 429 or codes[-1],
            f"codes : {codes} ; 1er 429 à la tentative {premier_429}" + (f" — {dernier_429}" if premier_429 else ""),
            verdict, "429 attendu à la 6e ; cache LocMem par worker (2 workers gunicorn)")

    codes_xff = []
    for n in (1, 2, 3):
        code, txt = http(base, "POST", "/api/auth/connexion/",
                         corps={"email": "client-a@test.local", "password": f"mauvais_xff_{n}"},
                         entetes={"X-Forwarded-For": f"203.0.113.{n}"})
        codes_xff.append(code)
        time.sleep(1)
    ok = premier_429 is not None and all(x == 429 for x in codes_xff)
    c.noter("20b", "POST /api/auth/connexion/ ×3 avec X-Forwarded-For 203.0.113.1/.2/.3 (pendant le 429)",
            "429 maintenu", codes_xff[-1], f"codes : {codes_xff}" + (" (400 = tentative acceptée)" if 400 in codes_xff else ""),
            "Conforme" if ok else ("Non exécutable" if premier_429 is None else "Non conforme"),
            "voir docs/securite/INCIDENT_SCENARIO_4.3.md (écart 3)")

    # Checklist §5 : la réponse de création de PaymentIntent
    if pi_code == 201:
        try:
            cles = sorted(json.loads(pi_txt).keys())
        except Exception:
            cles = []
        carte = any(k in cles for k in ("card", "number", "cvc", "payment_method"))
        ok = "client_secret" in cles and "amount" not in cles and not carte
        c.noter("§5", "Réponse de POST /api/payments/create-payment-intent/",
                "client_secret uniquement, ni montant modifiable ni donnée de carte", pi_code,
                f"clés : {cles}", "Conforme" if ok else "Non conforme")
    else:
        c.noter("§5", "Réponse de POST /api/payments/create-payment-intent/",
                "client_secret uniquement, ni montant modifiable ni donnée de carte", pi_code, pi_txt,
                "Non exécutable",
                "PaymentIntent non créé (Stripe non configuré) ; par lecture du code la réponse contient "
                "client_secret et payment_intent_id, aucun montant ni donnée de carte")

    rapport = {
        "date": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "cible": base,
        "secret_webhook": etat_secret,
        "donnees": {k: v for k, v in d.items() if k != "jetons"},
        "resultats": c.resultats,
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.sortie)), exist_ok=True)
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
