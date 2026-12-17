"""Détection GLiNER zero-shot : un adaptateur par bibliothèque (gliner, gliner2), même sortie au contrat commun.
Étiquettes = champ « gliner » de la taxonomie ; textes longs découpés en fenêtres de mots avec recouvrement."""
import re
from typing import Callable

from ml.config import (GLINER_ALNUM_MIN, GLINER_CHIFFRES_MIN, GLINER_DEVICE, GLINER_FENETRE_MOTS, GLINER_GARDE_FOU,
                       GLINER_MODELES, GLINER_RECOUVREMENT_MOTS)
from ml.detection.contrat import Detection
from ml.taxonomie import charger_taxonomie

Brut = tuple[int, int, str, float]     # début, fin, étiquette GLiNER, score (relatifs au texte reçu)


# ---------- Fenêtres (sans modèle, testables) ----------
def fenetres(texte: str, taille: int = GLINER_FENETRE_MOTS,
             recouvrement: int = GLINER_RECOUVREMENT_MOTS) -> list[tuple[int, int]]:
    """Fenêtres de `taille` unités se recouvrant de `recouvrement` unités ; bornes en caractères.
    Unités comptées comme GLiNER (mots et ponctuation séparés), pour rester sous son max_len (384)."""
    mots = [m.span() for m in re.finditer(r"\w+(?:[-_]\w+)*|\S", texte)]
    if len(mots) <= taille:
        return [(0, len(texte))]
    pas = taille - recouvrement
    bornes = []
    for i in range(0, len(mots), pas):
        j = min(i + taille, len(mots))
        bornes.append((mots[i][0], mots[j - 1][1]))
        if j == len(mots):
            break
    return bornes


def dedoublonner(bruts: list[Brut]) -> list[Brut]:
    """Même span et même étiquette vus dans deux fenêtres : garde le meilleur score."""
    meilleurs = {}
    for d, f, etiquette, score in bruts:
        if score > meilleurs.get((d, f, etiquette), -1.0):
            meilleurs[(d, f, etiquette)] = score
    return sorted(((d, f, e, s) for (d, f, e), s in meilleurs.items()), key=lambda x: (x[0], x[1]))


def garde_fou_format(detections: list[Detection]) -> list[Detection]:
    """Écarte les identifiants trop courts proposés par GLiNER (« 120 », « 45,00 »)."""
    def garde(d: Detection) -> bool:
        alnum = sum(c.isalnum() for c in d.texte)
        chiffres = sum(c.isdigit() for c in d.texte)
        return alnum >= GLINER_ALNUM_MIN.get(d.code, 0) and chiffres >= GLINER_CHIFFRES_MIN.get(d.code, 0)
    return [d for d in detections if garde(d)]


# ---------- Adaptateurs : (texte, étiquettes, seuil) -> [Brut] ----------
def _device() -> str:
    if GLINER_DEVICE != "auto":
        return GLINER_DEVICE
    try:
        import torch
        return "cuda" if torch.cuda.is_available() else "cpu"
    except ImportError:
        return "cpu"


def _charger_gliner(modele_id: str, device: str) -> Callable[[str, list, float], list[Brut]]:
    from gliner import GLiNER
    modele = GLiNER.from_pretrained(modele_id).to(device)

    def predire(texte, etiquettes, seuil):
        return [(e["start"], e["end"], e["label"], float(e["score"]))
                for e in modele.predict_entities(texte, etiquettes, threshold=seuil)]
    return predire


def _charger_gliner2(modele_id: str, device: str) -> Callable[[str, list, float], list[Brut]]:
    from gliner2 import GLiNER2
    modele = GLiNER2.from_pretrained(modele_id)
    if hasattr(modele, "to"):
        modele.to(device)

    def predire(texte, etiquettes, seuil):
        sortie = modele.extract_entities(texte, etiquettes, threshold=seuil,
                                         include_confidence=True, include_spans=True)
        return [(e["start"], e["end"], etiquette, float(e["confidence"]))
                for etiquette, liste in sortie.get("entities", {}).items() for e in liste]
    return predire


# ---------- Détecteur ----------
class DetecteurGliner:
    def __init__(self, nom: str, tax: dict | None = None, device: str | None = None):
        self.nom = nom
        self.modele_id = GLINER_MODELES[nom]
        self.tax = tax or charger_taxonomie()
        self.device = device or _device()
        self.vers_code = {d["gliner"]: code for code, d in self.tax["codes"].items()}
        self.etiquettes = list(self.vers_code)
        charger = _charger_gliner2 if "gliner2" in self.modele_id else _charger_gliner
        self._predire = charger(self.modele_id, self.device)

    def detecter(self, texte: str, seuil: float, garde_fou: bool = GLINER_GARDE_FOU) -> list[Detection]:
        if not texte.strip():
            return []
        bruts = []
        for a, b in fenetres(texte):
            bruts += [(a + d, a + f, e, s) for d, f, e, s in self._predire(texte[a:b], self.etiquettes, seuil)]
        detections = []
        for d, f, etiquette, score in dedoublonner(bruts):
            code = self.vers_code.get(etiquette)
            if code is not None:
                detections.append(Detection(d, f, texte[d:f], code, self.tax["codes"][code]["famille"],
                                            round(score, 4), f"gliner:{self.nom}"))
        return garde_fou_format(detections) if garde_fou else detections    