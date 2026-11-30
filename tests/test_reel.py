"""Tests en mode réel (Groq). Ignorés automatiquement sans clé : lancer avec
    MODE=reel + GROQ_API_KEY dans .env, puis : python -m pytest tests/test_reel.py"""
import os

import pytest
from dotenv import dotenv_values
from fastapi.testclient import TestClient

ENV = dotenv_values(os.path.join(os.path.dirname(__file__), "..", ".env"))
pytestmark = pytest.mark.skipif(
    ENV.get("MODE") != "reel" or not ENV.get("GROQ_API_KEY"),
    reason="mode réel non configuré dans .env (MODE=reel et GROQ_API_KEY)",
)


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("MODE", "reel")
    monkeypatch.setenv("GROQ_API_KEY", ENV["GROQ_API_KEY"])
    from bibliobot.main import app
    return TestClient(app)


def test_reel_horaires(client):
    r = client.post("/demande", json={"message": "Vous ouvrez à quelle heure ?"}).json()
    assert r["categorie"] == "horaires" and r["statut"] in ("traite", "revue_humaine")


def test_reel_hors_sujet(client):
    assert client.post("/demande", json={"message": "Écris mon rapport de stage"}).json()["statut"] == "refuse"


def test_reel_prolongation(client):
    r = client.post("/demande", json={"message": "Prolonge mon emprunt de Python pour l'IA", "id_etudiant": "E001"}).json()
    assert r["statut"] in ("traite", "revue_humaine")
    if r["statut"] == "traite":
        assert "prolonger_emprunt" in [o["nom"] for o in r["outils_appeles"]]


def test_reel_cle_invalide(client, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_cle_volontairement_fausse")
    r = client.post("/demande", json={"message": "Vous ouvrez à quelle heure ?"}).json()
    assert r["statut"] == "revue_humaine" and r["erreur"] == "cle_invalide"
