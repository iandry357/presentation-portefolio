"""Découpage d'une ligne OCR en mots. Position horizontale de chaque mot : celle fournie par la reconnaissance
RapidOCR (K3b, levier B) quand son découpage concorde avec celui du texte de la ligne, sinon au prorata de la position
en caractères (K3a : largeur de caractère supposée uniforme, imprécise quand la ligne mêle polices et grands espaces).
La hauteur reste celle de la ligne (la détection par ligne couvre mieux les valeurs : 0,97 contre 0,83 en K0)."""
import re

from ml.ocr.moteur import Ligne


def decouper(ligne: Ligne) -> list[dict]:
    """[{texte, boite, debut_ligne, fin_ligne, source}] ; positions relatives au texte de la ligne."""
    jetons = list(re.finditer(r"\S+", ligne.texte))
    x0, y0, x1, y1 = ligne.boite
    if ligne.mots and [t for t, _ in ligne.mots] == [m.group() for m in jetons]:
        return [{"texte": m.group(), "boite": [round(b[0], 1), y0, round(b[2], 1), y1],
                 "debut_ligne": m.start(), "fin_ligne": m.end(), "source": "rapidocr"}
                for m, (_, b) in zip(jetons, ligne.mots)]
    n = len(ligne.texte)
    pas = (x1 - x0) / n if n else 0.0
    return [{"texte": m.group(), "boite": [round(x0 + m.start() * pas, 1), y0, round(x0 + m.end() * pas, 1), y1],
             "debut_ligne": m.start(), "fin_ligne": m.end(), "source": "prorata"}
            for m in jetons]
