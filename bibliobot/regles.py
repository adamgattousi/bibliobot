"""Règles métier écrites en code. C'est ICI que la décision est prise, jamais par le modèle.
Le modèle peut seulement DEMANDER une action ; ces fonctions vérifient tout avant d'écrire."""
import sqlite3
from datetime import date, timedelta

from . import base
from .config import DATE_REFERENCE, DUREE_PROLONGATION_JOURS, MAX_PROLONGATIONS

HORAIRES = {
    "lundi-vendredi": "8h30 - 18h00",
    "samedi": "9h00 - 13h00",
    "dimanche": "fermé",
}


def _refus(code: str, message: str) -> dict:
    return {"succes": False, "code": code, "message": message}


def prolonger_emprunt(conn: sqlite3.Connection, etudiant_id: str, livre_id: int) -> dict:
    """Prolongation refusée si (dans cet ordre) : livre inconnu, pas d'emprunt de cet étudiant,
    déjà prolongé une fois, emprunt en retard, livre réservé par un autre étudiant."""
    if not base.etudiant_existe(conn, etudiant_id):
        return _refus("etudiant_inconnu", f"Prolongation refusée : l'identifiant étudiant {etudiant_id} est inconnu.")
    livre = base.livre_par_id(conn, livre_id)
    if livre is None:
        return _refus("livre_inconnu", f"Prolongation refusée : aucun livre n'a l'identifiant {livre_id}.")
    titre = livre["titre"]

    emprunt = base.emprunt_en_cours(conn, livre_id)
    if emprunt is None or emprunt["etudiant_id"] != etudiant_id:
        return _refus("pas_d_emprunt", f"Prolongation refusée : vous n'avez pas d'emprunt en cours pour « {titre} ».")

    if emprunt["nb_prolongations"] >= MAX_PROLONGATIONS:
        return _refus("deja_prolonge", f"Prolongation refusée : l'emprunt de « {titre} » a déjà été prolongé une fois (maximum 1 prolongation).")

    echeance = date.fromisoformat(emprunt["date_echeance"])
    if echeance < DATE_REFERENCE:
        return _refus("en_retard", f"Prolongation refusée : l'emprunt de « {titre} » est en retard (échéance dépassée le {echeance.isoformat()}). Merci de rendre le livre.")

    reservation = base.reservation_active(conn, livre_id)
    if reservation is not None and reservation["etudiant_id"] != etudiant_id:
        return _refus("reserve_par_autre", f"Prolongation refusée : « {titre} » est réservé par un autre étudiant.")

    nouvelle = (echeance + timedelta(days=DUREE_PROLONGATION_JOURS)).isoformat()
    base.enregistrer_prolongation(conn, emprunt["id"], nouvelle)
    return {
        "succes": True,
        "code": "prolongation_acceptee",
        "message": f"Prolongation acceptée : « {titre} » est à rendre le {nouvelle} (+{DUREE_PROLONGATION_JOURS} jours).",
        "nouvelle_echeance": nouvelle,
    }


def reserver_livre(conn: sqlite3.Connection, etudiant_id: str, livre_id: int) -> dict:
    """Réservation refusée si (dans cet ordre) : livre inconnu, livre disponible (l'emprunter
    directement), l'étudiant détient déjà l'emprunt, livre déjà réservé."""
    if not base.etudiant_existe(conn, etudiant_id):
        return _refus("etudiant_inconnu", f"Réservation refusée : l'identifiant étudiant {etudiant_id} est inconnu.")
    livre = base.livre_par_id(conn, livre_id)
    if livre is None:
        return _refus("livre_inconnu", f"Réservation refusée : aucun livre n'a l'identifiant {livre_id}.")
    titre = livre["titre"]

    emprunt = base.emprunt_en_cours(conn, livre_id)
    if emprunt is None:
        return _refus("disponible", f"Réservation inutile : « {titre} » est disponible, vous pouvez l'emprunter directement à l'accueil.")

    if emprunt["etudiant_id"] == etudiant_id:
        return _refus("deja_emprunteur", f"Réservation refusée : vous avez déjà « {titre} » en emprunt.")

    reservation = base.reservation_active(conn, livre_id)
    if reservation is not None:
        qui = "par vous" if reservation["etudiant_id"] == etudiant_id else "par un autre étudiant"
        return _refus("deja_reserve", f"Réservation refusée : « {titre} » est déjà réservé {qui}.")

    base.enregistrer_reservation(conn, livre_id, etudiant_id, DATE_REFERENCE.isoformat())
    return {
        "succes": True,
        "code": "reservation_acceptee",
        "message": f"Réservation acceptée : « {titre} » vous sera mis de côté à son retour (retour prévu le {emprunt['date_echeance']}).",
    }


def disponibilite(conn: sqlite3.Connection, livre_id: int, etudiant_id: str | None) -> dict:
    livre = base.livre_par_id(conn, livre_id)
    if livre is None:
        return {"erreur": f"aucun livre n'a l'identifiant {livre_id}"}
    emprunt = base.emprunt_en_cours(conn, livre_id)
    reservation = base.reservation_active(conn, livre_id)
    return {
        "livre_id": livre_id,
        "titre": livre["titre"],
        "disponible": emprunt is None,
        "date_retour_prevue": emprunt["date_echeance"] if emprunt else None,
        "reserve": reservation is not None,
        "emprunte_par_vous": bool(emprunt and etudiant_id and emprunt["etudiant_id"] == etudiant_id),
    }
