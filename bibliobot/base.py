"""Base SQLite réelle : schéma, données de départ et requêtes (toujours paramétrées)."""
import sqlite3
from typing import Optional

from .texte import normaliser

SCHEMA = """
CREATE TABLE IF NOT EXISTS etudiants (
    id   TEXT PRIMARY KEY,
    nom  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS livres (
    id         INTEGER PRIMARY KEY,
    titre      TEXT NOT NULL,
    auteur     TEXT NOT NULL,
    theme      TEXT NOT NULL,
    recherche  TEXT NOT NULL          -- titre + auteur + thème, sans accents
);
CREATE TABLE IF NOT EXISTS emprunts (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    livre_id          INTEGER NOT NULL REFERENCES livres(id),
    etudiant_id       TEXT NOT NULL REFERENCES etudiants(id),
    date_emprunt      TEXT NOT NULL,  -- format AAAA-MM-JJ
    date_echeance     TEXT NOT NULL,
    nb_prolongations  INTEGER NOT NULL DEFAULT 0,
    rendu             INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS reservations (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    livre_id          INTEGER NOT NULL REFERENCES livres(id),
    etudiant_id       TEXT NOT NULL REFERENCES etudiants(id),
    date_reservation  TEXT NOT NULL,
    active            INTEGER NOT NULL DEFAULT 1
);
"""

ETUDIANTS = [
    ("E001", "Amine Ben Salah"),
    ("E002", "Lina Chaabane"),
    ("E003", "Youssef Karray"),
]

# (id, titre, auteur, thème) - un exemplaire par livre
LIVRES = [
    (1, "Python pour l'IA", "Sarah Ben Ali", "programmation intelligence artificielle"),
    (2, "Apprentissage automatique en pratique", "Karim Haddad", "machine learning"),
    (3, "Bases de données relationnelles", "Claire Dubois", "bases de données SQL"),
    (4, "Réseaux de neurones profonds", "Yann Morel", "intelligence artificielle deep learning"),
    (5, "Statistiques pour la data science", "Amira Trabelsi", "statistiques"),
    (6, "Algorithmique et structures de données", "Thomas Leroy", "algorithmique"),
    (7, "Introduction aux réseaux informatiques", "Nadia Jlassi", "réseaux télécommunications"),
    (8, "Vision par ordinateur", "Mehdi Gharbi", "intelligence artificielle image"),
    (9, "Le traitement automatique du langage", "Sophie Laurent", "intelligence artificielle NLP"),
    (10, "Sécurité des systèmes d'information", "Ali Mansour", "cybersécurité"),
    (11, "Développement web avec FastAPI", "Julie Martin", "programmation web"),
    (12, "Mathématiques pour l'ingénieur", "Hichem Saidi", "mathématiques"),
]

# Date de référence : 2026-03-02. Chaque ligne crée un scénario de test.
# (livre_id, etudiant_id, date_emprunt, date_echeance, nb_prolongations)
EMPRUNTS = [
    (1, "E001", "2026-02-16", "2026-03-09", 0),   # prolongeable
    (2, "E001", "2026-01-26", "2026-03-02", 1),   # déjà prolongé une fois
    (3, "E002", "2026-01-20", "2026-02-10", 0),   # en retard
    (4, "E002", "2026-02-20", "2026-03-13", 0),   # réservé par E003
    (7, "E003", "2026-02-23", "2026-03-16", 0),   # emprunté, non réservé
    (9, "E003", "2026-02-25", "2026-03-18", 0),   # emprunté, non réservé
    (11, "E002", "2026-02-18", "2026-03-11", 0),  # emprunté, déjà réservé par E001
]
# (livre_id, etudiant_id, date_reservation)
RESERVATIONS = [
    (4, "E003", "2026-02-27"),
    (11, "E001", "2026-02-26"),
]
# Livres disponibles : 5, 6, 8, 10, 12


def connecter(chemin: str) -> sqlite3.Connection:
    conn = sqlite3.connect(chemin)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def initialiser(conn: sqlite3.Connection) -> None:
    """Supprime puis recrée toutes les tables avec les données de départ."""
    conn.executescript(
        "DROP TABLE IF EXISTS reservations; DROP TABLE IF EXISTS emprunts;"
        "DROP TABLE IF EXISTS livres; DROP TABLE IF EXISTS etudiants;"
    )
    conn.executescript(SCHEMA)
    conn.executemany("INSERT INTO etudiants (id, nom) VALUES (?, ?)", ETUDIANTS)
    conn.executemany(
        "INSERT INTO livres (id, titre, auteur, theme, recherche) VALUES (?, ?, ?, ?, ?)",
        [(i, t, a, th, normaliser(f"{t} {a} {th}")) for i, t, a, th in LIVRES],
    )
    conn.executemany(
        "INSERT INTO emprunts (livre_id, etudiant_id, date_emprunt, date_echeance, nb_prolongations)"
        " VALUES (?, ?, ?, ?, ?)",
        EMPRUNTS,
    )
    conn.executemany(
        "INSERT INTO reservations (livre_id, etudiant_id, date_reservation) VALUES (?, ?, ?)",
        RESERVATIONS,
    )
    conn.commit()


def connexion_memoire() -> sqlite3.Connection:
    """Base neuve en mémoire : utilisée par les tests et les mesures (une par exemple)."""
    conn = connecter(":memory:")
    initialiser(conn)
    return conn


def base_prete(conn: sqlite3.Connection) -> bool:
    try:
        conn.execute("SELECT COUNT(*) FROM livres").fetchone()
        return True
    except sqlite3.Error:
        return False


# ---------- Requêtes (lecture) ----------

def chercher_livres(conn: sqlite3.Connection, mot_cle: str, limite: int = 5) -> list[dict]:
    mot = normaliser(mot_cle)
    if not mot:
        return []
    mot = mot.replace("\\", "\\\\").replace("_", "\\_")  # « _ » est un joker de LIKE
    motif = f"%{mot}%"
    lignes = conn.execute(
        "SELECT id, titre, auteur, theme FROM livres WHERE recherche LIKE ? ESCAPE '\\' ORDER BY id LIMIT ?",
        (motif, limite),
    ).fetchall()
    return [dict(l) for l in lignes]


def livre_par_id(conn: sqlite3.Connection, livre_id: int) -> Optional[dict]:
    ligne = conn.execute(
        "SELECT id, titre, auteur, theme FROM livres WHERE id = ?", (livre_id,)
    ).fetchone()
    return dict(ligne) if ligne else None


def etudiant_existe(conn: sqlite3.Connection, etudiant_id: str) -> bool:
    return conn.execute("SELECT 1 FROM etudiants WHERE id = ?", (etudiant_id,)).fetchone() is not None


def emprunt_en_cours(conn: sqlite3.Connection, livre_id: int) -> Optional[dict]:
    ligne = conn.execute(
        "SELECT * FROM emprunts WHERE livre_id = ? AND rendu = 0", (livre_id,)
    ).fetchone()
    return dict(ligne) if ligne else None


def reservation_active(conn: sqlite3.Connection, livre_id: int) -> Optional[dict]:
    ligne = conn.execute(
        "SELECT * FROM reservations WHERE livre_id = ? AND active = 1", (livre_id,)
    ).fetchone()
    return dict(ligne) if ligne else None


# ---------- Écritures (appelées UNIQUEMENT par regles.py, après vérification) ----------

def enregistrer_prolongation(conn: sqlite3.Connection, emprunt_id: int, nouvelle_echeance: str) -> None:
    conn.execute(
        "UPDATE emprunts SET date_echeance = ?, nb_prolongations = nb_prolongations + 1 WHERE id = ?",
        (nouvelle_echeance, emprunt_id),
    )
    conn.commit()


def enregistrer_reservation(conn: sqlite3.Connection, livre_id: int, etudiant_id: str, date_jour: str) -> None:
    conn.execute(
        "INSERT INTO reservations (livre_id, etudiant_id, date_reservation) VALUES (?, ?, ?)",
        (livre_id, etudiant_id, date_jour),
    )
    conn.commit()
