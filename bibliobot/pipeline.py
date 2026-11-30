"""Pipeline de POST /demande :
entrée validée -> classification -> hors_sujet = refusé -> confiance < SEUIL = revue humaine
-> sinon l'agent répond avec ses outils."""
import sqlite3
from typing import Optional

from .agent import executer_agent
from .classifieur import ErreurSortieModele, classifier
from .contrat import Categorie, DemandeEntree, ReponseDemande, SortieClassification, Statut
from .llm import ErreurFournisseur

MSG_REFUS = ("Je suis l'assistant de la bibliothèque : je peux chercher un livre, prolonger un emprunt, "
             "réserver un livre, donner les horaires ou enregistrer une réclamation. Je ne peux pas traiter cette demande.")
MSG_REVUE = "Je ne suis pas certain d'avoir compris votre demande. Elle est transmise à un bibliothécaire qui vous répondra."
MSG_ERREUR = "Je n'ai pas pu analyser votre demande de façon fiable. Elle est transmise à un bibliothécaire."


def decider_statut(sortie: SortieClassification, seuil: float) -> Statut:
    """Décision prise par le CODE à partir de la classification (utilisée aussi par mesure.py)."""
    if sortie.categorie == Categorie.HORS_SUJET:
        return Statut.REFUSE
    if sortie.confiance < seuil:
        return Statut.REVUE_HUMAINE
    return Statut.TRAITE


def _erreur(code: str, detail: str) -> ReponseDemande:
    return ReponseDemande(statut=Statut.REVUE_HUMAINE, categorie=None, confiance=0.0,
                          reponse=MSG_ERREUR, raison=f"erreur gérée : {detail}", erreur=code)


def traiter_demande(demande: DemandeEntree, conn: sqlite3.Connection, client, seuil: float,
                    variante_prompt: str = "A", modele: Optional[str] = None) -> ReponseDemande:
    try:
        sortie = classifier(client, demande.message, variante_prompt, modele)
    except ErreurSortieModele as e:
        return _erreur("sortie_modele_invalide", f"sortie du modèle invalide ({e})")
    except ErreurFournisseur as e:
        return _erreur(e.code, f"fournisseur du modèle : {e.detail}")

    statut = decider_statut(sortie, seuil)
    base_rep = dict(categorie=sortie.categorie, confiance=sortie.confiance)
    if statut == Statut.REFUSE:
        return ReponseDemande(statut=statut, reponse=MSG_REFUS,
                              raison="demande hors du périmètre de la bibliothèque (hors_sujet)", **base_rep)
    if statut == Statut.REVUE_HUMAINE:
        return ReponseDemande(statut=statut, reponse=MSG_REVUE,
                              raison=f"confiance {sortie.confiance:.2f} inférieure au seuil {seuil:.2f}", **base_rep)

    try:
        res = executer_agent(client, demande.message, sortie.categorie, demande.id_etudiant, conn, modele)
    except ErreurFournisseur as e:
        r = _erreur(e.code, f"fournisseur du modèle pendant l'agent : {e.detail}")
        r.categorie, r.confiance = sortie.categorie, sortie.confiance
        return r

    if not res.termine and res.action is None:
        return ReponseDemande(statut=Statut.REVUE_HUMAINE, reponse=res.reponse, outils_appeles=res.appels,
                              raison="nombre maximal de tours de l'agent atteint (MAX_TOURS)",
                              erreur="max_tours", **base_rep)
    raison = f"catégorie {sortie.categorie.value} (confiance {sortie.confiance:.2f} ≥ seuil {seuil:.2f})"
    if res.action is not None:
        raison += f" ; règle métier : {res.action.get('code')}"
    elif sortie.categorie in (Categorie.PROLONGATION, Categorie.RESERVATION) and not demande.id_etudiant:
        raison += " ; identifiant étudiant absent : aucune action effectuée"
    return ReponseDemande(statut=Statut.TRAITE, reponse=res.reponse, raison=raison,
                          outils_appeles=res.appels, **base_rep)
