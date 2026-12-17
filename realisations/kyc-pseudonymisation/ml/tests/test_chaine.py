"""Tests de la chaîne de service (K4c) avec moteur OCR et GLiNER factices (ni RapidOCR ni modèle) :
pseudonymes cohérents entre pages d'un dossier, contrôle optionnel, aucune valeur en clair dans les sorties.
Prorata : 10 px par caractère."""
import json

from PIL import Image

from ml.chaine import Chaine
from ml.detection.contrat import Detection
from ml.ocr import Ligne
from ml.pseudonymisation import Registre

PAGE = [Ligne("Nom : Martin", [0, 0, 120, 20], 1.0)]          # « Martin » : 60-120 px
FUITE = [Ligne("Martin", [200, 0, 260, 20], 1.0)]              # relu hors aplat au contrôle


class _Moteur:
    """Renvoie les lectures dans l'ordre des appels (page, puis image rendue au contrôle), la dernière ensuite."""

    def __init__(self, *lectures):
        self.lectures, self.appels = list(lectures), 0

    def lire(self, image):
        self.appels += 1
        return self.lectures[min(self.appels, len(self.lectures)) - 1]


class _Gliner:
    def detecter(self, texte, seuil):
        i = texte.find("Martin")
        return [] if i < 0 else [Detection(i, i + 6, "Martin", "NOM", "nom", 0.9, "gliner:factice")]


def _image():
    return Image.new("RGB", (300, 40), (255, 255, 255))


def test_page_pseudonymisee_sans_valeur_en_clair():
    r = Chaine(_Moteur(PAGE), _Gliner()).traiter(_image(), Registre(), controle=False)
    entites = r.entites()
    assert [e["pseudonyme"] for e in entites] == ["NOM_1"]
    assert "Martin" not in json.dumps(entites) and "texte" not in entites[0]
    assert r.alertes is None and r.controle() is None
    assert "controle_s" not in r.temps and r.temps["total_s"] >= 0
    assert r.image.size == (300, 40)


def test_meme_dossier_meme_pseudonyme_sur_deux_pages():
    registre = Registre()
    chaine = Chaine(_Moteur(PAGE), _Gliner())
    chaine.traiter(_image(), registre, controle=False)
    r = chaine.traiter(_image(), registre, controle=False)
    assert [e["pseudonyme"] for e in r.entites()] == ["NOM_1"]
    (entree,) = registre.entrees.values()
    assert entree.variantes == ["Martin"]


def test_controle_sans_alerte_quand_tout_est_masque():
    moteur = _Moteur(PAGE)
    r = Chaine(moteur, _Gliner()).traiter(_image(), Registre(), controle=True)
    assert moteur.appels == 2                                   # lecture de la page puis re-OCR du rendu
    assert r.controle() == {"alertes": 0, "zones": []}
    assert "controle_s" in r.temps


def test_alerte_du_controle_sans_valeur_en_clair():
    r = Chaine(_Moteur(PAGE, FUITE), _Gliner()).traiter(_image(), Registre(), controle=True)
    c = r.controle()
    assert c["alertes"] == 1 and c["zones"][0]["code"] == "NOM"
    assert c["zones"][0]["boite"] == [200.0, 0, 260.0, 20]
    assert "Martin" not in json.dumps(c)
