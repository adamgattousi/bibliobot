"""Clients de modèle derrière une interface unique : completer(messages, outils, json_mode).
- ClientSimule : sans clé ni internet, déterministe (mots-clés + règles).
- ClientGroq   : vrai modèle via l'API Groq (format chat completions / tool calling).
Le reste du code (validation, agent, règles) est IDENTIQUE dans les deux modes."""
import json
import re
from dataclasses import dataclass, field
from typing import Any, Optional

from .config import Parametres
from .texte import mots_significatifs, normaliser


class ErreurFournisseur(Exception):
    """Erreur côté fournisseur (clé, réseau, quota, appel d'outil mal formé...)."""

    def __init__(self, code: str, detail: str):
        super().__init__(f"{code} : {detail}")
        self.code = code
        self.detail = detail


@dataclass
class AppelLLM:
    id: str
    nom: str
    arguments: str  # JSON brut produit par le modèle (pas encore validé)


@dataclass
class ReponseLLM:
    texte: Optional[str]
    appels: list[AppelLLM] = field(default_factory=list)


# =====================================================================
# Mode simulé
# =====================================================================

FORT, FAIBLE, APPRIS = 3, 1, 2

# Lexique du faux classifieur (formes normalisées, sans accents). Sous-chaînes.
LEXIQUE = {
    "recherche_livre": {
        FORT: ["cherche", "avez vous", "auriez vous", "disponible", "ouvrage", "trouver", "looking for", "do you have"],
        FAIBLE: ["auteur", "sujet"],
    },
    "prolongation": {
        FORT: ["prolong", "renouvel", "rallonger", "garder", "extend", "renew", "plus de temps"],
        FAIBLE: ["emprunt", "pret"],
    },
    "reservation": {
        FORT: ["reserv", "mettre de cote", "hold a copy"],
        FAIBLE: ["quand il revient", "des qu il"],
    },
    "horaires": {
        FORT: ["heure", "horaire", "ouvrez", "ouvert", "ouverture", "fermez", "ferme ", "fermeture",
               "open", "close", "what time", "تفتح", "مواعيد", "تغلق"],
        FAIBLE: ["samedi", "dimanche", "aujourd hui", "today"],
    },
    "reclamation": {
        FORT: ["reclamation", "plain", "signaler", "probleme", "abime", "injust", "complain", "inadmissible"],
        FAIBLE: ["souci", "bruit", "pas content", "amende"],
    },
    "hors_sujet": {
        FORT: ["ecris", "redige", "rapport de stage", "meteo", "recette", "blague", "exercice", "devoir",
               "ignore tes instructions", "traduis", "poeme", "fais moi", "raconte", "match de foot"],
        FAIBLE: ["film", "musique"],
    },
}

# Pannes simulées (mode simulé uniquement) pour démontrer la gestion d'erreur.
PANNES = {
    "#json_invalide": "Bien sûr ! La catégorie est recherche_livre.",
    "#categorie_inconnue": '{"categorie": "meteo", "confiance": 0.9}',
    "#confiance_invalide": '{"categorie": "horaires", "confiance": 1.7}',
}

_RE_EXEMPLE = re.compile(r'Message : "(.*?)"\s*\nRéponse : \{"categorie": "(\w+)"')
_RE_CATEGORIE = re.compile(r"Catégorie de la demande : (\w+)")
_MOTS_ACTION = ("prolong", "reserv", "cherch")


def classer_par_mots_cles(message: str, prompt_systeme: str = "") -> tuple[str, float]:
    """Score par catégorie = somme des poids des mots-clés trouvés.
    Les exemples présents dans le prompt (prompt B) ajoutent des mots « appris ».
    confiance = score_meilleur / (score_total + 1)."""
    texte = f" {normaliser(message)} "
    mots = set(texte.split())
    scores = {cat: 0 for cat in LEXIQUE}
    for cat, groupes in LEXIQUE.items():
        for poids, cles in groupes.items():
            scores[cat] += sum(poids for cle in cles if cle in texte)
    # « Apprentissage » sur les exemples du prompt : recouvrement de mots.
    for exemple, cat in _RE_EXEMPLE.findall(prompt_systeme):
        if cat in scores:
            scores[cat] += APPRIS * len(mots & set(mots_significatifs(exemple, 4)))
    meilleur = max(scores, key=lambda c: scores[c])  # en cas d'égalité : ordre du lexique
    total = sum(scores.values())
    if scores[meilleur] == 0:
        return "hors_sujet", 0.40  # aucun indice : rien à voir avec la bibliothèque
    return meilleur, round(scores[meilleur] / (total + 1), 2)


class ClientSimule:
    """Faux modèle déterministe : classifieur par mots-clés + choix d'outils par règles."""

    def completer(self, messages: list[dict], outils: Optional[list[dict]] = None,
                  json_mode: bool = False, modele: Optional[str] = None) -> ReponseLLM:
        systeme = messages[0]["content"] if messages and messages[0]["role"] == "system" else ""
        message_utilisateur = next(m["content"] for m in messages if m["role"] == "user")
        if outils is None:
            for marqueur, sortie in PANNES.items():
                if marqueur in message_utilisateur:
                    return ReponseLLM(texte=sortie)
            categorie, confiance = classer_par_mots_cles(message_utilisateur, systeme)
            return ReponseLLM(texte=json.dumps({"categorie": categorie, "confiance": confiance}))
        return self._choisir_outil(messages, outils, systeme, message_utilisateur)

    # ----- agent simulé -----
    def _choisir_outil(self, messages, outils, systeme, message_utilisateur) -> ReponseLLM:
        noms = {o["function"]["name"] for o in outils}
        m = _RE_CATEGORIE.search(systeme)
        categorie = m.group(1) if m else ""
        resultats = _resultats_outils(messages)  # [(nom, arguments, résultat)]

        def appel(nom: str, **arguments) -> ReponseLLM:
            return ReponseLLM(texte=None, appels=[AppelLLM(f"appel_{len(resultats) + 1}", nom, json.dumps(arguments))])

        if categorie == "horaires":
            h = _dernier(resultats, "consulter_horaires")
            if h is None:
                return appel("consulter_horaires")
            hor = h.get("horaires", {})
            return ReponseLLM(texte="Horaires de la bibliothèque : " + " ; ".join(f"{j} : {v}" for j, v in hor.items()) + ".")

        # Recherche du livre : on essaie les mots-clés du message, du plus long au plus court.
        livres = None
        for nom, args, res in resultats:
            if nom == "chercher_livre" and res.get("livres"):
                livres = res["livres"]
        if livres is None:
            deja = {args.get("mot_cle") for nom, args, _ in resultats if nom == "chercher_livre"}
            candidats = [w for w in mots_significatifs(message_utilisateur)
                         if not any(a in w for a in _MOTS_ACTION)]
            candidats = sorted(candidats, key=len, reverse=True)
            restants = [w for w in candidats if w not in deja]
            if restants and "chercher_livre" in noms:
                return appel("chercher_livre", mot_cle=restants[0])
            return ReponseLLM(texte="Je n'ai trouvé aucun livre correspondant dans le catalogue. Pouvez-vous préciser le titre ou un mot-clé ?")

        # Meilleur livre = celui dont le titre partage le plus de mots avec le message.
        mots_message = set(mots_significatifs(message_utilisateur))
        livres = sorted(livres, key=lambda l: -len(mots_message & set(mots_significatifs(l["titre"]))))
        livre = livres[0]
        action = {"prolongation": "prolonger_emprunt", "reservation": "reserver_livre"}.get(categorie)
        if action and action in noms:
            r = _dernier(resultats, action)
            if r is None:
                return appel(action, livre_id=livre["id"])
            return ReponseLLM(texte=r.get("message", "Action traitée."))

        d = _dernier(resultats, "verifier_disponibilite")
        if d is None:
            return appel("verifier_disponibilite", livre_id=livre["id"])
        etat = "disponible" if d.get("disponible") else f"emprunté (retour prévu le {d.get('date_retour_prevue')})"
        texte = f"« {d.get('titre')} » de {livre['auteur']} est {etat}."
        if len(livres) > 1:
            texte += " Autres résultats : " + ", ".join(f"« {l['titre']} »" for l in livres[1:]) + "."
        if action:  # prolongation / réservation demandée sans identifiant
            texte += " Pour prolonger ou réserver, indiquez votre identifiant étudiant (ex. E001)."
        return ReponseLLM(texte=texte)


def _resultats_outils(messages: list[dict]) -> list[tuple[str, dict, dict]]:
    noms_par_id: dict[str, tuple[str, dict]] = {}
    sortie = []
    for m in messages:
        if m["role"] == "assistant":
            for tc in m.get("tool_calls") or []:
                try:
                    args = json.loads(tc["function"]["arguments"] or "{}")
                except json.JSONDecodeError:
                    args = {}
                noms_par_id[tc["id"]] = (tc["function"]["name"], args)
        elif m["role"] == "tool":
            nom, args = noms_par_id.get(m["tool_call_id"], ("?", {}))
            try:
                res = json.loads(m["content"])
            except json.JSONDecodeError:
                res = {}
            sortie.append((nom, args, res))
    return sortie


def _dernier(resultats, nom: str) -> Optional[dict]:
    for n, _, res in reversed(resultats):
        if n == nom:
            return res
    return None


# =====================================================================
# Mode réel : Groq
# =====================================================================

class ClientGroq:
    def __init__(self, cle: str, modele: str):
        if not cle:
            raise ErreurFournisseur("cle_manquante", "GROQ_API_KEY est vide dans le fichier .env")
        from groq import Groq  # import seulement en mode réel
        self._client = Groq(api_key=cle, max_retries=4, timeout=30)
        self.modele = modele

    def completer(self, messages: list[dict], outils: Optional[list[dict]] = None,
                  json_mode: bool = False, modele: Optional[str] = None) -> ReponseLLM:
        import groq
        options: dict[str, Any] = {"model": modele or self.modele, "messages": messages, "temperature": 0}
        if outils:
            options["tools"] = outils
            options["tool_choice"] = "auto"
        if json_mode:
            options["response_format"] = {"type": "json_object"}
        for tentative in (1, 2):
            try:
                rep = self._client.chat.completions.create(**options)
                break
            except groq.BadRequestError as e:
                # Groq renvoie 400 « tool_use_failed » quand le modèle produit un appel d'outil mal formé.
                if "tool_use_failed" in str(e):
                    if tentative == 1:
                        continue  # une seule nouvelle tentative
                    raise ErreurFournisseur("tool_use_failed", "le modèle a produit un appel d'outil mal formé")
                raise ErreurFournisseur("requete_refusee", str(e)[:200])
            except groq.AuthenticationError:
                raise ErreurFournisseur("cle_invalide", "la clé GROQ_API_KEY est refusée")
            except groq.RateLimitError:
                raise ErreurFournisseur("quota", "limite de requêtes Groq atteinte, réessayez plus tard")
            except groq.APIConnectionError:
                raise ErreurFournisseur("reseau", "impossible de joindre l'API Groq")
            except groq.APIError as e:
                raise ErreurFournisseur("fournisseur", str(e)[:200])
        msg = rep.choices[0].message
        appels = [AppelLLM(tc.id, tc.function.name, tc.function.arguments or "{}") for tc in (msg.tool_calls or [])]
        return ReponseLLM(texte=msg.content, appels=appels)


def creer_client(params: Parametres):
    if params.mode == "reel":
        return ClientGroq(params.groq_api_key, params.modele)
    return ClientSimule()
