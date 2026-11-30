"""Outils de l'agent : description en JSON Schema + exécution contrôlée.
L'identifiant étudiant n'est JAMAIS un paramètre d'outil : il vient de la requête,
le modèle ne peut donc pas agir au nom d'un autre étudiant."""
import json
import sqlite3
from typing import Any, Optional

from pydantic import BaseModel, Field, StrictInt, ValidationError

from . import base, regles
from .contrat import Categorie

OUTILS_ECRITURE = {"prolonger_emprunt", "reserver_livre"}

SCHEMAS = {
    "chercher_livre": {
        "type": "function",
        "function": {
            "name": "chercher_livre",
            "description": (
                "Cherche des livres du catalogue. Passe UN SEUL mot-clé court (ex. 'python', "
                "'neurones', 'statistiques'), pas une phrase. La recherche est insensible aux "
                "accents et porte sur le titre, l'auteur et le thème. Renvoie au plus 5 livres "
                "avec leur identifiant."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "mot_cle": {"type": "string", "description": "Un seul mot-clé court", "minLength": 1, "maxLength": 50}
                },
                "required": ["mot_cle"],
            },
        },
    },
    "verifier_disponibilite": {
        "type": "function",
        "function": {
            "name": "verifier_disponibilite",
            "description": "Indique si un livre (par son identifiant) est disponible, sa date de retour prévue et s'il est réservé.",
            "parameters": {
                "type": "object",
                "properties": {"livre_id": {"type": "integer", "minimum": 1, "description": "Identifiant du livre"}},
                "required": ["livre_id"],
            },
        },
    },
    "consulter_horaires": {
        "type": "function",
        "function": {
            "name": "consulter_horaires",
            "description": "Renvoie les horaires d'ouverture de la bibliothèque universitaire.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    "prolonger_emprunt": {
        "type": "function",
        "function": {
            "name": "prolonger_emprunt",
            "description": (
                "Demande la prolongation (+14 jours) de l'emprunt d'un livre par l'étudiant connecté. "
                "À utiliser UNIQUEMENT si l'étudiant l'a demandé explicitement. Les règles de la "
                "bibliothèque sont vérifiées par le système, qui peut refuser."
            ),
            "parameters": {
                "type": "object",
                "properties": {"livre_id": {"type": "integer", "minimum": 1, "description": "Identifiant du livre"}},
                "required": ["livre_id"],
            },
        },
    },
    "reserver_livre": {
        "type": "function",
        "function": {
            "name": "reserver_livre",
            "description": (
                "Demande la réservation d'un livre actuellement emprunté par quelqu'un d'autre. "
                "À utiliser UNIQUEMENT si l'étudiant l'a demandé explicitement. Les règles sont "
                "vérifiées par le système, qui peut refuser."
            ),
            "parameters": {
                "type": "object",
                "properties": {"livre_id": {"type": "integer", "minimum": 1, "description": "Identifiant du livre"}},
                "required": ["livre_id"],
            },
        },
    },
}


def outils_autorises(categorie: Categorie, id_etudiant: Optional[str]) -> list[str]:
    """Liste blanche des outils proposés au modèle. Les outils d'écriture ne sont proposés
    que pour une demande d'action explicite ET si l'étudiant est identifié."""
    if categorie == Categorie.HORAIRES:
        return ["consulter_horaires"]
    if categorie == Categorie.RECHERCHE_LIVRE:
        return ["chercher_livre", "verifier_disponibilite"]
    if categorie == Categorie.PROLONGATION:
        return ["chercher_livre", "verifier_disponibilite"] + (["prolonger_emprunt"] if id_etudiant else [])
    if categorie == Categorie.RESERVATION:
        return ["chercher_livre", "verifier_disponibilite"] + (["reserver_livre"] if id_etudiant else [])
    return []  # réclamation, hors_sujet : aucun outil


class _ArgsChercher(BaseModel):
    mot_cle: str = Field(min_length=1, max_length=50)


class _ArgsLivre(BaseModel):
    livre_id: StrictInt = Field(ge=1, le=1_000_000)


def executer_outil(
    nom: str,
    arguments_json: str,
    autorises: list[str],
    conn: sqlite3.Connection,
    id_etudiant: Optional[str],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Exécute un appel d'outil demandé par le modèle. Renvoie (arguments, résultat).
    Toute anomalie (outil non proposé, JSON invalide, mauvais type) donne un résultat
    d'erreur renvoyé au modèle, jamais une exception."""
    try:
        arguments = json.loads(arguments_json or "{}")
        if not isinstance(arguments, dict):
            raise ValueError
    except (json.JSONDecodeError, ValueError):
        return {}, {"erreur": "arguments non conformes (JSON invalide)"}

    if nom not in autorises:
        return arguments, {"erreur": f"outil '{nom}' non autorisé pour cette demande"}

    try:
        if nom == "chercher_livre":
            mot = _ArgsChercher(**arguments).mot_cle
            livres = base.chercher_livres(conn, mot)
            if not livres and " " in mot.strip():
                # Le modèle a passé une phrase : on essaie chaque mot.
                for morceau in sorted(mot.split(), key=len, reverse=True):
                    if len(morceau) >= 3:
                        livres = base.chercher_livres(conn, morceau)
                        if livres:
                            break
            return arguments, {"livres": livres, "nombre": len(livres)}
        if nom == "consulter_horaires":
            return arguments, {"horaires": regles.HORAIRES}
        livre_id = _ArgsLivre(**arguments).livre_id
        if nom == "verifier_disponibilite":
            return arguments, regles.disponibilite(conn, livre_id, id_etudiant)
        if nom == "prolonger_emprunt":
            return arguments, regles.prolonger_emprunt(conn, id_etudiant, livre_id)
        if nom == "reserver_livre":
            return arguments, regles.reserver_livre(conn, id_etudiant, livre_id)
    except ValidationError as e:
        return arguments, {"erreur": f"arguments invalides : {e.errors()[0]['msg']}"}
    except sqlite3.Error:
        return arguments, {"erreur": "erreur de la base de données, action non effectuée"}
    return arguments, {"erreur": f"outil inconnu '{nom}'"}
