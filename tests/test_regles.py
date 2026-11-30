"""Règles métier : chaque refus, dans l'ordre imposé, et les cas acceptés."""
from bibliobot import regles


def test_prolongation_acceptee(conn):
    r = regles.prolonger_emprunt(conn, "E001", 1)
    assert r["succes"] and r["nouvelle_echeance"] == "2026-03-23"
    # La base a bien été modifiée : une 2e prolongation est refusée.
    assert regles.prolonger_emprunt(conn, "E001", 1)["code"] == "deja_prolonge"


def test_prolongation_livre_inconnu(conn):
    assert regles.prolonger_emprunt(conn, "E001", 999)["code"] == "livre_inconnu"


def test_prolongation_pas_d_emprunt(conn):
    assert regles.prolonger_emprunt(conn, "E003", 1)["code"] == "pas_d_emprunt"   # emprunté par E001
    assert regles.prolonger_emprunt(conn, "E001", 5)["code"] == "pas_d_emprunt"   # disponible


def test_prolongation_deja_prolonge(conn):
    assert regles.prolonger_emprunt(conn, "E001", 2)["code"] == "deja_prolonge"


def test_prolongation_en_retard(conn):
    assert regles.prolonger_emprunt(conn, "E002", 3)["code"] == "en_retard"


def test_prolongation_reserve_par_autre(conn):
    assert regles.prolonger_emprunt(conn, "E002", 4)["code"] == "reserve_par_autre"


def test_reservation_acceptee(conn):
    r = regles.reserver_livre(conn, "E001", 7)
    assert r["succes"]
    assert regles.reserver_livre(conn, "E002", 7)["code"] == "deja_reserve"


def test_reservation_refus_dans_l_ordre(conn):
    assert regles.reserver_livre(conn, "E001", 999)["code"] == "livre_inconnu"
    assert regles.reserver_livre(conn, "E001", 5)["code"] == "disponible"
    assert regles.reserver_livre(conn, "E001", 1)["code"] == "deja_emprunteur"
    assert regles.reserver_livre(conn, "E003", 11)["code"] == "deja_reserve"


def test_messages_en_francais_avec_raison(conn):
    r = regles.prolonger_emprunt(conn, "E002", 3)
    assert r["message"].startswith("Prolongation refusée") and "retard" in r["message"]


def test_etudiant_inconnu(conn):
    assert regles.reserver_livre(conn, "E999", 7)["code"] == "etudiant_inconnu"
    assert regles.prolonger_emprunt(conn, "E999", 1)["code"] == "etudiant_inconnu"


def test_deja_reserve_par_soi_meme(conn):
    assert "par vous" in regles.reserver_livre(conn, "E001", 11)["message"]
