"""
Client Hyperswitch : aucune redirection suivie (ASVS 5.0 V15.3.2).

Une réponse 3xx de l'API (ou d'un intermédiaire compromis) ne doit pas
emmener la clé API vers une autre adresse : le client ne suit pas la
redirection et la traite comme un échec.
"""
from unittest.mock import MagicMock, patch

import pytest

from apps.payments import hyperswitch_client
from apps.payments.hyperswitch_client import HyperswitchError


@pytest.fixture(autouse=True)
def cle_api(settings):
    settings.HYPERSWITCH_API_KEY = "snd_cle_de_test"
    settings.HYPERSWITCH_BASE_URL = "http://hyperswitch-server:8080"


def _reponse(status, corps=None, location=None):
    rep = MagicMock(status_code=status)
    rep.json.return_value = corps or {}
    rep.headers = {"Location": location} if location else {}
    return rep


def test_appels_sans_suivre_les_redirections():
    with patch.object(hyperswitch_client.requests, "request") as appel:
        appel.return_value = _reponse(200, {"payment_id": "pay_1"})
        hyperswitch_client.lire_paiement("pay_1")
    assert appel.call_args.kwargs["allow_redirects"] is False


def test_redirection_traitee_comme_un_echec():
    with patch.object(hyperswitch_client.requests, "request") as appel:
        appel.return_value = _reponse(302, location="https://pirate.example/vol")
        with pytest.raises(HyperswitchError):
            hyperswitch_client.lire_paiement("pay_1")
    # Un seul appel : la clé n'est jamais renvoyée vers l'adresse de redirection.
    assert appel.call_count == 1
