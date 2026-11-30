"""Classification d'une demande. La sortie brute du modèle est TOUJOURS validée :
JSON invalide, catégorie inconnue ou confiance hors bornes => ErreurSortieModele."""
import json

from pydantic import ValidationError

from .contrat import SortieClassification
from .prompts import PROMPTS


class ErreurSortieModele(Exception):
    """La sortie du modèle ne respecte pas le contrat."""


def valider_sortie_brute(texte: str | None) -> SortieClassification:
    if not texte:
        raise ErreurSortieModele("réponse vide")
    brut = texte.strip()
    if brut.startswith("```"):  # bloc de code markdown éventuel
        brut = brut.strip("`").removeprefix("json").strip()
    try:
        donnees = json.loads(brut)
    except json.JSONDecodeError:
        raise ErreurSortieModele(f"JSON invalide : {texte[:80]!r}")
    if not isinstance(donnees, dict):
        raise ErreurSortieModele("le JSON n'est pas un objet")
    try:
        return SortieClassification.model_validate(donnees)
    except ValidationError as e:
        err = e.errors()[0]
        champ = ".".join(str(x) for x in err["loc"])
        raise ErreurSortieModele(f"champ '{champ}' invalide ({err['msg']}) : valeur reçue {err.get('input')!r}")


def classifier(client, message: str, variante_prompt: str = "A", modele: str | None = None) -> SortieClassification:
    messages = [
        {"role": "system", "content": PROMPTS[variante_prompt]},
        {"role": "user", "content": message},
    ]
    reponse = client.completer(messages, json_mode=True, modele=modele)
    return valider_sortie_brute(reponse.texte)
