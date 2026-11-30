"""Paramètres du projet, lus dans le fichier .env (jamais de clé dans le code)."""
import os
from dataclasses import dataclass
from datetime import date

from dotenv import load_dotenv

load_dotenv()

# Nombre maximal de tours de la boucle de l'agent (un tour = un appel au modèle).
MAX_TOURS = 5

# Date de référence FIXE pour les emprunts : les mesures sont reproductibles
# le jour de la soutenance (on n'utilise jamais date.today()).
DATE_REFERENCE = date(2026, 3, 2)

# Règles métier chiffrées
DUREE_PRET_JOURS = 21
DUREE_PROLONGATION_JOURS = 14
MAX_PROLONGATIONS = 1

MODELE_PAR_DEFAUT = "llama-3.3-70b-versatile"
MODELE_SECONDAIRE = "llama-3.1-8b-instant"

MODES_VALIDES = ("simule", "reel")


@dataclass(frozen=True)
class Parametres:
    mode: str
    seuil: float
    modele: str
    groq_api_key: str
    db_path: str


def lire_parametres() -> Parametres:
    """Relit l'environnement à chaque appel (les scripts peuvent forcer --mode)."""
    mode = os.getenv("MODE", "simule").strip().lower()
    if mode not in MODES_VALIDES:
        raise ValueError(f"MODE invalide : '{mode}' (valeurs possibles : simule, reel)")
    try:
        seuil = float(os.getenv("SEUIL", "0.70"))
    except ValueError:
        raise ValueError("SEUIL doit être un nombre entre 0 et 1")
    if not 0.0 <= seuil <= 1.0:
        raise ValueError("SEUIL doit être compris entre 0 et 1")
    return Parametres(
        mode=mode,
        seuil=seuil,
        modele=os.getenv("MODELE", MODELE_PAR_DEFAUT).strip() or MODELE_PAR_DEFAUT,
        groq_api_key=os.getenv("GROQ_API_KEY", "").strip(),
        db_path=os.getenv("DB_PATH", "bibliobot.db").strip() or "bibliobot.db",
    )
