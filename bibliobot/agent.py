"""Agent à outils : boucle limitée à MAX_TOURS appels au modèle.
Le modèle choisit les outils ; le code vérifie chaque appel (liste blanche, arguments,
règles métier) et limite à UNE action d'écriture par demande."""
import json
import sqlite3
from dataclasses import dataclass, field
from typing import Optional

from .config import MAX_TOURS
from .llm import ErreurFournisseur
from .contrat import AppelOutil, Categorie
from .outils import OUTILS_ECRITURE, SCHEMAS, executer_outil, outils_autorises
from .prompts import prompt_agent


@dataclass
class ResultatAgent:
    reponse: str
    appels: list[AppelOutil] = field(default_factory=list)
    termine: bool = True          # False si MAX_TOURS atteint sans réponse finale
    action: Optional[dict] = None  # résultat de la règle métier si une écriture a été demandée


def executer_agent(client, message: str, categorie: Categorie, id_etudiant: Optional[str],
                   conn: sqlite3.Connection, modele: Optional[str] = None,
                   max_tours: int = MAX_TOURS) -> ResultatAgent:
    if categorie == Categorie.RECLAMATION:
        return ResultatAgent(
            reponse="Votre réclamation est bien enregistrée. Un bibliothécaire vous répondra sous 48 heures ouvrées."
        )

    autorises = outils_autorises(categorie, id_etudiant)
    schemas = [SCHEMAS[n] for n in autorises]
    messages = [
        {"role": "system", "content": prompt_agent(categorie.value, id_etudiant is not None)},
        {"role": "user", "content": message},
    ]
    resultat = ResultatAgent(reponse="")
    ecriture_faite = False

    for _ in range(max_tours):
        try:
            rep = client.completer(messages, outils=schemas, modele=modele)
        except ErreurFournisseur:
            if resultat.action is None:
                raise
            # L'action est déjà décidée et enregistrée : on renvoie le message de la règle.
            resultat.reponse = resultat.action["message"]
            return resultat
        if not rep.appels:
            texte = (rep.texte or "").strip() or "Je n'ai pas de réponse à proposer."
            # Une décision métier n'est jamais reformulée par le modèle : on renvoie le message de la règle.
            resultat.reponse = resultat.action["message"] if resultat.action else texte
            return resultat

        messages.append({
            "role": "assistant",
            "content": rep.texte or "",
            "tool_calls": [
                {"id": a.id, "type": "function", "function": {"name": a.nom, "arguments": a.arguments}}
                for a in rep.appels
            ],
        })
        for a in rep.appels:
            if a.nom in OUTILS_ECRITURE and ecriture_faite:
                arguments, sortie = {}, {"succes": False, "message": "Une seule action par demande : action ignorée."}
            else:
                arguments, sortie = executer_outil(a.nom, a.arguments, autorises, conn, id_etudiant)
                if a.nom in OUTILS_ECRITURE and a.nom in autorises and "succes" in sortie:
                    ecriture_faite = True
                    resultat.action = sortie
            resultat.appels.append(AppelOutil(nom=a.nom, arguments=arguments, resultat=sortie))
            messages.append({"role": "tool", "tool_call_id": a.id, "content": json.dumps(sortie, ensure_ascii=False)})

    resultat.termine = False
    resultat.reponse = (resultat.action["message"] if resultat.action
                        else "Je n'ai pas réussi à traiter votre demande. Un bibliothécaire va la reprendre.")
    return resultat
