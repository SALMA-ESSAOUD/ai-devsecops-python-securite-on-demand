"""Menace T32 : le pixel de télémétrie du SDK Hyperswitch reçoit le client_secret.

La page du SDK Hyperswitch (iframe de paiement) contient une image
``https://static.scarf.sh/a.png`` avec ``referrerpolicy="no-referrer-when-downgrade"``.
Le navigateur envoie donc à static.scarf.sh l'adresse de l'iframe, qui contient
le ``client_secret`` du paiement.

Sur le staging, nginx sert le SDK (bloc ``server ${SDK_DOMAIN}`` de
``infra/nginx/nginx-https.conf.template``) et pose deux protections :

- ``sub_filter`` retire l'adresse du pixel de la page ;
- une CSP ``img-src`` sans static.scarf.sh bloque le pixel si une autre version
  du SDK le réintroduit sous une autre forme.

Ce test lit ces deux réglages dans le gabarit nginx (rien n'est recopié ici),
les applique à une page qui reprend la balise du SDK, puis l'ouvre dans
Chromium. Il échoue si une requête part vers static.scarf.sh, et vérifie aussi
chaque protection séparément.

Lancement : pytest tests-navigateur/ (PW_CHANNEL=msedge pour utiliser Edge).
"""

import http.server
import os
import re
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

RACINE = Path(__file__).resolve().parents[1]
GABARIT_HTTPS = RACINE / "infra" / "nginx" / "nginx-https.conf.template"

# Balise telle qu'elle figure dans public/build.html du SDK Hyperswitch.
PIXEL = (
    '<img referrerpolicy="no-referrer-when-downgrade" alt="" '
    'src="https://static.scarf.sh/a.png?x-pxid=7cdc8831-68f6-49d8-b7f8-cede711681b2"'
    " />"
)
PAGE_SDK = (
    "<!DOCTYPE html><html><head><title>SDK</title></head>"
    f"<body>{PIXEL}<div id='app'></div></body></html>"
)


def bloc_sdk() -> str:
    """Bloc server du SDK Hyperswitch dans le gabarit nginx HTTPS."""
    texte = GABARIT_HTTPS.read_text(encoding="utf-8")
    motif = r"server\s*\{[^{}]*server_name\s+\$\{SDK_DOMAIN\};.*?\n\}"
    m = re.search(motif, texte, re.S)
    assert m, "bloc server ${SDK_DOMAIN} introuvable dans nginx-https.conf.template"
    return m.group(0)


def reglages_sdk() -> tuple[tuple[str, str], str]:
    """(motif, remplacement) du sub_filter et CSP servie avec la page du SDK."""
    bloc = bloc_sdk()
    sub = re.findall(r"sub_filter\s+'([^']+)'\s+'([^']*)';", bloc)
    csp = re.findall(r'add_header\s+Content-Security-Policy\s+"([^"]+)"', bloc)
    assert len(sub) == 1, "sub_filter du pixel scarf introuvable"
    assert len(csp) == 1, "CSP du serveur du SDK introuvable"
    return sub[0], csp[0]


class _Origine:
    """Serveur local qui joue le serveur du SDK derrière nginx."""

    def __init__(self, corps: str, entetes: dict[str, str]):
        origine = self
        self.corps, self.entetes = corps, entetes

        class Gestionnaire(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                for nom, valeur in origine.entetes.items():
                    self.send_header(nom, valeur)
                self.end_headers()
                self.wfile.write(origine.corps.encode())

            def log_message(self, *args):
                pass

        self.serveur = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Gestionnaire)
        self.url = f"http://127.0.0.1:{self.serveur.server_address[1]}/"
        threading.Thread(target=self.serveur.serve_forever, daemon=True).start()

    def arreter(self):
        self.serveur.shutdown()


def requetes_scarf(corps: str, entetes: dict[str, str]) -> list[str]:
    """Ouvre la page dans Chromium et renvoie les requêtes parties vers scarf.

    Les requêtes vers static.scarf.sh sont interceptées et annulées : rien ne
    sort du poste. Une image bloquée par la CSP n'atteint jamais l'interception.
    """
    origine = _Origine(corps, entetes)
    parties: list[str] = []
    try:
        with sync_playwright() as p:
            navigateur = p.chromium.launch(channel=os.environ.get("PW_CHANNEL") or None)
            page = navigateur.new_page()

            def intercepter(route):
                parties.append(route.request.url)
                route.abort()

            page.route("**/*scarf*/**", intercepter)
            page.goto(origine.url, wait_until="load")
            page.wait_for_timeout(500)
            navigateur.close()
    finally:
        origine.arreter()
    return parties


def test_t32_reglages_du_serveur_sdk():
    (motif, remplacement), csp = reglages_sdk()
    bloc = bloc_sdk()
    assert motif == "https://static.scarf.sh/a.png"
    assert "scarf" not in remplacement
    # sub_filter ne lit pas une réponse compressée.
    assert re.search(r'proxy_set_header\s+Accept-Encoding\s+"";', bloc)
    assert re.search(r"sub_filter_once\s+off;", bloc)
    img_src = re.search(r"img-src([^;]*)", csp)
    assert img_src, "la CSP du SDK doit restreindre img-src"
    sources = img_src.group(1).split()
    assert not any("scarf" in s for s in sources)
    assert "*" not in sources and "https:" not in sources


def test_t32_aucun_pixel_envoye_avec_les_deux_protections():
    (motif, remplacement), csp = reglages_sdk()
    page = PAGE_SDK.replace(motif, remplacement)
    assert requetes_scarf(page, {"Content-Security-Policy": csp}) == []


def test_t32_la_csp_seule_bloque_le_pixel():
    _, csp = reglages_sdk()
    assert requetes_scarf(PAGE_SDK, {"Content-Security-Policy": csp}) == []


def test_t32_le_sub_filter_seul_retire_le_pixel():
    (motif, remplacement), _ = reglages_sdk()
    assert requetes_scarf(PAGE_SDK.replace(motif, remplacement), {}) == []


def test_t32_temoin_sans_protection_le_pixel_part():
    """Témoin : sans les réglages nginx, la requête vers scarf part bien.
    Sans ce témoin, les tests ci-dessus pourraient passer pour une autre raison."""
    assert len(requetes_scarf(PAGE_SDK, {})) == 1


def appel_api_depuis_page_sdk(remplacement: str) -> str:
    """Page du SDK avec sa CSP en balise meta : résultat d'un appel à l'API."""
    (motif, _), csp = reglages_sdk()
    api = _Origine("ok", {"Access-Control-Allow-Origin": "*"})
    page_sdk = PAGE_SDK.replace(
        "<head>",
        '<head><meta http-equiv="Content-Security-Policy" content="'
        f"default-src 'self'; img-src 'self' {motif} https://www.paypalobjects.com; "
        f"connect-src 'self' {api.url}\">",
    )
    sdk = _Origine(
        page_sdk.replace(motif, remplacement), {"Content-Security-Policy": csp}
    )
    try:
        with sync_playwright() as p:
            navigateur = p.chromium.launch(channel=os.environ.get("PW_CHANNEL") or None)
            page = navigateur.new_page()
            page.goto(sdk.url, wait_until="load")
            resultat = page.evaluate(
                "url => fetch(url).then(r => r.text()).catch(() => 'bloqué')", api.url
            )
            navigateur.close()
    finally:
        sdk.arreter()
        api.arreter()
    return resultat


def test_t32_le_sub_filter_ne_coupe_pas_la_csp_du_sdk():
    """L'adresse du pixel figure aussi dans la CSP (balise meta) du SDK : le
    remplacement ne doit pas empêcher l'iframe d'appeler l'API de paiement."""
    (_, remplacement), _ = reglages_sdk()
    assert appel_api_depuis_page_sdk(remplacement) == "ok"


def test_t32_temoin_une_virgule_coupe_la_csp_du_sdk():
    """Témoin : avec « data:, », la CSP est coupée et l'appel est bloqué."""
    assert appel_api_depuis_page_sdk("data:,") == "bloqué"
