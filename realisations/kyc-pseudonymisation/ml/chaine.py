"""Chaîne de service (cahier, section 5) : image -> OCR [2] -> détection [3] -> alignement [4] -> pseudonymes [5]
-> rendu [6] -> contrôle [7]. Modèles chargés une fois (Chaine) ; detections_service est la configuration retenue
en K2 / K3c, partagée avec le banc niveau B (scripts/evaluer_niveau_b.py) : une seule définition.
Les sorties exposées (entites, controle) ne contiennent aucun texte lu : codes, pseudonymes, scores et boîtes."""
import time
from dataclasses import dataclass

from PIL import Image

from ml.alignement import Zone
from ml.alignement import zones as calculer_zones
from ml.config import (CONTROLE_ACTIF, GLINER_MODELE, GLINER_SEUIL, MISE_EN_PAGE_ACTIVE, MISE_EN_PAGE_RETRAIT_ACTIF,
                       MISE_EN_PAGE_RETRAIT_SCORE_MAX, RENDU_MARGE_X, RENDU_MARGE_Y)
from ml.controle import controler
from ml.detection.contrat import Detection
from ml.detection.mise_en_page import detecter as detecter_mise_en_page
from ml.detection.mise_en_page import filtrer_non_sensibles
from ml.detection.regles import detecter as detecter_regles
from ml.fusion.union import fusionner
from ml.ocr import lire_document
from ml.pseudonymisation import Registre
from ml.rendu import masque, rendre
from ml.taxonomie import charger_taxonomie


def detections_service(doc_ocr: dict, gliner: list[Detection], tax: dict) -> list[Detection]:
    """Configuration retenue en K2 : règles ∪ GLiNER au seuil de service ; K3c : GLiNER filtré par la règle [3]
    (valeurs de clés non sensibles), ∪ règle de mise en page [1] ; fusion par union."""
    texte = doc_ocr["texte"]
    gl = [g for g in gliner if g.score >= GLINER_SEUIL]
    if MISE_EN_PAGE_RETRAIT_ACTIF:
        gl = filtrer_non_sensibles(gl, doc_ocr, score_max=MISE_EN_PAGE_RETRAIT_SCORE_MAX)
    brutes = detecter_regles(texte, tax) + gl
    if MISE_EN_PAGE_ACTIVE:
        brutes += detecter_mise_en_page(doc_ocr, tax)
    return fusionner(texte, brutes)


def _boite(z: Zone) -> list[float]:
    return [round(v, 1) for v in z.boite]


@dataclass
class ResultatPage:
    image: Image.Image                          # image pseudonymisée
    zones: list[Zone]                           # aplats (contiennent les spans du texte OCR, pas le texte)
    etiquettes: dict[tuple[int, int], str]      # (debut, fin) -> pseudonyme
    alertes: list[Zone] | None                  # boîtes des détections résiduelles du contrôle ; None sans contrôle
    temps: dict[str, float]

    def entites(self) -> list[dict]:
        """Une entrée par détection masquée : pseudonyme, code, famille, score, source, boîtes (une par ligne OCR)."""
        par_span = {}
        for z in self.zones:
            e = par_span.setdefault((z.debut, z.fin), {
                "pseudonyme": self.etiquettes.get((z.debut, z.fin), z.code), "code": z.code, "famille": z.famille,
                "score": z.score, "source": z.source, "boites": []})
            e["boites"].append(_boite(z))
        return list(par_span.values())

    def controle(self) -> dict | None:
        if self.alertes is None:
            return None
        return {"alertes": len(self.alertes),
                "zones": [{"code": z.code, "famille": z.famille, "score": z.score, "boite": _boite(z)}
                          for z in self.alertes]}


class Chaine:
    """moteur : objet avec lire(image) -> [Ligne] (MoteurOCR) ; gliner : objet avec detecter(texte, seuil)
    -> [Detection] (DetecteurGliner). Créés ici par défaut ; injectables pour les tests."""

    def __init__(self, moteur=None, gliner=None, tax: dict | None = None):
        self.tax = tax or charger_taxonomie()
        if moteur is None:
            from ml.ocr import MoteurOCR
            moteur = MoteurOCR()
        if gliner is None:
            from ml.detection.gliner import DetecteurGliner
            gliner = DetecteurGliner(GLINER_MODELE, self.tax)
        self.moteur, self.gliner = moteur, gliner

    def detecter(self, doc_ocr: dict) -> list[Detection]:
        return detections_service(doc_ocr, self.gliner.detecter(doc_ocr["texte"], GLINER_SEUIL), self.tax)

    def traiter(self, image: Image.Image, registre: Registre, controle: bool = CONTROLE_ACTIF) -> ResultatPage:
        """Une page ; le registre (dossier) reçoit les nouveaux pseudonymes, à sauver par l'appelant."""
        image = image.convert("RGB")
        temps, t0 = {}, time.perf_counter()

        t = time.perf_counter()
        doc_ocr = lire_document(self.moteur, image)
        temps["ocr_s"] = round(time.perf_counter() - t, 3)

        t = time.perf_counter()
        detections = self.detecter(doc_ocr)
        temps["detection_s"] = round(time.perf_counter() - t, 3)

        t = time.perf_counter()
        zs = calculer_zones(detections, doc_ocr["mots"], RENDU_MARGE_X, RENDU_MARGE_Y)
        visibles = {(z.debut, z.fin) for z in zs}                 # détection sans mot OCR touché : pas de pseudonyme
        etiquettes = registre.etiquettes([d for d in detections if (d.debut, d.fin) in visibles])
        rendu = rendre(image, zs, etiquettes=etiquettes)
        temps["rendu_s"] = round(time.perf_counter() - t, 3)

        alertes = None
        if controle:
            t = time.perf_counter()
            alertes = controler(rendu, masque(zs, *image.size), self.moteur, self.detecter).zones
            temps["controle_s"] = round(time.perf_counter() - t, 3)

        temps["total_s"] = round(time.perf_counter() - t0, 3)
        return ResultatPage(rendu, zs, etiquettes, alertes, temps)
