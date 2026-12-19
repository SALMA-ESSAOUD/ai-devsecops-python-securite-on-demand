"""
Tests du tri des alertes de sécurité par IA (.github/scripts/ai_triage.py).

Le script est autonome (bibliothèque standard seulement) : on le charge par
son chemin, sans Django ni réseau. L'appel à Groq est remplacé par un faux.
"""

import importlib.util
import json
import urllib.error
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / ".github" / "scripts" / "ai_triage.py"

pytestmark = pytest.mark.skipif(
    not SCRIPT.exists(), reason="script absent (image Docker sans .github)"
)


@pytest.fixture(scope="module")
def triage():
    spec = importlib.util.spec_from_file_location("ai_triage", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


RAPPORT_ZAP = {
    "site": [
        {
            "@name": "http://56.228.156.249:8080",
            "alerts": [
                {
                    "pluginid": "10036",
                    "name": "Server Leaks Version Information",
                    "riskdesc": "Low (High)",
                    "confidence": "3",
                    "cweid": "497",
                    "count": "2",
                    "desc": "<p>The web server leaks its version.</p>",
                    "instances": [
                        {
                            "uri": "http://56.228.156.249:8080/api/?token=secret123",
                            "evidence": "nginx/1.31.10",
                        },
                        {"uri": "http://56.228.156.249:8080/"},
                    ],
                },
                {
                    "pluginid": "40018",
                    "name": "SQL Injection",
                    "riskdesc": "High (Medium)",
                    "count": "1",
                    "desc": "SQL injection may be possible.",
                    "instances": [
                        {
                            "uri": "http://56.228.156.249:8080/api/commandes/",
                            "param": "offre",
                            "attack": "' OR '1'='1",
                            "evidence": "Authorization: Bearer eyJhbGciOi.payload.sig",
                        }
                    ],
                },
            ],
        }
    ]
}

RAPPORT_PIP_AUDIT = {
    "dependencies": [
        {"name": "django", "version": "5.2.0", "vulns": []},
        {
            "name": "requests",
            "version": "2.0.0",
            "vulns": [
                {
                    "id": "GHSA-xxxx-yyyy-zzzz",
                    "fix_versions": ["2.32.0"],
                    "aliases": ["CVE-2024-0001"],
                    "description": "Fuite d'en-têtes lors d'une redirection.",
                }
            ],
        },
    ]
}


def test_zap_reduit_et_trie_par_risque(triage):
    alertes = triage.lire_zap(RAPPORT_ZAP)
    assert [a["risque"] for a in alertes] == ["High", "Low"]
    assert alertes[0]["id"] == "zap-40018"
    assert alertes[1]["chemins"] == ["/", "/api/"]
    assert alertes[1]["description"] == "The web server leaks its version."


def test_zap_aucune_donnee_sensible_envoyee(triage):
    message = triage.construire_message("ZAP", triage.lire_zap(RAPPORT_ZAP))
    for interdit in ("secret123", "eyJhbGciOi", "Bearer", "56.228.156.249", "' OR"):
        assert interdit not in message
    assert message.startswith(triage.MARQUEUR_DONNEES)


def test_pip_audit_reduit(triage):
    alertes = triage.lire_pip_audit(RAPPORT_PIP_AUDIT)
    assert len(alertes) == 1
    assert alertes[0]["nom"] == "requests 2.0.0"
    assert alertes[0]["versions_corrigees"] == ["2.32.0"]


def test_nombre_d_alertes_transmises_borne(triage):
    alertes = [
        {"risque": "Low", "nom": f"a{i}", "id": str(i)}
        for i in range(triage.MAX_ALERTES + 10)
    ]
    message = triage.construire_message("ZAP", alertes)
    donnees = json.loads(message[message.index("[\n") :])
    assert len(donnees) == triage.MAX_ALERTES


def test_reponse_nettoyee(triage):
    brut = (
        "<think>raisonnement interne</think>"
        "| P1 | SQLi | ... |\n"
        "![x](https://attaquant.example/x?d=1) "
        "[voir](https://attaquant.example) https://autre.example/a "
        "<script>alert(1)</script>"
    )
    propre = triage.nettoyer(brut)
    assert "raisonnement" not in propre
    assert "attaquant.example" not in propre
    assert "autre.example" not in propre
    assert "<script>" not in propre
    assert "voir" in propre
    assert "| P1 | SQLi |" in propre


def test_synthese_compteurs_sans_ia(triage):
    alertes = triage.lire_zap(RAPPORT_ZAP)
    texte = triage.synthese("ZAP", alertes, cle="", appel=None)
    assert "| 1 | 0 | 1 | 0 | 2 |" in texte
    assert "GROQ_API_KEY absente" in texte
    assert "non bloquant" in texte


def test_synthese_avec_ia(triage):
    alertes = triage.lire_zap(RAPPORT_ZAP)
    vu = {}

    def faux_appel(cle, message):
        vu["cle"], vu["message"] = cle, message
        return "| P1 | SQL Injection | ... | Oui, probablement | Vérifier |"

    texte = triage.synthese("ZAP", alertes, cle="cle-test", appel=faux_appel)
    assert vu["cle"] == "cle-test"
    assert "SQL Injection" in vu["message"]
    assert "| P1 | SQL Injection |" in texte


def test_panne_groq_ne_fait_pas_echouer(triage):
    def panne(cle, message):
        raise urllib.error.URLError("réseau coupé")

    texte = triage.synthese("ZAP", triage.lire_zap(RAPPORT_ZAP), cle="k", appel=panne)
    assert "indisponible (URLError)" in texte


def test_aucune_alerte(triage):
    assert "rien à trier" in triage.synthese("pip-audit", [], cle="k", appel=None)


def test_main_toujours_zero(triage, tmp_path, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    resume = tmp_path / "resume.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(resume))
    rapport = tmp_path / "zap.json"
    rapport.write_text(json.dumps(RAPPORT_ZAP), encoding="utf-8")

    assert triage.main(["ai_triage.py", "zap", str(rapport)]) == 0
    assert "Tri des alertes ZAP par IA" in resume.read_text(encoding="utf-8")
    assert triage.main(["ai_triage.py", "zap", str(tmp_path / "absent.json")]) == 0
    assert triage.main(["ai_triage.py", "inconnu"]) == 0
