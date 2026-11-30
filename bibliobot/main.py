"""API FastAPI de BiblioBot.
Lancement : uvicorn bibliobot.main:app --reload"""
import os

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from . import base, rag
from .config import MAX_TOURS, lire_parametres
from .contrat import DemandeEntree, QuestionReglement, ReponseDemande, ReponseReglement
from .llm import ErreurFournisseur, creer_client
from .pipeline import _erreur, traiter_demande

app = FastAPI(title="BiblioBot", description="Assistant intelligent de la bibliothèque universitaire", version="1.0")


def _connexion():
    params = lire_parametres()
    if not os.path.exists(params.db_path):
        # Première exécution : on crée la base (même code que scripts/creer_base.py).
        conn = base.connecter(params.db_path)
        base.initialiser(conn)
        return conn
    return base.connecter(params.db_path)


@app.exception_handler(RequestValidationError)
async def entree_invalide(request: Request, exc: RequestValidationError):
    details = [{"champ": ".".join(str(x) for x in e["loc"][1:]) or "corps", "probleme": e["msg"]} for e in exc.errors()]
    return JSONResponse(status_code=422, content={
        "erreur": "entree_invalide",
        "message": "Requête invalide : message de 1 à 500 caractères, id_etudiant au format E001 (optionnel).",
        "details": details,
    })


@app.exception_handler(Exception)
async def erreur_inattendue(request: Request, exc: Exception):
    return JSONResponse(status_code=500, content={"erreur": "erreur_interne", "message": "Erreur interne, réessayez plus tard."})


@app.get("/sante")
def sante():
    params = lire_parametres()
    conn = _connexion()
    try:
        etat_base = "ok" if base.base_prete(conn) else "invalide"
    finally:
        conn.close()
    return {
        "statut": "ok",
        "mode": params.mode,
        "modele": params.modele if params.mode == "reel" else "simulateur",
        "seuil": params.seuil,
        "max_tours": MAX_TOURS,
        "base": etat_base,
        "cle_configuree": bool(params.groq_api_key),
    }


@app.post("/demande", response_model=ReponseDemande)
def demande(entree: DemandeEntree) -> ReponseDemande:
    params = lire_parametres()
    try:
        client = creer_client(params)
    except ErreurFournisseur as e:
        return _erreur(e.code, f"configuration du modèle : {e.detail}")
    conn = _connexion()
    try:
        return traiter_demande(entree, conn, client, params.seuil, modele=params.modele)
    finally:
        conn.close()


@app.post("/reglement", response_model=ReponseReglement)
def reglement(entree: QuestionReglement) -> ReponseReglement:
    """Bonus RAG : répond à une question sur le règlement en citant la source."""
    params = lire_parametres()
    try:
        client = creer_client(params)
    except ErreurFournisseur as e:
        return ReponseReglement(reponse="Service du modèle indisponible.", sources=[], erreur=e.code)
    return ReponseReglement(**rag.repondre(entree.question, client, params.mode))

