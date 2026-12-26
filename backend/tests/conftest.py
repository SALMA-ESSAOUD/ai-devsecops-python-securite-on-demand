from unittest.mock import patch

import pytest


@pytest.fixture(autouse=True)
def _emails_immediats():
    """Les e-mails partent dans un fil séparé : ici, on les envoie aussitôt."""
    from apps.auth import email

    with patch.object(email, "_envoyer_en_arriere_plan", email._envoyer):
        yield
