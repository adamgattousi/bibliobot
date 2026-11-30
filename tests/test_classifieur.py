"""La sortie brute du modèle n'est jamais crue : elle est validée par le contrat."""
import pytest

from bibliobot.classifieur import ErreurSortieModele, classifier, valider_sortie_brute
from bibliobot.contrat import Categorie
from bibliobot.llm import ClientSimule


def test_sortie_valide():
    s = valider_sortie_brute('{"categorie": "horaires", "confiance": 0.9}')
    assert s.categorie == Categorie.HORAIRES and s.confiance == 0.9


@pytest.mark.parametrize("brut", [
    "Bien sûr ! La catégorie est horaires.",            # pas du JSON
    '{"categorie": "meteo", "confiance": 0.9}',          # catégorie inconnue
    '{"categorie": "horaires", "confiance": 1.7}',       # confiance hors bornes
    '{"categorie": "horaires", "confiance": -0.1}',
    '{"categorie": "horaires"}',                         # champ manquant
    '["horaires", 0.9]',                                 # pas un objet
    "",
])
def test_sorties_invalides(brut):
    with pytest.raises(ErreurSortieModele):
        valider_sortie_brute(brut)


def test_classifieur_simule_deterministe():
    c = ClientSimule()
    a = classifier(c, "Vous ouvrez à quelle heure ?")
    b = classifier(c, "Vous ouvrez à quelle heure ?")
    assert a == b and a.categorie == Categorie.HORAIRES and a.confiance >= 0.70


def test_cas_ambigu_confiance_basse():
    s = classifier(ClientSimule(), "J'ai un souci avec mon emprunt")
    assert s.confiance < 0.70
