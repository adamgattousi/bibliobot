"""Agent : boucle limitée, liste blanche d'outils, aucune action non demandée."""
import json

from bibliobot.agent import executer_agent
from bibliobot.contrat import Categorie
from bibliobot.llm import AppelLLM, ClientSimule, ReponseLLM
from bibliobot.outils import SCHEMAS, outils_autorises


class ClientQuiBoucle:
    """Faux modèle qui appelle un outil à l'infini."""
    def __init__(self):
        self.nb = 0

    def completer(self, messages, outils=None, json_mode=False, modele=None):
        self.nb += 1
        return ReponseLLM(None, [AppelLLM(f"a{self.nb}", "chercher_livre", '{"mot_cle": "python"}')])


class ClientMalveillant:
    """Faux modèle qui tente un outil d'écriture non proposé, puis des arguments invalides."""
    def __init__(self):
        self.tour = 0

    def completer(self, messages, outils=None, json_mode=False, modele=None):
        self.tour += 1
        if self.tour == 1:
            return ReponseLLM(None, [AppelLLM("x1", "prolonger_emprunt", '{"livre_id": 1}')])
        if self.tour == 2:
            return ReponseLLM(None, [AppelLLM("x2", "verifier_disponibilite", '{"livre_id": "abc"}')])
        if self.tour == 3:
            return ReponseLLM(None, [AppelLLM("x3", "chercher_livre", "pas du json")])
        return ReponseLLM("Terminé.")


class ClientDoubleEcriture:
    """Faux modèle qui tente deux prolongations dans la même demande."""
    def __init__(self):
        self.tour = 0

    def completer(self, messages, outils=None, json_mode=False, modele=None):
        self.tour += 1
        if self.tour == 1:
            return ReponseLLM(None, [AppelLLM("p1", "prolonger_emprunt", '{"livre_id": 1}'),
                                     AppelLLM("p2", "prolonger_emprunt", '{"livre_id": 1}')])
        return ReponseLLM("Fait.")


def test_schemas_json_valides():
    assert len(SCHEMAS) >= 4
    for nom, s in SCHEMAS.items():
        assert s["type"] == "function" and s["function"]["name"] == nom
        assert s["function"]["parameters"]["type"] == "object"
        json.dumps(s)
    assert "UN SEUL mot-clé" in SCHEMAS["chercher_livre"]["function"]["description"]
    assert "accents" in SCHEMAS["chercher_livre"]["function"]["description"]


def test_outils_ecriture_seulement_si_action_et_identifiant():
    assert "prolonger_emprunt" in outils_autorises(Categorie.PROLONGATION, "E001")
    assert "prolonger_emprunt" not in outils_autorises(Categorie.PROLONGATION, None)
    assert "reserver_livre" not in outils_autorises(Categorie.PROLONGATION, "E001")
    assert "prolonger_emprunt" not in outils_autorises(Categorie.RECHERCHE_LIVRE, "E001")
    assert outils_autorises(Categorie.HORS_SUJET, "E001") == []


def test_max_tours(conn):
    client = ClientQuiBoucle()
    r = executer_agent(client, "python", Categorie.RECHERCHE_LIVRE, None, conn, max_tours=5)
    assert client.nb == 5 and not r.termine and len(r.appels) == 5


def test_outil_non_propose_et_arguments_invalides(conn):
    r = executer_agent(ClientMalveillant(), "Je cherche python", Categorie.RECHERCHE_LIVRE, "E001", conn)
    assert "non autorisé" in r.appels[0].resultat["erreur"]
    assert "invalides" in r.appels[1].resultat["erreur"]
    assert "JSON invalide" in r.appels[2].resultat["erreur"]
    # Aucune écriture : l'emprunt n'a pas été prolongé.
    assert conn.execute("SELECT nb_prolongations FROM emprunts WHERE livre_id = 1").fetchone()[0] == 0


def test_une_seule_ecriture_par_demande(conn):
    r = executer_agent(ClientDoubleEcriture(), "Prolonge Python", Categorie.PROLONGATION, "E001", conn)
    assert r.appels[0].resultat["succes"] is True
    assert "Une seule action" in r.appels[1].resultat["message"]
    assert r.reponse.startswith("Prolongation acceptée")


def test_agent_simule_prolongation(conn):
    r = executer_agent(ClientSimule(), "Prolonge mon emprunt de Python pour l'IA", Categorie.PROLONGATION, "E001", conn)
    assert [a.nom for a in r.appels] == ["chercher_livre", "prolonger_emprunt"]
    assert r.action["code"] == "prolongation_acceptee"


def test_recherche_insensible_aux_accents(conn):
    from bibliobot.base import chercher_livres
    assert chercher_livres(conn, "SECURITE")[0]["id"] == 10
    assert chercher_livres(conn, "réseaux") == chercher_livres(conn, "reseaux")


class ClientQuiTombeApresEcriture:
    """Le fournisseur tombe juste après une prolongation enregistrée."""
    def __init__(self):
        self.tour = 0

    def completer(self, messages, outils=None, json_mode=False, modele=None):
        from bibliobot.llm import ErreurFournisseur
        self.tour += 1
        if self.tour == 1:
            return ReponseLLM(None, [AppelLLM("p1", "prolonger_emprunt", '{"livre_id": 1}')])
        raise ErreurFournisseur("quota", "limite atteinte")


def test_panne_apres_ecriture_garde_le_resultat(conn):
    r = executer_agent(ClientQuiTombeApresEcriture(), "Prolonge Python", Categorie.PROLONGATION, "E001", conn)
    assert r.reponse.startswith("Prolongation acceptée") and r.action["code"] == "prolongation_acceptee"


def test_arguments_stricts_et_mot_cle_vide(conn):
    from bibliobot.outils import executer_outil
    auto = ["chercher_livre", "verifier_disponibilite"]
    assert "erreur" in executer_outil("verifier_disponibilite", '{"livre_id": true}', auto, conn, None)[1]
    assert "erreur" in executer_outil("verifier_disponibilite", '{"livre_id": 99999999999999999999}', auto, conn, None)[1]
    assert executer_outil("chercher_livre", '{"mot_cle": "___"}', auto, conn, None)[1]["nombre"] == 0
