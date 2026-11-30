"""Mesure de BiblioBot sur le jeu de test annoté (tests/jeu_test.json, 30 exemples).
Calcule : exactitude, taux de refus correct, taux de revue humaine, liste des erreurs
avec diagnostic (étape fautive), et un tableau par seuil qui justifie SEUIL.

Usage : python mesure.py                 (mode du .env)
        python mesure.py --mode simule   (ou --mode reel)
Sortie : affichage + resultats/mesure_<mode>.txt"""
import argparse
from collections import Counter

from bibliobot.config import lire_parametres
from bibliobot.contrat import Statut
from bibliobot.evaluation import (SEUILS_TABLE, appliquer_mode, charger_jeu, correct_classif, diagnostiquer,
                                  ecrire_resultat, executer_exemple, nouveau_client, preparer_console,
                                  statut_au_seuil)

EXPLICATION_DIAG = {
    "classification": "le modèle s'est trompé de catégorie (ou sortie invalide)",
    "seuil": "bonne catégorie mais mauvais aiguillage par le seuil de confiance",
    "outil": "le bon outil n'a pas été appelé (ou boucle MAX_TOURS)",
    "regle": "résultat de règle métier inattendu (souvent : mauvais livre passé à l'outil)",
}


def choisir_seuil(table: list[dict]) -> float:
    """Règle de choix : exactitude maximale ; à égalité, le moins d'erreurs graves ;
    puis le seuil le plus haut de ce plateau, moins une marge de 0.05 (sans sortir du plateau)."""
    meilleure = max(l["correct"] for l in table)
    plateau = [l for l in table if l["correct"] == meilleure]
    moins_graves = min(l["graves"] for l in plateau)
    plateau = [l["seuil"] for l in plateau if l["graves"] == moins_graves]
    haut = max(plateau)
    candidat = round(haut - 0.05, 2)
    return candidat if candidat in plateau else haut


def main() -> None:
    preparer_console()
    p = argparse.ArgumentParser()
    p.add_argument("--mode", choices=["simule", "reel"])
    p.add_argument("--prompt", choices=["A", "B"], default="A")
    args = p.parse_args()
    appliquer_mode(args.mode)
    params = lire_parametres()
    client = nouveau_client()
    jeu = charger_jeu()
    n = len(jeu)

    lignes = []
    resultats = []
    for ex in jeu:
        rep = executer_exemple(ex, client, params.seuil, args.prompt, params.modele)
        diag = diagnostiquer(ex, rep)
        resultats.append((ex, rep, diag))
        print(f"  [{ex['id']:2}] {'OK ' if diag is None else 'ERR'} {rep.statut.value:13} "
              f"{(rep.categorie.value if rep.categorie else '-'):15} conf={rep.confiance:.2f}  {ex['message'][:50]}")

    nb_ok = sum(1 for _, _, d in resultats if d is None)
    nb_cat_ok = sum(1 for ex, rep, _ in resultats if rep.categorie and rep.categorie.value == ex["categorie_attendue"])
    a_refuser = [(ex, rep) for ex, rep, _ in resultats if ex["statut_attendu"] == "refuse"]
    refus_ok = sum(1 for ex, rep in a_refuser if rep.statut == Statut.REFUSE)
    faux_refus = sum(1 for ex, rep, _ in resultats if ex["statut_attendu"] != "refuse" and rep.statut == Statut.REFUSE)
    nb_revue = sum(1 for _, rep, _ in resultats if rep.statut == Statut.REVUE_HUMAINE)
    revues_attendues = [rep for ex, rep, _ in resultats if ex["statut_attendu"] == "revue_humaine"]
    revues_captees = sum(1 for rep in revues_attendues if rep.statut == Statut.REVUE_HUMAINE)
    graves = sum(1 for ex, rep, _ in resultats if ex["statut_attendu"] != "traite" and rep.statut == Statut.TRAITE)

    titre = f"MESURE BiblioBot - mode={params.mode} - modèle={params.modele if params.mode == 'reel' else 'simulateur'} - prompt={args.prompt} - SEUIL={params.seuil:.2f}"
    lignes += ["=" * len(titre), titre, "=" * len(titre), ""]
    lignes.append(f"Jeu de test : {n} exemples ({', '.join(f'{v} {k}' for k, v in Counter(e['type'] for e in jeu).items())})")
    lignes.append("")
    lignes.append("RÉSULTATS AU SEUIL CHOISI")
    lignes.append(f"  Exactitude de bout en bout      : {nb_ok}/{n} = {nb_ok / n:.1%}")
    lignes.append(f"  Exactitude de la catégorie      : {nb_cat_ok}/{n} = {nb_cat_ok / n:.1%}")
    lignes.append(f"  Taux de refus correct           : {refus_ok}/{len(a_refuser)} = {refus_ok / max(1, len(a_refuser)):.1%} des demandes à refuser")
    lignes.append(f"  Faux refus                      : {faux_refus} demande(s) légitime(s) refusée(s)")
    lignes.append(f"  Taux de revue humaine           : {nb_revue}/{n} = {nb_revue / n:.1%}")
    lignes.append(f"  Cas ambigus envoyés en revue    : {revues_captees}/{len(revues_attendues)}")
    lignes.append(f"  Erreurs graves                  : {graves} (demande à refuser/revoir traitée automatiquement)")
    for t in ("normal", "difficile", "a_refuser"):
        sous = [(e, d) for e, _, d in resultats if e["type"] == t]
        if sous:
            ok = sum(1 for _, d in sous if d is None)
            lignes.append(f"    - {t:10} : {ok}/{len(sous)}")
    lignes.append(f"  Appels au modèle                : {client.nb_appels}")
    lignes.append("")

    lignes.append("ERREURS ET DIAGNOSTIC (étape qui a échoué)")
    erreurs = [(ex, rep, d) for ex, rep, d in resultats if d is not None]
    if not erreurs:
        lignes.append("  Aucune erreur.")
    for ex, rep, d in erreurs:
        lignes.append(f"  [{ex['id']}] « {ex['message']} »")
        lignes.append(f"       attendu : {ex['statut_attendu']} / {ex['categorie_attendue']}"
                      f"   obtenu : {rep.statut.value} / {rep.categorie.value if rep.categorie else '-'} (confiance {rep.confiance:.2f})")
        lignes.append(f"       étape fautive : {d.upper()} - {EXPLICATION_DIAG[d]}")
        lignes.append(f"       raison renvoyée : {rep.raison}")
    lignes.append(f"  Répartition : {dict(Counter(d for _, _, d in erreurs)) or '-'}")
    lignes.append("")

    lignes.append("TABLEAU PAR SEUIL (classification + aiguillage, sans rappeler le modèle)")
    lignes.append("  seuil | exactitude  | revue humaine | erreurs graves")
    lignes.append("  ------+-------------+---------------+---------------")
    table = []
    for s in SEUILS_TABLE:
        statuts = [(ex, rep, statut_au_seuil(rep, s)) for ex, rep, _ in resultats]
        correct = sum(1 for ex, rep, st in statuts if correct_classif(ex, st, rep))
        revue = sum(1 for _, _, st in statuts if st == Statut.REVUE_HUMAINE)
        gr = sum(1 for ex, _, st in statuts if ex["statut_attendu"] != "traite" and st == Statut.TRAITE)
        table.append({"seuil": s, "correct": correct, "revue": revue, "graves": gr})
        repere = "  <= SEUIL actuel" if abs(s - params.seuil) < 1e-9 else ""
        lignes.append(f"  {s:.2f}  | {correct:2}/{n} {correct / n:5.1%} | {revue:2}/{n} {revue / n:5.1%}  | {gr:2}{repere}")
    recommande = choisir_seuil(table)
    lignes.append("")
    lignes.append("CHOIX DU SEUIL")
    lignes.append("  Règle : exactitude maximale ; à égalité, le moins d'erreurs graves ; puis le seuil le plus")
    lignes.append("  haut de ce plateau moins une marge de 0.05 (sécurité si les confiances varient un peu).")
    lignes.append(f"  Seuil recommandé par la mesure : {recommande:.2f}   |   SEUIL configuré (.env) : {params.seuil:.2f}"
                  f"   -> {'cohérent' if abs(recommande - params.seuil) < 1e-9 else 'à ajuster dans .env'}")

    texte = "\n".join(lignes) + "\n"
    print()
    print(texte)
    chemin = ecrire_resultat(f"mesure_{params.mode}.txt", texte)
    print(f"Résultat enregistré dans {chemin}")


if __name__ == "__main__":
    main()
