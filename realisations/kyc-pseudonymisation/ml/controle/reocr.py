"""Contrôle (cahier, section 5, étape [7]) : re-OCR de l'image rendue, mots relus sur un aplat écartés (étiquettes
« [CODE] », restes d'aplat), détection sur le texte relu ; les détections résiduelles sont des alertes de fuite.
Fonctionne sans vérité terrain (rapport de contrôle du service) ; la chaîne de détection est passée en paramètre."""
import math
import re
from dataclasses import dataclass
from typing import Callable

import numpy as np

from ml.alignement import Zone
from ml.alignement import zones as calculer_zones
from ml.config import CONTROLE_SEUIL_APLAT
from ml.detection.contrat import Detection
from ml.ocr import Ligne, decouper, document_ocr

ETIQUETTE = re.compile(r"\[[A-Z0-9_]*\]?")  # étiquette du rendu (« [NOM] », « [NOM_1] » depuis K4a), éventuellement
                                            # tronquée par l'OCR (« [VII »)


@dataclass
class ResultatControle:
    doc_ocr: dict                   # document relu, hors aplats
    alertes: list[Detection]        # détections résiduelles sur le texte relu
    zones: list[Zone]               # boîtes des alertes (sans marge ni comblement)
    mots_ecartes: int               # mots relus sur un aplat, écartés


def part_masquee(m: np.ndarray, boite) -> float:
    """Part de la boîte (pixels entiers, bornée à l'image) couverte par le masque."""
    h, w = m.shape
    x0, y0 = max(0, math.floor(boite[0])), max(0, math.floor(boite[1]))
    x1, y1 = min(w, math.ceil(boite[2])), min(h, math.ceil(boite[3]))
    if x1 <= x0 or y1 <= y0:
        return 0.0
    return float(m[y0:y1, x0:x1].mean())


def isoler_etiquettes(l: Ligne) -> Ligne:
    """C3 : une étiquette « [CODE] » relue collée à un intitulé (« Ville:[VILLE] ») devient un mot distinct ; la ligne
    est alors redécoupée au prorata des caractères (le découpage ne concorde plus avec celui de RapidOCR)."""
    if not ETIQUETTE.search(l.texte):
        return l
    texte = re.sub(r"\s+", " ", ETIQUETTE.sub(lambda e: f" {e.group()} ", l.texte)).strip()
    return Ligne(texte, l.boite, l.score, None)


def lignes_hors_aplats(lignes: list[Ligne], m: np.ndarray,
                       seuil: float = CONTROLE_SEUIL_APLAT) -> tuple[list[Ligne], int]:
    """Isole les étiquettes (C3), puis écarte les mots relus couverts à au moins `seuil` par le masque ; une ligne
    amputée est recomposée avec ses mots restants (texte joint par une espace, boîte englobante, mots positionnés),
    une ligne vide est écartée. Renvoie (lignes, nombre de mots écartés)."""
    sortie, ecartes = [], 0
    for l in map(isoler_etiquettes, lignes):
        mots = decouper(l)
        gardes = [mot for mot in mots if part_masquee(m, mot["boite"]) < seuil]
        ecartes += len(mots) - len(gardes)
        if not gardes:
            continue
        if len(gardes) == len(mots):
            sortie.append(l)
            continue
        boite = [min(g["boite"][0] for g in gardes), l.boite[1], max(g["boite"][2] for g in gardes), l.boite[3]]
        sortie.append(Ligne(" ".join(g["texte"] for g in gardes), boite, l.score,
                            tuple((g["texte"], g["boite"]) for g in gardes)))
    return sortie, ecartes


def controler(image, m: np.ndarray, moteur, detecter: Callable[[dict], list[Detection]],
              seuil: float = CONTROLE_SEUIL_APLAT) -> ResultatControle:
    """image : image rendue (chemin, tableau ou PIL, comme MoteurOCR.lire) ; m : masque des aplats de ce rendu ;
    detecter : document OCR -> détections (même chaîne que pour la pseudonymisation)."""
    lignes, ecartes = lignes_hors_aplats(moteur.lire(image), m, seuil)
    doc = document_ocr(lignes)
    alertes = detecter(doc)
    return ResultatControle(doc, alertes, calculer_zones(alertes, doc["mots"], 0, 0, combler=False), ecartes)
