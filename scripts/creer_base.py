"""Crée (ou réinitialise) la base SQLite bibliobot.db avec les données de départ.
Usage : python scripts/creer_base.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bibliobot import base  # noqa: E402
from bibliobot.config import DATE_REFERENCE, lire_parametres  # noqa: E402

if __name__ == "__main__":
    chemin = lire_parametres().db_path
    conn = base.connecter(chemin)
    base.initialiser(conn)
    nb_livres = conn.execute("SELECT COUNT(*) FROM livres").fetchone()[0]
    nb_emprunts = conn.execute("SELECT COUNT(*) FROM emprunts WHERE rendu = 0").fetchone()[0]
    nb_resa = conn.execute("SELECT COUNT(*) FROM reservations WHERE active = 1").fetchone()[0]
    nb_etu = conn.execute("SELECT COUNT(*) FROM etudiants").fetchone()[0]
    conn.close()
    print(f"Base créée : {chemin}")
    print(f"  {nb_livres} livres, {nb_etu} étudiants, {nb_emprunts} emprunts en cours, {nb_resa} réservations")
    print(f"  Date de référence des emprunts : {DATE_REFERENCE.isoformat()}")
