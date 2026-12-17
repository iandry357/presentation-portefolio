"""Tests de la seconde passe (K4d) : sélection des alertes du contrôle selon la variante.
Zones et détections factices ; aplat de la première passe à x 100-200, rangée y 0-20 (hauteur 20 px)."""
import pytest

from ml.alignement import Zone
from ml.controle import selectionner
from ml.detection.contrat import Detection


def _det(debut, fin, score=0.3, source="gliner:factice"):
    return Detection(debut, fin, "x" * (fin - debut), "NOM", "nom", score, source)


def _zone(boite, d):
    return Zone(tuple(float(v) for v in boite), d.code, d.famille, d.score, d.source, d.debut, d.fin)


PASSE1 = [Zone((100.0, 0.0, 200.0, 20.0), "ADRESSE", "adresse", 0.9, "gliner:factice", 0, 10)]
COLLEE = _det(0, 2)                                                       # même rangée, à 10 px de l'aplat
LOIN = _det(5, 8, score=0.8, source="regle:cle_valeur_cle")               # même rangée, à 100 px
AUTRE_RANGEE = _det(10, 14, score=0.6, source="gliner:factice+regle:email")  # collée en x, rangée du dessous
ALERTES = [COLLEE, LOIN, AUTRE_RANGEE]
ZONES = [_zone((210, 0, 240, 20), COLLEE), _zone((300, 0, 340, 20), LOIN), _zone((200, 40, 260, 60), AUTRE_RANGEE)]


def test_aucune_et_toutes():
    assert selectionner(ALERTES, ZONES, PASSE1, "aucune") == []
    assert selectionner(ALERTES, ZONES, PASSE1, "toutes") == ALERTES


def test_adjacentes_meme_rangee_et_proche():
    assert selectionner(ALERTES, ZONES, PASSE1, "adjacentes") == [COLLEE]


def test_adjacentes_ecart_elargi():
    # écart de 100 px ≤ 6 × 20 px : LOIN retenue ; AUTRE_RANGEE toujours écartée (aucun recouvrement vertical)
    assert selectionner(ALERTES, ZONES, PASSE1, "adjacentes", ecart_max=6.0) == [COLLEE, LOIN]


def test_adjacentes_recouvrement_vertical():
    decalee = _det(20, 24)
    zones = [_zone((210, 12, 240, 32), decalee)]                          # 8 px sur 20 recouverts : 0,4
    assert selectionner([decalee], zones, PASSE1, "adjacentes") == []
    assert selectionner([decalee], zones, PASSE1, "adjacentes", recouvrement_y=0.3) == [decalee]


def test_adjacentes_une_ligne_sur_deux_suffit():
    double = _det(30, 50)
    zones = [_zone((600, 100, 700, 120), double), _zone((80, 0, 95, 20), double)]   # 2e ligne : 5 px à gauche
    assert selectionner([double], zones, PASSE1, "adjacentes") == [double]


def test_adjacentes_sans_premiere_passe():
    assert selectionner(ALERTES, ZONES, [], "adjacentes") == []


def test_regles():
    assert selectionner(ALERTES, ZONES, PASSE1, "regles") == [LOIN, AUTRE_RANGEE]


def test_score():
    assert selectionner(ALERTES, ZONES, PASSE1, "score", score_min=0.5) == [LOIN, AUTRE_RANGEE]
    assert selectionner(ALERTES, ZONES, PASSE1, "score", score_min=0.7) == [LOIN]


def test_variante_inconnue():
    with pytest.raises(ValueError):
        selectionner(ALERTES, ZONES, PASSE1, "inconnue")
