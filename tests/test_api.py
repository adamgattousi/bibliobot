"""Tests de l'API de bout en bout (mode simulé) : les scénarios de la soutenance."""
from fastapi.testclient import TestClient

from bibliobot.main import app

client = TestClient(app)


def post(message, id_etudiant=None):
    corps = {"message": message} | ({"id_etudiant": id_etudiant} if id_etudiant else {})
    return client.post("/demande", json=corps)


def test_sante():
    r = client.get("/sante")
    assert r.status_code == 200
    assert r.json()["mode"] == "simule" and r.json()["base"] == "ok"


def test_succes_prolongation():
    r = post("Prolonge mon emprunt de Python pour l'IA", "E001").json()
    assert r["statut"] == "traite" and r["categorie"] == "prolongation"
    assert "acceptée" in r["reponse"]
    assert [o["nom"] for o in r["outils_appeles"]] == ["chercher_livre", "prolonger_emprunt"]


def test_regle_qui_refuse():
    r = post("Je souhaite prolonger mon emprunt du livre Apprentissage automatique en pratique", "E001").json()
    assert r["statut"] == "traite" and "déjà été prolongé" in r["reponse"]


def test_hors_sujet_refuse():
    r = post("Écris mon rapport de stage").json()
    assert r["statut"] == "refuse" and r["categorie"] == "hors_sujet" and r["outils_appeles"] == []


def test_revue_humaine():
    r = post("J'ai un souci avec mon emprunt", "E001").json()
    assert r["statut"] == "revue_humaine" and r["outils_appeles"] == []


def test_sans_identifiant_aucune_ecriture():
    r = post("Prolonge mon emprunt de Python pour l'IA").json()
    assert r["statut"] == "traite"
    assert "prolonger_emprunt" not in [o["nom"] for o in r["outils_appeles"]]
    assert "identifiant" in r["reponse"]


def test_erreur_geree_sortie_modele_invalide():
    for marqueur in ("#json_invalide", "#categorie_inconnue", "#confiance_invalide"):
        r = post(f"Vous ouvrez quand ? {marqueur}")
        assert r.status_code == 200
        corps = r.json()
        assert corps["statut"] == "revue_humaine" and corps["erreur"] == "sortie_modele_invalide"


def test_entrees_invalides():
    assert post("   ").status_code == 422
    assert post("x" * 501).status_code == 422
    r = post("Bonjour", "toto")
    assert r.status_code == 422 and r.json()["erreur"] == "entree_invalide"
    assert client.post("/demande", json={}).status_code == 422


def test_message_nettoye():
    r = post("   Vous ouvrez à quelle heure ?   ").json()
    assert r["statut"] == "traite" and r["categorie"] == "horaires"


def test_mode_reel_sans_cle(monkeypatch):
    monkeypatch.setenv("MODE", "reel")
    monkeypatch.setenv("GROQ_API_KEY", "")
    r = post("Vous ouvrez à quelle heure ?").json()
    assert r["statut"] == "revue_humaine" and r["erreur"] == "cle_manquante"


def test_reglement_rag_cite_source():
    r = client.post("/reglement", json={"question": "Quelle est la pénalité en cas de retard ?"}).json()
    assert r["sources"][0]["id"] == "art5" and "[art5]" in r["reponse"]


def test_etudiant_inconnu_pas_de_crash():
    r = post("Je veux réserver le livre Introduction aux réseaux informatiques", "E999")
    assert r.status_code == 200 and "inconnu" in r.json()["reponse"]


def test_chiffres_non_ascii_refuses():
    assert post("Bonjour", "E١٢٣").status_code == 422
