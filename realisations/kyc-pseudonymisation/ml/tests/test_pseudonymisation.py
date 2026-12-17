"""Tests de la pseudonymisation (K4a) : cohérence par (famille, valeur normalisée), compteur par code,
ordre de lecture, export / import de la table de correspondance."""
import json

import pytest

from ml.detection.contrat import Detection
from ml.pseudonymisation import Registre, normaliser

FAMILLES = {"NOM": "nom", "PRENOM": "nom", "VILLE": "adresse", "DATE_NAISSANCE": "date",
            "TELEPHONE": "contact", "EMAIL": "contact", "IBAN": "identifiant"}


def _d(texte, code, debut=0):
    return Detection(debut, debut + len(texte), texte, code, FAMILLES[code], 0.9, "test")


def test_meme_valeur_meme_pseudonyme_malgre_casse_et_accents():
    r = Registre()
    assert r.pseudonyme(_d("Hélène", "PRENOM")) == "PRENOM_1"
    assert r.pseudonyme(_d("HELENE", "PRENOM")) == "PRENOM_1"
    assert r.pseudonyme(_d(" hélène. ", "PRENOM")) == "PRENOM_1"


def test_valeurs_distinctes_compteur_par_code():
    r = Registre()
    assert [r.pseudonyme(_d(t, c)) for t, c in
            [("Martin", "NOM"), ("Dupont", "NOM"), ("Léa", "PRENOM"), ("Martin", "NOM"), ("Paul", "PRENOM")]] \
        == ["NOM_1", "NOM_2", "PRENOM_1", "NOM_1", "PRENOM_2"]


def test_confusion_nom_prenom_meme_famille_meme_pseudonyme():
    r = Registre()
    assert r.pseudonyme(_d("Martin", "NOM")) == "NOM_1"
    assert r.pseudonyme(_d("MARTIN", "PRENOM")) == "NOM_1"
    assert "PRENOM" not in r.compteurs


def test_correspondance_exacte_pas_d_inclusion():
    r = Registre()
    assert r.pseudonyme(_d("Marie Martin", "NOM")) == "NOM_1"
    assert r.pseudonyme(_d("Martin", "NOM")) == "NOM_2"


def test_normalisation_par_famille():
    assert normaliser("+33 6 12 34 56 78", "TELEPHONE", "contact") == "0612345678"
    assert normaliser("0033612345678", "TELEPHONE", "contact") == "0612345678"
    assert normaliser("06.12.34.56.78", "TELEPHONE", "contact") == "0612345678"
    assert normaliser("Jean.Dupont @Mail.fr", "EMAIL", "contact") == "jean.dupont@mail.fr"
    assert normaliser("12/03/1980", "DATE_NAISSANCE", "date") == normaliser("12.03.1980", "DATE_NAISSANCE", "date")
    assert normaliser("fr76 3000 6000", "IBAN", "identifiant") == "FR7630006000"
    assert normaliser("Saint-Étienne", "VILLE", "adresse") == "saint etienne"
    assert normaliser("--", "NOM", "nom") == "--"          # rien d'utile : texte brut, pas de fusion avec « - »


def test_meme_texte_familles_differentes_pseudonymes_distincts():
    r = Registre()
    assert r.pseudonyme(_d("Paris", "NOM")) == "NOM_1"
    assert r.pseudonyme(_d("Paris", "VILLE")) == "VILLE_1"


def test_etiquettes_dans_l_ordre_de_lecture():
    r = Registre()
    dets = [_d("Dupont", "NOM", debut=30), _d("Martin", "NOM", debut=5)]
    assert r.etiquettes(dets) == {(5, 11): "NOM_1", (30, 36): "NOM_2"}


def test_variantes_conservees_sans_doublon():
    r = Registre()
    for t in ["Martin", "MARTIN", "Martin"]:
        r.pseudonyme(_d(t, "NOM"))
    (e,) = r.entrees.values()
    assert e.variantes == ["Martin", "MARTIN"]


def test_export_import_aller_retour_dossier():
    r = Registre()
    r.pseudonyme(_d("Martin", "NOM"))
    r.pseudonyme(_d("Dupont", "NOM"))
    table = json.loads(json.dumps(r.exporter()))          # sérialisable en JSON
    suite = Registre.importer(table)                      # page suivante du même dossier
    assert suite.pseudonyme(_d("MARTIN", "NOM")) == "NOM_1"
    assert suite.pseudonyme(_d("Durand", "NOM")) == "NOM_3"
    assert suite.exporter()["entrees"][0]["variantes"] == ["Martin", "MARTIN"]


def test_import_refuse_une_autre_taxonomie():
    table = Registre().exporter()
    table["taxonomie"] = "0"
    with pytest.raises(ValueError):
        Registre.importer(table)
