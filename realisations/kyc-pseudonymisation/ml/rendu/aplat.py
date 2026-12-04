"""Rendu V1 (cahier, section 5, étape [6]) : aplat opaque sur chaque zone, étiquette « [CODE] » si elle tient.
Le masque en pixels est l'empreinte exacte du rendu : il sert aussi à la mesure du niveau B."""
import math

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from ml.alignement import Zone
from ml.config import RENDU_COULEUR, RENDU_COULEUR_ETIQUETTE, RENDU_ETIQUETTE, RENDU_ETIQUETTE_HAUTEUR


def _entiers(boite, largeur: int, hauteur: int) -> tuple[int, int, int, int]:
    """Boîte en pixels entiers, élargie vers l'extérieur et bornée à l'image ; convention [x0, x1[ x [y0, y1[."""
    x0, y0, x1, y1 = boite
    return (max(0, math.floor(x0)), max(0, math.floor(y0)), min(largeur, math.ceil(x1)), min(hauteur, math.ceil(y1)))


def masque(zones: list[Zone], largeur: int, hauteur: int) -> np.ndarray:
    """Tableau booléen (hauteur, largeur) : vrai sous un aplat."""
    m = np.zeros((hauteur, largeur), dtype=bool)
    for z in zones:
        x0, y0, x1, y1 = _entiers(z.boite, largeur, hauteur)
        if x1 > x0 and y1 > y0:
            m[y0:y1, x0:x1] = True
    return m


def _police(taille: int):
    try:
        return ImageFont.load_default(size=taille)
    except TypeError:                   # Pillow < 10.1 : police bitmap de taille fixe
        return ImageFont.load_default()


def rendre(image: Image.Image, zones: list[Zone], etiquette: bool = RENDU_ETIQUETTE,
           etiquettes: dict[tuple[int, int], str] | None = None) -> Image.Image:
    """Copie de l'image avec un aplat sur chaque zone (mêmes pixels que `masque`).
    etiquettes : {(debut, fin) -> pseudonyme} (Registre.etiquettes, K4a) ; sinon, ou span absent, « [CODE] »."""
    sortie = image.convert("RGB")
    dessin = ImageDraw.Draw(sortie)
    largeur, hauteur = sortie.size
    for z in zones:
        x0, y0, x1, y1 = _entiers(z.boite, largeur, hauteur)
        if x1 <= x0 or y1 <= y0:
            continue
        dessin.rectangle([x0, y0, x1 - 1, y1 - 1], fill=RENDU_COULEUR)
        if etiquette:
            texte = f"[{(etiquettes or {}).get((z.debut, z.fin), z.code)}]"
            police = _police(max(8, int((y1 - y0) * RENDU_ETIQUETTE_HAUTEUR)))
            g = dessin.textbbox((0, 0), texte, font=police)
            if g[2] - g[0] <= x1 - x0 and g[3] - g[1] <= y1 - y0:
                y = y0 + (y1 - y0 - (g[3] - g[1])) / 2 - g[1]
                dessin.text((x0 + 1 - g[0], y), texte, fill=RENDU_COULEUR_ETIQUETTE, font=police)
    return sortie
