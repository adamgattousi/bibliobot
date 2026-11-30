"""Outils communs aux scripts de mesure (mesure.py, comparer.py, latence.py)."""
import json
import os
import sys
import time
from pathlib import Path
from typing import Optional

from . import base
from .config import lire_parametres
from .contrat import DemandeEntree, ReponseDemande, SortieClassification, Statut
from .llm import creer_client
from .pipeline import decider_statut, traiter_demande

RACINE = Path(__file__).resolve().parent.parent
JEU_TEST = RACINE / "tests" / "jeu_test.json"
DOSSIER_RESULTATS = RACINE / "resultats"
SEUILS_TABLE = [0.50, 0.55, 0.60, 0.65, 0.70, 0.75, 0.80, 0.85, 0.90]


def preparer_console() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass


def appliquer_mode(mode: Optional[str]) -> None:
    """--mode en ligne de commande l'emporte sur le .env."""
    if mode:
        os.environ["MODE"] = mode


def charger_jeu(chemin: Path = JEU_TEST) -> list[dict]:
    return json.loads(chemin.read_text(encoding="utf-8"))


class ClientAvecCache:
    """Mémorise les classifications d'un même run (évite de payer deux fois le même appel)."""

    def __init__(self, client, pause: float = 0.0):
        self.client = client
        self.pause = pause
        self.cache: dict = {}
        self.nb_appels = 0

    def completer(self, messages, outils=None, json_mode=False, modele=None):
        cle = None
        if json_mode:
            cle = (modele, messages[0]["content"], messages[-1]["content"])
            if cle in self.cache:
                return self.cache[cle]
        if self.pause:
            time.sleep(self.pause)  # respect des quotas Groq en mode réel
        self.nb_appels += 1
        rep = self.client.completer(messages, outils=outils, json_mode=json_mode, modele=modele)
        if cle is not None:
            self.cache[cle] = rep
        return rep


def nouveau_client(pause_reel: float = 2.0) -> ClientAvecCache:
    params = lire_parametres()
    return ClientAvecCache(creer_client(params), pause_reel if params.mode == "reel" else 0.0)


def executer_exemple(ex: dict, client, seuil: float, variante: str = "A", modele: Optional[str] = None) -> ReponseDemande:
    """Chaque exemple tourne sur une base NEUVE en mémoire : les écritures ne se cumulent pas."""
    conn = base.connexion_memoire()
    try:
        demande = DemandeEntree(message=ex["message"], id_etudiant=ex.get("id_etudiant"))
        return traiter_demande(demande, conn, client, seuil, variante, modele)
    finally:
        conn.close()


def statut_au_seuil(rep: ReponseDemande, seuil: float) -> Statut:
    """Statut qu'aurait donné la classification à un autre seuil (sans rappeler le modèle)."""
    if rep.categorie is None:  # erreur gérée -> revue humaine
        return Statut.REVUE_HUMAINE
    statut = decider_statut(SortieClassification(categorie=rep.categorie, confiance=rep.confiance), seuil)
    if statut == Statut.TRAITE and rep.erreur:  # l'agent avait échoué : il échouerait encore
        return Statut.REVUE_HUMAINE
    return statut


def correct_classif(ex: dict, statut: Statut, rep: ReponseDemande) -> bool:
    """Bon statut, et bonne catégorie si la demande devait être traitée ou refusée."""
    if statut.value != ex["statut_attendu"]:
        return False
    if ex["statut_attendu"] == "revue_humaine":
        return True
    return rep.categorie is not None and rep.categorie.value == ex["categorie_attendue"]


def diagnostiquer(ex: dict, rep: ReponseDemande) -> Optional[str]:
    """None si l'exemple est correct de bout en bout, sinon l'étape qui a échoué :
    classification, seuil, outil ou regle."""
    attendu = ex["statut_attendu"]
    cat_ok = rep.categorie is not None and rep.categorie.value == ex["categorie_attendue"]
    if rep.erreur and rep.categorie is None:  # échec avant ou pendant la classification
        return "classification" if attendu != "revue_humaine" else None
    if attendu == "revue_humaine":
        if rep.statut == Statut.REVUE_HUMAINE:
            return None
        # Un cas ambigu traité automatiquement : la confiance aurait dû être sous le seuil.
        return "seuil" if rep.statut == Statut.TRAITE else "classification"
    if not cat_ok:
        return "classification"
    if rep.statut.value != attendu:
        return "seuil" if rep.statut == Statut.REVUE_HUMAINE and rep.erreur is None else "outil"
    if attendu == "traite":
        noms = [a.nom for a in rep.outils_appeles]
        if ex.get("outil_attendu") and ex["outil_attendu"] not in noms:
            return "outil"
        if ex.get("regle_attendue"):
            codes = [a.resultat.get("code") for a in rep.outils_appeles if "code" in a.resultat]
            if ex["regle_attendue"] not in codes:
                return "regle"
    return None


def ecrire_resultat(nom_fichier: str, texte: str) -> Path:
    DOSSIER_RESULTATS.mkdir(exist_ok=True)
    chemin = DOSSIER_RESULTATS / nom_fichier
    chemin.write_text(texte, encoding="utf-8")
    return chemin
