"""Tests de la fusion (union, score max en cas de chevauchement)."""
from ml.detection.contrat import Detection
from ml.fusion.union import fusionner

TEXTE = "Jean Dupont habite 12 rue des Lilas"


def det(debut, fin, code, score, source):
    return Detection(debut, fin, TEXTE[debut:fin], code, "nom", score, source)


def test_chevauchement_regroupe_au_meilleur_score():
    r = fusionner(TEXTE, [det(0, 4, "PRENOM", 0.6, "gliner:a"), det(0, 11, "NOM", 0.9, "gliner:b")])
    assert len(r) == 1
    assert (r[0].debut, r[0].fin, r[0].texte, r[0].code, r[0].score) == (0, 11, "Jean Dupont", "NOM", 0.9)
    assert r[0].source == "gliner:a+gliner:b"


def test_disjoints_conserves():
    r = fusionner(TEXTE, [det(19, 35, "ADRESSE", 0.8, "x"), det(0, 4, "PRENOM", 0.7, "y")])
    assert [(d.debut, d.fin) for d in r] == [(0, 4), (19, 35)]


def test_chaine_transitive():
    r = fusionner(TEXTE, [det(0, 6, "PRENOM", 0.5, "x"), det(5, 12, "NOM", 0.7, "y"), det(11, 18, "NOM", 0.6, "z")])
    assert [(d.debut, d.fin, d.code) for d in r] == [(0, 18, "NOM")]


def test_contigus_non_fusionnes():
    r = fusionner(TEXTE, [det(0, 4, "PRENOM", 0.9, "x"), det(4, 11, "NOM", 0.9, "y")])
    assert len(r) == 2