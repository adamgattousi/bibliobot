"""Comparaison en changeant UNE SEULE variable.
 1) Prompt A (court) vs prompt B (même prompt + 3 exemples) : même modèle, même seuil, même jeu.
 2) En mode réel uniquement : llama-3.3-70b-versatile vs llama-3.1-8b-instant (même prompt A).
L'écart est exprimé en nombre d'exemples : « B corrige X et casse Y sur 30 ».

Usage : python comparer.py [--mode simule|reel]
Sortie : affichage + resultats/comparaison_<mode>.txt"""
import argparse

from bibliobot.config import MODELE_PAR_DEFAUT, MODELE_SECONDAIRE, lire_parametres
from bibliobot.evaluation import (appliquer_mode, charger_jeu, correct_classif, ecrire_resultat, nouveau_client,
                                  preparer_console)
from bibliobot.classifieur import ErreurSortieModele, classifier
from bibliobot.contrat import ReponseDemande, Statut
from bibliobot.llm import ErreurFournisseur
from bibliobot.pipeline import decider_statut


def evaluer(client, jeu, seuil, variante, modele) -> dict[int, tuple[bool, str]]:
    """Classification + aiguillage seulement (c'est ce que le prompt influence)."""
    sortie = {}
    for ex in jeu:
        try:
            c = classifier(client, ex["message"], variante, modele)
            statut = decider_statut(c, seuil)
            rep = ReponseDemande(statut=statut, categorie=c.categorie, confiance=c.confiance, reponse="", raison="")
            resume = f"{statut.value}/{c.categorie.value} ({c.confiance:.2f})"
        except (ErreurSortieModele, ErreurFournisseur) as e:
            rep = ReponseDemande(statut=Statut.REVUE_HUMAINE, confiance=0.0, reponse="", raison="")
            statut, resume = Statut.REVUE_HUMAINE, f"erreur gérée ({str(e)[:40]})"
        sortie[ex["id"]] = (correct_classif(ex, statut, rep), resume)
    return sortie


def comparer(nom_1, res_1, nom_2, res_2, jeu) -> list[str]:
    n = len(jeu)
    ok1 = sum(1 for v in res_1.values() if v[0])
    ok2 = sum(1 for v in res_2.values() if v[0])
    corrige = [ex for ex in jeu if not res_1[ex["id"]][0] and res_2[ex["id"]][0]]
    casse = [ex for ex in jeu if res_1[ex["id"]][0] and not res_2[ex["id"]][0]]
    l = [f"  {nom_1:28} : {ok1}/{n} corrects ({ok1 / n:.1%})",
         f"  {nom_2:28} : {ok2}/{n} corrects ({ok2 / n:.1%})",
         f"  => {nom_2} corrige {len(corrige)} et casse {len(casse)} exemple(s) sur {n} (écart net : {ok2 - ok1:+d})"]
    for titre, liste in (("corrigés", corrige), ("cassés", casse)):
        for ex in liste:
            l.append(f"     {titre:8} [{ex['id']}] « {ex['message'][:60]} »  {res_1[ex['id']][1]} -> {res_2[ex['id']][1]}"
                     f"  (attendu {ex['statut_attendu']}/{ex['categorie_attendue']})")
    return l


def main() -> None:
    preparer_console()
    p = argparse.ArgumentParser()
    p.add_argument("--mode", choices=["simule", "reel"])
    args = p.parse_args()
    appliquer_mode(args.mode)
    params = lire_parametres()
    client = nouveau_client()
    jeu = charger_jeu()
    modele = params.modele if params.mode == "reel" else None

    lignes = [f"COMPARAISON BiblioBot - mode={params.mode} - SEUIL={params.seuil:.2f} - {len(jeu)} exemples", ""]
    lignes.append(f"1) Variable changée : le PROMPT (A court vs B avec 3 exemples). Modèle fixe : "
                  f"{modele or 'simulateur'}.")
    res_a = evaluer(client, jeu, params.seuil, "A", modele)
    res_b = evaluer(client, jeu, params.seuil, "B", modele)
    lignes += comparer("prompt A (court)", res_a, "prompt B (3 exemples)", res_b, jeu)

    if params.mode == "reel":
        lignes.append("")
        lignes.append("2) Variable changée : le MODÈLE. Prompt fixe : A.")
        res_70 = res_a if modele == MODELE_PAR_DEFAUT else evaluer(client, jeu, params.seuil, "A", MODELE_PAR_DEFAUT)
        res_8 = evaluer(client, jeu, params.seuil, "A", MODELE_SECONDAIRE)
        lignes += comparer(MODELE_PAR_DEFAUT, res_70, MODELE_SECONDAIRE, res_8, jeu)
    else:
        lignes.append("")
        lignes.append("2) Comparaison de modèles : uniquement en mode réel (python comparer.py --mode reel).")

    texte = "\n".join(lignes) + "\n"
    print(texte)
    chemin = ecrire_resultat(f"comparaison_{params.mode}.txt", texte)
    print(f"Résultat enregistré dans {chemin}")


if __name__ == "__main__":
    main()
