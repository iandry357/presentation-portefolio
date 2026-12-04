"""Ordre de lecture et document OCR : lignes regroupées en rangées (centres verticaux proches), rangées de haut en
bas, lignes de gauche à droite ; texte = lignes jointes par « \\n » (même convention que le texte XFUND réglé en K2) ;
mots au format des annotations (texte, boite, debut, fin) + indice de ligne."""
from ml.config import OCR_TOLERANCE_RANGEE
from ml.ocr.moteur import Ligne
from ml.ocr.mots import decouper


def _hauteur(l: Ligne) -> float:
    return max(1.0, l.boite[3] - l.boite[1])


def _centre(l: Ligne) -> float:
    return (l.boite[1] + l.boite[3]) / 2


def rangees(lignes: list[Ligne], tolerance: float = OCR_TOLERANCE_RANGEE) -> list[list[Ligne]]:
    """Une ligne rejoint la rangée en cours si son centre vertical est à moins de tolerance × min(hauteurs)
    du centre de la première ligne de la rangée ; sinon elle ouvre une nouvelle rangée."""
    resultat = []
    for l in sorted(lignes, key=_centre):
        if resultat:
            ref = resultat[-1][0]
            if abs(_centre(l) - _centre(ref)) < tolerance * min(_hauteur(l), _hauteur(ref)):
                resultat[-1].append(l)
                continue
        resultat.append([l])
    return [sorted(r, key=lambda l: l.boite[0]) for r in resultat]


def document_ocr(lignes: list[Ligne], tolerance: float = OCR_TOLERANCE_RANGEE) -> dict:
    """{texte, lignes: [{texte, boite, score, rangee, debut, fin}],
    mots: [{texte, boite, debut, fin, ligne, source}]} ; source = « rapidocr » ou « prorata » (voir mots.py)."""
    morceaux, sortie_lignes, mots, pos = [], [], [], 0
    for i_rangee, rangee in enumerate(rangees(lignes, tolerance)):
        for l in rangee:
            if morceaux:
                morceaux.append("\n")
                pos += 1
            i_ligne = len(sortie_lignes)
            sortie_lignes.append({"texte": l.texte, "boite": l.boite, "score": l.score, "rangee": i_rangee,
                                  "debut": pos, "fin": pos + len(l.texte)})
            for m in decouper(l):
                mots.append({"texte": m["texte"], "boite": m["boite"], "debut": pos + m["debut_ligne"],
                             "fin": pos + m["fin_ligne"], "ligne": i_ligne, "source": m["source"]})
            morceaux.append(l.texte)
            pos += len(l.texte)
    return {"texte": "".join(morceaux), "lignes": sortie_lignes, "mots": mots}