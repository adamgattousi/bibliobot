"""Bonus RAG : mesure du Recall@k de la recherche dans le règlement (tests/jeu_rag.json).
Recall@k = part des questions dont le bon article est dans les k premiers passages.
La recherche est déterministe (mots-clés) : le résultat est le même dans les deux modes.

Usage : python mesure_rag.py
Sortie : affichage + resultats/mesure_rag.txt"""
import json

from bibliobot.evaluation import RACINE, ecrire_resultat, preparer_console
from bibliobot.rag import charger_passages, rechercher

K_LISTE = (1, 3)


def main() -> None:
    preparer_console()
    jeu = json.loads((RACINE / "tests" / "jeu_rag.json").read_text(encoding="utf-8"))
    passages = charger_passages()
    lignes = [f"MESURE RAG - {len(jeu)} questions annotées, {len(passages)} passages (articles du règlement)", ""]
    rangs = []
    for q in jeu:
        trouves = [p.id for p, _ in rechercher(q["question"], k=len(passages), passages=passages)]
        rang = trouves.index(q["passage_attendu"]) + 1 if q["passage_attendu"] in trouves else None
        rangs.append(rang)
        lignes.append(f"  {'OK ' if rang == 1 else ('~  ' if rang and rang <= 3 else 'ERR')} rang={rang or '-'}  "
                      f"attendu={q['passage_attendu']}  top3={trouves[:3]}  « {q['question']} »")
    lignes.append("")
    for k in K_LISTE:
        n = sum(1 for r in rangs if r is not None and r <= k)
        lignes.append(f"  Recall@{k} = {n}/{len(jeu)} = {n / len(jeu):.1%}")
    texte = "\n".join(lignes) + "\n"
    print(texte)
    print(f"Résultat enregistré dans {ecrire_resultat('mesure_rag.txt', texte)}")


if __name__ == "__main__":
    main()
