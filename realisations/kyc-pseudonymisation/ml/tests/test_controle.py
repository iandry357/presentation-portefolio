"""Tests du contrôle (K3d-1) : mots relus sur un aplat écartés, lignes recomposées, alertes sur le texte restant.
Moteur OCR et détection factices (ni RapidOCR ni GLiNER). Prorata : 10 px par caractère."""
import numpy as np

from ml.controle import controler, lignes_hors_aplats
from ml.detection.contrat import Detection
from ml.ocr import Ligne

LIGNES = [
    Ligne("Nom : [NOM]", [0, 0, 110, 20], 1.0),      # « [NOM] » : 60-110 px, sur l'aplat
    Ligne("[PRENOM]", [200, 0, 280, 20], 1.0),       # entièrement sur l'aplat
    Ligne("Dupont", [300, 0, 360, 20], 1.0),         # fragment au bord : 20 px sur 60 masqués
]


def _masque():
    m = np.zeros((30, 400), dtype=bool)
    m[0:20, 55:115] = True
    m[0:20, 195:285] = True
    m[0:20, 300:320] = True
    return m


class _Moteur:
    def lire(self, image):
        return LIGNES


def test_mots_sur_aplat_ecartes_et_lignes_recomposees():
    lignes, ecartes = lignes_hors_aplats(LIGNES, _masque())
    assert ecartes == 2
    assert [l.texte for l in lignes] == ["Nom :", "Dupont"]
    assert lignes[0].boite == [0.0, 0, 50.0, 20]


def test_ligne_intacte_inchangee():
    lignes, ecartes = lignes_hors_aplats([LIGNES[2]], np.zeros((30, 400), dtype=bool))
    assert ecartes == 0 and lignes == [LIGNES[2]]


def test_controle_alerte_sur_le_texte_restant():
    vus = []

    def detecter(doc):
        vus.append(doc["texte"])
        debut = doc["texte"].index("Dupont")
        return [Detection(debut, debut + 6, "Dupont", "NOM", "nom", 0.9, "gliner:factice")]

    r = controler("image", _masque(), _Moteur(), detecter)
    assert "[" not in vus[0] and "Dupont" in vus[0]
    assert r.mots_ecartes == 2
    assert [a.texte for a in r.alertes] == ["Dupont"]
    (z,) = r.zones
    assert z.boite == (300.0, 0, 360.0, 20)


def test_controle_sans_alerte():
    r = controler("image", _masque(), _Moteur(), lambda doc: [])
    assert r.alertes == [] and r.zones == []


def test_etiquette_collee_a_l_intitule_isolee():
    # « Ville:[VILLE] » relu en un mot : redécoupé en « Ville: » (0-56 px) et « [VILLE] » (65-130 px, sur l'aplat)
    m = np.zeros((30, 200), dtype=bool)
    m[0:20, 60:135] = True
    lignes, ecartes = lignes_hors_aplats([Ligne("Ville:[VILLE]", [0, 0, 130, 20], 1.0)], m)
    assert ecartes == 1 and [l.texte for l in lignes] == ["Ville:"]
    lignes, _ = lignes_hors_aplats([Ligne("Adresse[VII", [0, 0, 120, 20], 1.0)], np.zeros((30, 200), dtype=bool))
    assert lignes[0].texte == "Adresse [VII"


def test_etiquette_numerotee_isolee():
    # K4a : « Nom:[NOM_12] » redécoupé en « Nom: » (0-37 px) et « [NOM_12] » (46-120 px, sur l'aplat)
    m = np.zeros((30, 200), dtype=bool)
    m[0:20, 45:135] = True
    lignes, ecartes = lignes_hors_aplats([Ligne("Nom:[NOM_12]", [0, 0, 120, 20], 1.0)], m)
    assert ecartes == 1 and [l.texte for l in lignes] == ["Nom:"]
