"""Tests de l'alignement : span -> mots OCR -> zones."""
from ml.alignement import mots_touches, zones
from ml.detection.contrat import Detection
from ml.ocr import Ligne, document_ocr


def _doc():
    # ligne 0 : « Nom : Jean Dupont » (17 caractères sur 170 px, 10 px par caractère) ; ligne 1 : « Paris »
    return document_ocr([Ligne("Nom : Jean Dupont", [0, 0, 170, 20], 1.0), Ligne("Paris", [0, 40, 50, 60], 1.0)])


def _det(doc, sous_texte, code="NOM"):
    debut = doc["texte"].index(sous_texte)
    return Detection(debut, debut + len(sous_texte), sous_texte, code, "nom", 0.9, "test")


def test_mots_touches_partiel():
    doc = _doc()
    assert mots_touches(_det(doc, "ean"), doc["mots"]) == [2]


def test_zone_reunit_les_mots_d_une_ligne():
    doc = _doc()
    (z,) = zones([_det(doc, "Jean Dupont")], doc["mots"], 0, 0)
    assert z.boite == (60.0, 0, 170.0, 20)


def test_zone_mot_entier():
    doc = _doc()
    (z,) = zones([_det(doc, "Dup")], doc["mots"], 0, 0)
    assert z.boite == (110.0, 0, 170.0, 20)


def test_zone_sur_deux_lignes():
    doc = _doc()
    zs = zones([_det(doc, "Dupont\nParis", "ADRESSE")], doc["mots"], 0, 0)
    assert sorted(z.boite for z in zs) == [(0.0, 40, 50.0, 60), (110.0, 0, 170.0, 20)]
    assert {z.code for z in zs} == {"ADRESSE"}


def test_marges():
    doc = _doc()
    (z,) = zones([_det(doc, "Jean")], doc["mots"], 2, 3)
    assert z.boite == (58.0, -3, 102.0, 23)


def test_sans_detection():
    assert zones([], _doc()["mots"], 0, 0) == []


def test_combler_l_ecart_entre_zones_voisines():
    doc = _doc()
    jean, dupont = _det(doc, "Jean"), _det(doc, "Dupont")
    zs = {z.texte if hasattr(z, "texte") else z.debut: z.boite for z in zones([jean, dupont], doc["mots"], 0, 0)}
    assert zs[jean.debut] == (60.0, 0, 110.0, 20)                    # s'étend jusqu'au début de « Dupont »
    assert zs[dupont.debut] == (110.0, 0, 170.0, 20)


def test_ne_pas_combler_si_un_mot_les_separe():
    doc = _doc()
    nom, jean = _det(doc, "Nom"), _det(doc, "Jean")                  # « : » reste lisible entre les deux
    zs = {z.debut: z.boite for z in zones([nom, jean], doc["mots"], 0, 0)}
    assert zs[nom.debut] == (0.0, 0, 30.0, 20)


def test_combler_desactivable():
    doc = _doc()
    jean, dupont = _det(doc, "Jean"), _det(doc, "Dupont")
    zs = {z.debut: z.boite for z in zones([jean, dupont], doc["mots"], 0, 0, combler=False)}
    assert zs[jean.debut] == (60.0, 0, 100.0, 20)
