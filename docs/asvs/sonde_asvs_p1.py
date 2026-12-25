"""Sondes ASVS de la partie P1 (25/12/2026).

Preuve des verdicts des grilles docs/asvs/. Affiche les resultats, ne valide rien.
Execution : copier dans backend/tests/ sous le nom test_sonde_asvs.py puis
pytest -s tests/test_sonde_asvs.py
"""
import base64, json, logging, time
from unittest.mock import patch
import jwt, pytest
from django.conf import settings
from django.contrib.auth.hashers import PBKDF2PasswordHasher
from django.core import mail
from django.core.cache import cache
from django_otp.oath import totp
from rest_framework.test import APIClient
from django.db import DatabaseError, transaction
from django_otp.plugins.otp_totp.models import TOTPDevice
from apps.accounts.models import AppareilTOTP, Role, User
from apps.audit.models import AuditLog
from apps.audit.journalisation import FiltreDonneesSensibles, JsonFormatter
from apps.auth.throttles import LoginRateThrottle
from apps.auth.tokens import generate_reset_token
pytestmark = pytest.mark.django_db
MDP = "MotdepasseA1"
def P(k, v): print(f"@@ {k} => {v}")
@pytest.fixture(autouse=True)
def iso():
    cache.clear()
    with patch.object(LoginRateThrottle, "allow_request", return_value=True): yield
    cache.clear()
def c(): return APIClient(raise_request_exception=False)
def login(e, m=MDP): return c().post("/api/auth/connexion/", {"email": e, "password": m}, format="json")
def ins(e, m): return c().post("/api/auth/inscription/", {"email": e, "password": m}, format="json")
def bearer(t):
    a = c(); a.credentials(HTTP_AUTHORIZATION=f"Bearer {t}"); return a

def test_mdp():
    P("mdp courant Password1", ins("a1@t.io", "Password1").status_code)
    P("mdp 8 car. sans maj", ins("a2@t.io", "motdepasselongsansmajuscule").status_code)
    P("mdp 80 car.", (ins("a3@t.io", "Aa1" + "x"*77).status_code, login("a3@t.io", "Aa1" + "x"*77).status_code))
    P("mdp 80 tronque ?", login("a3@t.io", "Aa1" + "x"*76).status_code)
    P("mdp 200 car.", ins("a4@t.io", "Aa1" + "x"*197).status_code)
    u = "Aa1 é漢字😀 mot"
    P("mdp unicode", (ins("a5@t.io", u).status_code, login("a5@t.io", u).status_code))
    ins("a6@t.io", "  MotdepasseA1  "); us = User.objects.get(email="a6@t.io")
    P("espaces rognes a l'inscription", (us.check_password("MotdepasseA1"), us.check_password("  MotdepasseA1  ")))
    P("casse respectee", login("a6@t.io", "motdepassea1").status_code)
    P("hash", us.password[:45]); P("pbkdf2 iter", PBKDF2PasswordHasher.iterations)
    r = ins("a6@t.io", MDP); P("inscription email existant", (r.status_code, r.json()))
def test_temps():
    User.objects.create_user("t@t.io", MDP)
    def m(f):
        L=[]
        for _ in range(8):
            cache.clear(); s=time.perf_counter(); f(); L.append(time.perf_counter()-s)
        return round(sorted(L)[4]*1000,1)
    P("temps ms connexion existant/inconnu", (m(lambda: login("t@t.io","x")), m(lambda: login("zz@t.io","x"))))
    def rz(e): return c().post("/api/auth/reinitialisation/", {"email": e}, format="json")
    P("temps ms reinit existant/inconnu (sans SMTP)", (m(lambda: rz("t@t.io")), m(lambda: rz("zz@t.io"))))
def test_sessions():
    u = User.objects.create_user("s@t.io", MDP)
    j = login("s@t.io").json(); j2 = login("s@t.io").json()
    P("deux sessions simultanees distinctes", j["refresh"] != j2["refresh"])
    P("deconnexion", bearer(j["access"]).post("/api/auth/deconnexion/", {"refresh": j["refresh"]}, format="json").status_code)
    P("acces apres deconnexion", bearer(j["access"]).get("/api/auth/moi/").status_code)
    tk = generate_reset_token(u)
    d = {"uid": str(u.pk), "token": tk, "password": "NouveauMdpB2"}
    P("reinit / rejeu du lien", (c().post("/api/auth/reinitialisation/confirmer/", d, format="json").status_code, c().post("/api/auth/reinitialisation/confirmer/", d, format="json").status_code))
    P("mail de notification apres reinit", len(mail.outbox))
    P("ancien acces apres reinit mdp", bearer(j2["access"]).get("/api/auth/moi/").status_code)
    r = c().post("/api/auth/refresh/", {"refresh": j2["refresh"]}, format="json")
    P("ancien refresh apres reinit mdp", r.status_code)
    a = jwt.decode(j2["refresh"], options={"verify_signature": False}); P("claims refresh", sorted(a))
    b = jwt.decode(j2["access"], options={"verify_signature": False}); P("claims acces", (sorted(b), b["exp"]-b["iat"]))
    from datetime import timedelta
    from rest_framework_simplejwt.tokens import RefreshToken
    u.refresh_from_db(); old = RefreshToken.for_user(u); old.set_exp(lifetime=timedelta(hours=1))
    n = c().post("/api/auth/refresh/", {"refresh": str(old)}, format="json").json()["refresh"]
    P("rotation remet 7 jours pleins (jours)", round((jwt.decode(n, options={"verify_signature": False})["exp"]-time.time())/86400,2))
def test_jwt():
    u = User.objects.create_user("j@t.io", MDP); j = login("j@t.io").json()
    b = jwt.decode(j["access"], options={"verify_signature": False}); k = settings.SECRET_KEY
    g = lambda t: bearer(t).get("/api/auth/moi/").status_code
    P("temoin valide", g(j["access"]))
    P("alg none", g(jwt.encode(b, None, algorithm="none")))
    P("HS512 meme cle", g(jwt.encode(b, k, algorithm="HS512")))
    P("autre cle", g(jwt.encode(b, "x"*50, algorithm="HS256")))
    P("jwk/jku dans l'en-tete", g(jwt.encode(b, "x"*50, algorithm="HS256", headers={"jku": "http://e.io", "jwk": {"kty": "oct", "k": "eHh4"}})))
    P("expire", g(jwt.encode({**b, "exp": int(time.time())-10}, k, algorithm="HS256")))
    P("refresh utilise comme acces", g(j["refresh"]))
    P("acces utilise comme refresh", c().post("/api/auth/refresh/", {"refresh": j["access"]}, format="json").status_code)
    P("aud etranger accepte ?", g(jwt.encode({**b, "aud": "autre-service"}, k, algorithm="HS256")))
    h, p, s = j["access"].split("."); P("contenu modifie", g(h+"."+base64.urlsafe_b64encode(json.dumps({**b,"user_id":"x"}).encode()).decode().rstrip("=")+"."+s))
def test_mfa():
    u = User.objects.create_user("m@t.io", MDP); a = bearer(login("m@t.io").json()["access"])
    P("activation MFA sans mot de passe", a.post("/api/auth/mfa/activer/").status_code)
    d = AppareilTOTP.objects.get(user=u); P("secret TOTP bits / debut en base", (len(d.bin_key)*8, TOTPDevice.objects.get(user=u).key[:3], d.tolerance, d.step, d.digits))
    d.confirmed = True; d.save()
    def essai(off):
        cache.clear(); x = AppareilTOTP.objects.get(pk=d.pk); x.last_t=-1; x.drift=0; x.throttle_reset(commit=False); x.save()
        t = login("m@t.io").json()["mfa_jeton"]; code = f"{totp(d.bin_key, t0=-30*off):06d}"
        r = c().post("/api/auth/mfa/connexion/", {"mfa_jeton": t, "code": code}, format="json").status_code
        r2 = c().post("/api/auth/mfa/connexion/", {"mfa_jeton": t, "code": code}, format="json").status_code
        return r, r2
    P("TOTP fenetre 0 / rejeu", essai(0)); P("TOTP fenetre -1", essai(-1)[0]); P("TOTP fenetre -2", essai(-2)[0])
    n = AuditLog.objects.filter(detail__icontains="TOTP incorrect").count(); P("rejeux journalises", n)
    P("desactivation mauvais mdp journalisee ?", (a.post("/api/auth/mfa/desactiver/", {"password": "x"}, format="json").status_code, AuditLog.objects.filter(target_type="mfa", result="echec").count() - n))
    tk = generate_reset_token(u); c().post("/api/auth/reinitialisation/confirmer/", {"uid": str(u.pk), "token": tk, "password": "NouveauMdpB2"}, format="json"); cache.clear()
    P("apres reinit, MFA toujours exigee", list(login("m@t.io", "NouveauMdpB2").json()))
    P("mails envoyes", len(mail.outbox))
def test_journal(caplog):
    u = User.objects.create_user("l@t.io", MDP); a = bearer(login("l@t.io").json()["access"]); n = AuditLog.objects.count(); caplog.clear()
    def lignes():
        o=[]
        for r in caplog.records:
            FiltreDonneesSensibles().filter(r); o.append(JsonFormatter().format(r)[:330])
        caplog.clear(); return o
    a.get("/api/audit/"); P("403 en audit / log", (AuditLog.objects.count()-n, lignes()))
    c().get("/api/auth/moi/"); P("401 log", lignes())
    ins("pas-un-email", "x"); P("validation 400 log", lignes())
    c().post("/api/auth/refresh/", {"refresh": "faux"}, format="json"); P("refresh invalide log", lignes())
    c().post("/api/auth/reinitialisation/confirmer/", {"uid": str(u.pk), "token": "1:x", "password": MDP}, format="json"); P("lien reinit invalide: audit", (AuditLog.objects.count()-n, lignes()))
    e = AuditLog.objects.filter(action="connexion").first(); P("entree audit", (e.actor_id is not None, e.ip_address, str(e.created_at.tzinfo)))
    e.detail = "falsifie"
    for nom, f in (("modification", e.save), ("suppression", e.delete)):
        try:
            with transaction.atomic(): f()
            P("audit " + nom, "acceptee")
        except DatabaseError as x: P("audit " + nom, str(x).splitlines()[0])
    r = logging.LogRecord("x", 20, "", 0, "a\n{\"faux\":1}\r\nb", None, None); FiltreDonneesSensibles().filter(r); P("injection CRLF", JsonFormatter().format(r))
def test_erreur(settings, caplog):
    settings.DEBUG = False
    u = User.objects.create_user("e@t.io", MDP); a = bearer(login("e@t.io").json()["access"])
    with patch("apps.auth.views.UserMeSerializer", side_effect=RuntimeError("secret-interne")):
        r = a.get("/api/auth/moi/")
    P("500", (r.status_code, r["content-type"], r.content[:200], "journalisee" if any(x.exc_info for x in caplog.records) else "non"))
    r = c().post("/api/auth/reinitialisation/confirmer/", {"uid": "x\u0000", "token": "a", "password": MDP}, format="json"); P("uid bizarre", r.status_code)
    r = c().post("/api/auth/connexion/", data="{", content_type="application/json"); P("json casse", (r.status_code, r.content[:120]))
