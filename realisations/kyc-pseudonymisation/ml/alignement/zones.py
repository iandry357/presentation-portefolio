"""Alignement (cahier, section 5, étape [4]) : spans de caractères des détections -> mots OCR touchés -> zones image.
Un mot touché, même en partie, est masqué en entier (le rappel prime). Les mots d'une même détection sur une même
ligne OCR sont réunis en un seul rectangle (espaces comprises). Levier C (K3b) : deux zones voisines d'une même ligne,
sans mot non masqué entre elles, sont jointes (l'écart entre les deux est masqué)."""
from dataclasses import asdict, dataclass

from ml.config import RENDU_COMBLER_ECARTS, RENDU_MARGE_X, RENDU_MARGE_Y
from ml.detection.contrat import Detection


@dataclass(frozen=True)
class Zone:
    boite: tuple[float, float, float, float]    # [x0, y0, x1, y1] en pixels, marges comprises
    code: str
    famille: str
    score: float
    source: str
    debut: int                                   # span de la détection dans le texte OCR
    fin: int

    def en_dict(self) -> dict:
        return asdict(self)


def mots_touches(detection: Detection, mots: list[dict]) -> list[int]:
    """Indices des mots OCR dont le span chevauche celui de la détection."""
    return [i for i, m in enumerate(mots) if m["debut"] < detection.fin and detection.debut < m["fin"]]


def zones(detections: list[Detection], mots: list[dict], marge_x: float = RENDU_MARGE_X,
          marge_y: float = RENDU_MARGE_Y, combler: bool = RENDU_COMBLER_ECARTS) -> list[Zone]:
    """Une zone par (détection, ligne OCR) : rectangle englobant les mots touchés de la ligne, élargi des marges ;
    avec `combler`, une zone s'étend jusqu'à la zone suivante de la même ligne si aucun mot ne les sépare."""
    bruts = []                                   # [ligne, premier mot, dernier mot, boîte modifiable, détection]
    for d in detections:
        par_ligne = {}
        for i in mots_touches(d, mots):
            par_ligne.setdefault(mots[i]["ligne"], []).append(i)
        for ligne, indices in par_ligne.items():
            boites = [mots[i]["boite"] for i in indices]
            boite = [min(b[0] for b in boites) - marge_x, min(b[1] for b in boites) - marge_y,
                     max(b[2] for b in boites) + marge_x, max(b[3] for b in boites) + marge_y]
            bruts.append([ligne, min(indices), max(indices), boite, d])
    if combler:
        par_ligne = {}
        for z in bruts:
            par_ligne.setdefault(z[0], []).append(z)
        for groupe in par_ligne.values():
            groupe.sort(key=lambda z: z[1])
            for a, b in zip(groupe, groupe[1:]):
                if b[1] <= a[2] + 1:             # mots consécutifs (ou partagés) : rien à laisser lisible entre eux
                    a[3][2] = max(a[3][2], b[3][0])
    return [Zone(tuple(boite), d.code, d.famille, d.score, d.source, d.debut, d.fin)
            for _, _, _, boite, d in bruts]
