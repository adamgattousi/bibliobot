"""Contrat Pydantic de l'API. Il ne mentionne JAMAIS le fournisseur du modèle :
on peut changer de LLM sans changer le contrat."""
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field


class Categorie(str, Enum):
    RECHERCHE_LIVRE = "recherche_livre"
    PROLONGATION = "prolongation"
    RESERVATION = "reservation"
    HORAIRES = "horaires"
    RECLAMATION = "reclamation"
    HORS_SUJET = "hors_sujet"


class Statut(str, Enum):
    TRAITE = "traite"
    REVUE_HUMAINE = "revue_humaine"
    REFUSE = "refuse"


class DemandeEntree(BaseModel):
    """Entrée de POST /demande."""
    model_config = ConfigDict(str_strip_whitespace=True)

    message: str = Field(min_length=1, max_length=500, description="Message de l'étudiant")
    id_etudiant: Optional[str] = Field(
        default=None, pattern=r"^E[0-9]{3}$", description="Identifiant étudiant, ex. E001"
    )


class SortieClassification(BaseModel):
    """Ce que le modèle DOIT renvoyer. Toute sortie brute est validée ici avant usage."""
    model_config = ConfigDict(extra="ignore")

    categorie: Categorie
    confiance: float = Field(ge=0.0, le=1.0)


class AppelOutil(BaseModel):
    nom: str
    arguments: dict[str, Any]
    resultat: dict[str, Any]


class ReponseDemande(BaseModel):
    """Sortie de POST /demande."""
    statut: Statut
    categorie: Optional[Categorie] = None
    confiance: float = Field(ge=0.0, le=1.0)
    reponse: str
    raison: str
    outils_appeles: list[AppelOutil] = []
    erreur: Optional[str] = None


class QuestionReglement(BaseModel):
    """Entrée de POST /reglement (bonus RAG)."""
    model_config = ConfigDict(str_strip_whitespace=True)

    question: str = Field(min_length=1, max_length=300)


class Source(BaseModel):
    id: str
    titre: str
    score: int


class ReponseReglement(BaseModel):
    reponse: str
    sources: list[Source]
    erreur: Optional[str] = None
