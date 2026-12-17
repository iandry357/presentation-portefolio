"""Tests des règles de mise en page (K3c) : normalisation des clés, reconnaissance, association clé -> valeur,
règle [1] (valeur d'une clé sensible, séparation nette C1), règle [3] (retrait GLiNER dans la valeur d'une clé non
sensible), E1 (valeur étendue aux lignes placées sous la clé) et C2 (retrait GLiNER dans l'intitulé d'une clé)."""
import pytest

from ml.config import MISE_EN_PAGE_EXTENSION_LIGNES_MAX
from ml.detection.cles import normaliser_cle, reconnaitre
from ml.detection.contrat import Detection
from ml.detection.mise_en_page import (associations, cle_en_tete, detecter, filtrer_non_sensibles,
                                       separation_nette)
from ml.ocr import Ligne, document_ocr

LEXIQUE = {
    "version": "1",
    "generiques": [
        {"type": "contient", "motif": "telephone", "statut": "sensible", "code": "TELEPHONE"},
        {"type": "contient", "motif": "tel", "statut": "sensible", "code": "TELEPHONE"},
        {"type": "egal", "motif": "nom", "statut": "sensible", "code": "NOM"},
        {"type": "contient", "motif": "prenom", "statut": "sensible", "code": "PRENOM"},
    ],
    "cles": {
        "tel. portable": {"statut": "sensible", "code": "TELEPHONE"},
        "adresse du domicile": {"statut": "sensible", "code": "ADRESSE"},
        "nom de l'employeur": {"statut": "non_sensible", "code": None},
        "centre de (1)": {"statut": "non_sensible", "code": None},
    },
}
TAX = {"codes": {"NOM": {"famille": "nom"}, "PRENOM": {"famille": "nom"}, "TELEPHONE": {"famille": "contact"},
                 "ADRESSE": {"famille": "adresse"}}}


def _doc(*lignes):
    return document_ocr([Ligne(t, b, 1.0) for t, b in lignes])


def _valeurs(doc):
    return [(doc["texte"][d.debut:d.fin], d.code) for d in detecter(doc, TAX, LEXIQUE)]


def _det(doc, sous_texte, source, score=0.3, code="NOM"):
    debut = doc["texte"].index(sous_texte)
    return Detection(debut, debut + len(sous_texte), sous_texte, code, "nom", score, source)


def _gardes(doc, textes, etendre=True, retirer_cles=True):
    """Textes des détections GLiNER gardées par la règle [3]."""
    dets = [_det(doc, t, "gliner:gliner2_pii") for t in textes]
    return [d.texte for d in filtrer_non_sensibles(dets, doc, LEXIQUE, etendre=etendre, retirer_cles=retirer_cles)]


def test_normalisation_identique_au_pipeline():
    taxonomie = pytest.importorskip("pipeline.transformation.taxonomie")
    for t in ["Prénom* :", "Nom, prénom:", "Tél. portable", "  ADRESSE  du Domicile . ", "N° d’assuré"]:
        assert normaliser_cle(t) == taxonomie.normaliser_cle(t)


def test_reconnaitre():
    assert reconnaitre("Prénom* :", LEXIQUE) == ("sensible", "PRENOM", "contient")
    assert reconnaitre("Nom", LEXIQUE) == ("sensible", "NOM", "egal")
    assert reconnaitre("Adresse du domicile", LEXIQUE) == ("sensible", "ADRESSE", "cle")
    assert reconnaitre("Nombre de salariés", LEXIQUE) is None
    assert reconnaitre("vous pouvez également nous joindre aux numéros de téléphone suivants", LEXIQUE) is None


def test_cle_et_valeur_collees_par_l_ocr():
    doc = _doc(("Tél. portable06 56 74 38 99", [0, 0, 300, 20]))
    assert _valeurs(doc) == [("06 56 74 38 99", "TELEPHONE")]
    doc = _doc(("Adresse du domicile77 rue Colin", [0, 0, 300, 20]))
    assert _valeurs(doc) == [("77 rue Colin", "ADRESSE")]


def test_valeur_apres_deux_points():
    assert _valeurs(_doc(("Nom : Petit.", [0, 0, 120, 20]))) == [("Petit", "NOM")]


def test_contient_prend_la_cle_la_plus_courte():
    doc = _doc(("Prénom Marie", [0, 0, 120, 20]))
    (a,) = associations(doc, LEXIQUE)
    assert doc["texte"][a.cle[0]:a.cle[1]] == "Prénom" and doc["texte"][a.valeur[0]:a.valeur[1]] == "Marie"
    assert separation_nette(a, doc, ecart_min=None)


def test_valeur_sur_la_ligne_voisine_de_la_rangee():
    doc = _doc(("Nom :", [0, 0, 50, 20]), ("Petit", [100, 0, 150, 20]), ("Ville", [0, 40, 50, 60]))
    assert _valeurs(doc) == [("Petit", "NOM")]


def test_voisine_qui_est_une_cle_ignoree():
    doc = _doc(("Nom", [0, 0, 50, 20]), ("Prénom", [100, 0, 160, 20]))
    assert _valeurs(doc) == []


def test_cle_non_sensible_sans_detection():
    doc = _doc(("Nom de l'employeur : Durand", [0, 0, 300, 20]))
    assert _valeurs(doc) == []
    (a,) = associations(doc, LEXIQUE)
    assert a.statut == "non_sensible" and doc["texte"][a.valeur[0]:a.valeur[1]] == "Durand"


def test_valeur_trop_longue_ignoree_par_1_mais_associee():
    phrase = "Tél. : " + " ".join(["mot"] * 13)
    doc = _doc((phrase, [0, 0, 600, 20]))
    assert _valeurs(doc) == []
    assert len(associations(doc, LEXIQUE)) == 1


def test_ligne_sans_cle():
    assert cle_en_tete("Petit", LEXIQUE) is None


# ---------- C1 : séparation nette pour une clé « contient » ----------
def test_c1_ecart_d_une_espace_refuse():
    # prorata : 10 px par caractère, une espace = 10 px = 0,5 × hauteur (20 px) < 0,6
    assert _valeurs(_doc(("Prénom Marie", [0, 0, 120, 20]))) == []


def test_c1_ecart_large_accepte():
    doc = _doc(("Prénom", [0, 0, 60, 20]), ("Marie", [200, 0, 250, 20]))
    assert _valeurs(doc) == [("Marie", "PRENOM")]


def test_c1_valeur_sur_une_autre_ligne_ocr_acceptee():
    # deux lignes OCR de la même rangée, boîtes jointives (écart 0) : la séparation vient de l'OCR (C1′)
    doc = _doc(("Prénom", [0, 0, 60, 20]), ("Marie", [60, 0, 110, 20]))
    assert _valeurs(doc) == [("Marie", "PRENOM")]


def test_c1_deux_points_accepte():
    assert _valeurs(_doc(("Prénom : marie", [0, 0, 140, 20]))) == [("marie", "PRENOM")]


def test_c1_parenthese_refusee():
    assert _valeurs(_doc(("Téléphone (bureau)", [0, 0, 180, 20]))) == []
    assert _valeurs(_doc(("Téléphone : (bureau)", [0, 0, 200, 20]))) == []


def test_c1_sans_effet_sur_une_cle_connue():
    assert _valeurs(_doc(("Adresse du domicile 77 rue Colin", [0, 0, 320, 20]))) == [("77 rue Colin", "ADRESSE")]


# ---------- Règle [3] ----------
def test_retrait_gliner_dans_valeur_non_sensible():
    doc = _doc(("Nom de l'employeur : Durand", [0, 0, 300, 20]), ("Nom : Petit", [0, 40, 120, 60]))
    gliner_employeur = _det(doc, "Durand", "gliner:gliner2_pii")
    regle_employeur = _det(doc, "Durand", "regle:email", score=1.0)
    gliner_personne = _det(doc, "Petit", "gliner:gliner2_pii")
    garde = filtrer_non_sensibles([gliner_employeur, regle_employeur, gliner_personne], doc, LEXIQUE)
    assert garde == [regle_employeur, gliner_personne]


def test_retrait_plafonne_par_le_score():
    doc = _doc(("Nom de l'employeur : Durand", [0, 0, 300, 20]))
    forte = _det(doc, "Durand", "gliner:gliner2_pii", score=0.9)
    assert filtrer_non_sensibles([forte], doc, LEXIQUE, score_max=0.5) == [forte]
    assert filtrer_non_sensibles([forte], doc, LEXIQUE, score_max=1.0) == []


# ---------- C2 : GLiNER dans l'intitulé d'une clé reconnue ----------
def test_c2_gliner_sur_l_intitule_retire():
    doc = _doc(("Adresse du domicile", [0, 0, 200, 20]), ("77 rue Colin", [0, 25, 120, 45]))
    assert _gardes(doc, ["Adresse du domicile", "77 rue Colin"]) == ["77 rue Colin"]
    assert _gardes(doc, ["Adresse du domicile", "77 rue Colin"], retirer_cles=False) == [
        "Adresse du domicile", "77 rue Colin"]


def test_c2_detection_cle_plus_valeur_gardee():
    # « Prénom Marie » détecté d'un bloc : la moitié seulement dans l'intitulé (< 0,8) -> gardé
    doc = _doc(("Prénom Marie", [0, 0, 120, 20]))
    assert _gardes(doc, ["Prénom Marie"]) == ["Prénom Marie"]


# ---------- E1 : extension sous une clé non sensible ----------
def test_extension_liste_sous_la_cle():
    doc = _doc(("Centre de (1)", [0, 0, 120, 20]), ("Metz", [0, 25, 60, 45]), ("Nancy", [0, 50, 60, 70]))
    assert _gardes(doc, ["Metz", "Nancy"]) == []
    assert _gardes(doc, ["Metz", "Nancy"], etendre=False) == ["Metz", "Nancy"]


def test_extension_arretee_par_une_autre_cle():
    doc = _doc(("Nom de l'employeur", [0, 0, 200, 20]), ("Durand", [0, 25, 80, 45]),
               ("Nom : Petit", [0, 50, 120, 70]), ("Martin", [0, 75, 80, 95]))
    assert _gardes(doc, ["Durand", "Petit", "Martin"]) == ["Petit", "Martin"]


def test_extension_arretee_par_un_ecart_vertical():
    doc = _doc(("Centre de (1)", [0, 0, 120, 20]), ("Metz", [0, 25, 60, 45]), ("Petit", [0, 100, 60, 120]))
    assert _gardes(doc, ["Metz", "Petit"]) == ["Petit"]


def test_extension_hors_colonne():
    doc = _doc(("Centre de (1)", [0, 0, 120, 20]), ("Petit", [300, 25, 360, 45]))
    assert _gardes(doc, ["Petit"]) == ["Petit"]


def test_extension_plafonnee():
    n = MISE_EN_PAGE_EXTENSION_LIGNES_MAX + 2
    villes = [f"Ville{chr(ord('A') + k)}" for k in range(n)]
    doc = _doc(("Centre de (1)", [0, 0, 120, 20]), *[(v, [0, 25 * (k + 1), 80, 25 * (k + 1) + 20])
                                                      for k, v in enumerate(villes)])
    assert _gardes(doc, villes) == villes[-2:]


def test_extension_sans_effet_sur_une_cle_sensible():
    doc = _doc(("Nom", [0, 0, 50, 20]), ("Petit", [0, 25, 60, 45]))
    assert _valeurs(doc) == []
    assert _gardes(doc, ["Petit"]) == ["Petit"]


def test_extension_arretee_par_une_rangee_sans_ligne_dans_la_colonne(monkeypatch):
    # rangée du milieu occupée seulement hors colonne (formulaire en grille) : « Petit » appartient à la ligne suivante
    doc = _doc(("Centre de (1)", [0, 0, 120, 20]), ("Metz", [0, 25, 60, 45]), ("Hors", [300, 50, 360, 70]),
               ("Petit", [0, 72, 60, 92]))
    monkeypatch.setattr("ml.detection.mise_en_page.MISE_EN_PAGE_EXTENSION_RANGEES_CONTIGUES", True)
    assert _gardes(doc, ["Metz", "Petit"]) == ["Petit"]
    monkeypatch.setattr("ml.detection.mise_en_page.MISE_EN_PAGE_EXTENSION_RANGEES_CONTIGUES", False)
    assert _gardes(doc, ["Metz", "Petit"]) == []
