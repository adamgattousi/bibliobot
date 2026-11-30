"""Bonus RAG : réponse à partir du règlement, avec citation de la source.
Recherche simple par mots-clés (pas de base vectorielle) : score = nombre de racines communes."""
import re
from dataclasses import dataclass
from pathlib import Path

from .llm import ErreurFournisseur
from .prompts import PROMPT_REGLEMENT
from .texte import MOTS_OUTILS, mots_significatifs

CHEMIN_REGLEMENT = Path(__file__).resolve().parent.parent / "data" / "reglement_bibliotheque.md"
TAILLE_RACINE = 5  # « emprunter », « emprunts » -> « empru »


@dataclass
class Passage:
    id: str
    titre: str
    texte: str


def charger_passages(chemin: Path = CHEMIN_REGLEMENT) -> list[Passage]:
    contenu = chemin.read_text(encoding="utf-8")
    passages = []
    for bloc in re.split(r"^## ", contenu, flags=re.MULTILINE)[1:]:
        entete, _, corps = bloc.partition("\n")
        ident, _, titre = entete.partition(" - ")
        passages.append(Passage(ident.strip(), titre.strip(), corps.strip()))
    return passages


def _racines(texte: str) -> set[str]:
    return {m[:TAILLE_RACINE] for m in mots_significatifs(texte, 3, MOTS_OUTILS)}


def rechercher(question: str, k: int = 3, passages: list[Passage] | None = None) -> list[tuple[Passage, int]]:
    passages = passages if passages is not None else charger_passages()
    q = _racines(question)
    notes = [(p, len(q & _racines(p.titre + " " + p.texte))) for p in passages]
    notes = [n for n in notes if n[1] > 0]
    notes.sort(key=lambda n: n[1], reverse=True)  # tri stable : à égalité, ordre du document
    return notes[:k]


def repondre(question: str, client, mode: str, k: int = 3) -> dict:
    trouves = rechercher(question, k)
    sources = [{"id": p.id, "titre": p.titre, "score": s} for p, s in trouves]
    if not trouves:
        return {"reponse": "Je ne sais pas : le règlement ne contient pas d'information sur ce point.", "sources": []}
    meilleur = trouves[0][0]
    if mode != "reel":
        premiere_phrase = re.split(r"(?<=\.)\s", meilleur.texte)[0]
        return {"reponse": f"{premiere_phrase} [{meilleur.id}]", "sources": sources}
    extraits = "\n\n".join(f"[{p.id}] {p.titre}\n{p.texte}" for p, _ in trouves)
    messages = [
        {"role": "system", "content": PROMPT_REGLEMENT},
        {"role": "user", "content": f"Extraits du règlement :\n{extraits}\n\nQuestion : {question}"},
    ]
    try:
        texte = (client.completer(messages).texte or "").strip()
    except ErreurFournisseur as e:
        return {"reponse": f"{meilleur.texte} [{meilleur.id}]", "sources": sources, "erreur": e.code}
    if "ne sais pas" in texte.lower():
        return {"reponse": texte, "sources": []}  # pas de fausse citation
    if not any(f"[{p.id}]" in texte for p, _ in trouves):
        texte += f" [{meilleur.id}]"  # on garantit la citation de la source
    return {"reponse": texte, "sources": sources}
