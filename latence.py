"""Bonus : latence mesurée sur 20 appels à POST /demande (min, médiane, max).
Les appels passent par l'API (client de test FastAPI), sur une copie temporaire de la base.

Usage : python latence.py [--mode simule|reel]
Sortie : affichage + resultats/latence_<mode>.txt"""
import argparse
import os
import statistics
import tempfile
import time
import warnings

from bibliobot.evaluation import appliquer_mode, ecrire_resultat, preparer_console

MESSAGES = [
    ("Je cherche un livre sur les réseaux de neurones", None),
    ("Vous ouvrez à quelle heure ?", None),
    ("Prolonge mon emprunt de Python pour l'IA", "E001"),
    ("Je veux réserver le livre Introduction aux réseaux informatiques", "E001"),
    ("Écris mon rapport de stage", None),
]
NB_APPELS = 20
warnings.filterwarnings("ignore", message=".*httpx.*")


def main() -> None:
    preparer_console()
    p = argparse.ArgumentParser()
    p.add_argument("--mode", choices=["simule", "reel"])
    args = p.parse_args()
    appliquer_mode(args.mode)
    dossier = tempfile.mkdtemp(prefix="bibliobot_latence_")
    os.environ["DB_PATH"] = os.path.join(dossier, "latence.db")  # la vraie base n'est pas modifiée

    from fastapi.testclient import TestClient
    from bibliobot.config import lire_parametres
    from bibliobot.main import app

    params = lire_parametres()
    client = TestClient(app)
    client.get("/sante")  # crée la base temporaire
    durees, statuts = [], []
    for i in range(NB_APPELS):
        message, etu = MESSAGES[i % len(MESSAGES)]
        corps = {"message": message} | ({"id_etudiant": etu} if etu else {})
        t0 = time.perf_counter()
        r = client.post("/demande", json=corps)
        durees.append((time.perf_counter() - t0) * 1000)
        statuts.append(r.json().get("statut", r.status_code))
        print(f"  appel {i + 1:2} : {durees[-1]:8.1f} ms  {statuts[-1]}")
        if params.mode == "reel":
            time.sleep(1.5)  # quotas Groq (la pause n'est pas comptée dans la latence)

    lignes = [
        f"LATENCE BiblioBot - mode={params.mode} - modèle={params.modele if params.mode == 'reel' else 'simulateur'}",
        f"  {NB_APPELS} appels POST /demande (5 messages représentatifs en boucle)",
        f"  min     : {min(durees):8.1f} ms",
        f"  médiane : {statistics.median(durees):8.1f} ms",
        f"  max     : {max(durees):8.1f} ms",
        f"  statuts : { {s: statuts.count(s) for s in set(statuts)} }",
    ]
    texte = "\n".join(lignes) + "\n"
    print(texte)
    print(f"Résultat enregistré dans {ecrire_resultat(f'latence_{params.mode}.txt', texte)}")


if __name__ == "__main__":
    main()
