"""La documentation OpenAPI n'est routée qu'en développement (revue P2, L8)."""

import importlib

import pytest
from django.test import Client
from django.urls import clear_url_caches

import config.urls

pytestmark = pytest.mark.django_db


def _recharger_urls():
    importlib.reload(config.urls)
    clear_url_caches()


@pytest.fixture
def urls_rechargees():
    yield
    _recharger_urls()


@pytest.mark.parametrize(
    "url", ["/api/schema/", "/api/schema/swagger-ui/", "/api/schema/redoc/"]
)
def test_docs_absentes_hors_debug(settings, urls_rechargees, url):
    settings.DEBUG = False
    settings.API_DOCS_PUBLIQUES = False
    _recharger_urls()
    assert Client().get(url).status_code == 404


def test_docs_presentes_en_debug(settings, urls_rechargees):
    settings.DEBUG = True
    _recharger_urls()
    assert Client().get("/api/schema/").status_code == 200


def test_docs_activables_explicitement(settings, urls_rechargees):
    settings.DEBUG = False
    settings.API_DOCS_PUBLIQUES = True
    _recharger_urls()
    assert Client().get("/api/schema/").status_code == 200
