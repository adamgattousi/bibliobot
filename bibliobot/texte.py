"""Outils de texte : normalisation sans accents (recherche insensible aux accents)."""
import re
import unicodedata

MOTS_OUTILS = {
    # mots outils français
    "le", "la", "les", "un", "une", "des", "du", "de", "d", "l", "au", "aux", "et", "ou",
    "en", "sur", "pour", "par", "avec", "dans", "sans", "je", "j", "tu", "il", "elle",
    "nous", "vous", "me", "moi", "mon", "ma", "mes", "ton", "ta", "tes", "son", "sa", "ses",
    "ce", "cet", "cette", "ces", "que", "qui", "quoi", "est", "suis", "sont", "a", "ai",
    "avez", "avoir", "pas", "ne", "plus", "tres", "svp", "plait", "s", "il", "y", "c",
    "qu", "quel", "quelle", "quels", "quelles", "comment", "combien", "peux", "peut",
    "pouvez", "puis", "voudrais", "veux", "souhaite", "aimerais", "bonjour", "salut",
    "merci", "lui", "leur", "leurs", "tout", "tous", "toute", "toutes", "faire", "fait",
    "etre", "ca", "cela", "si", "possible", "faut", "on", "donc", "alors", "aussi",
    "the", "a", "an", "of", "on", "about", "please", "my", "i", "want", "hi", "hello",
}

# Pour extraire un mot-clé de livre, on retire aussi les mots d'action du domaine.
MOTS_VIDES = MOTS_OUTILS | {
    # mots d'action et du domaine (pas des mots-clés de livre)
    "livre", "livres", "livr", "ouvrage", "ouvrages", "cherche", "chercher", "jcherche",
    "recherche", "trouver", "emprunt", "emprunts", "emprunte", "emprunter", "pret",
    "prets", "garder", "disponible", "disponibles", "titre", "intitule", "bibliotheque",
    "book", "books",
}


def normaliser(texte: str) -> str:
    """Minuscules, sans accents, ponctuation remplacée par des espaces."""
    texte = unicodedata.normalize("NFKD", texte.lower())
    texte = "".join(c for c in texte if not unicodedata.combining(c))
    texte = texte.replace("'", " ").replace("’", " ")
    texte = re.sub(r"[^\w]+", " ", texte)
    return re.sub(r"\s+", " ", texte).strip()


def mots_significatifs(texte: str, longueur_min: int = 3, mots_vides: set[str] = MOTS_VIDES) -> list[str]:
    """Mots du texte sans les mots vides, dans l'ordre d'apparition, sans doublon."""
    vus: list[str] = []
    for mot in normaliser(texte).split():
        if len(mot) >= longueur_min and mot not in mots_vides and mot not in vus:
            vus.append(mot)
    return vus
