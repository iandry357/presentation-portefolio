"""Fusion des détections (cahier, section 5) : union ; les détections qui se chevauchent sont regroupées en une seule
(span englobant), avec la catégorie et le score de la détection au meilleur score, et les sources réunies."""
from ml.detection.contrat import Detection


def _regrouper(texte: str, groupe: list[Detection]) -> Detection:
    meilleure = max(groupe, key=lambda d: d.score)
    debut, fin = min(d.debut for d in groupe), max(d.fin for d in groupe)
    sources = "+".join(sorted({d.source for d in groupe}))
    return Detection(debut, fin, texte[debut:fin], meilleure.code, meilleure.famille, meilleure.score, sources)


def fusionner(texte: str, detections: list[Detection]) -> list[Detection]:
    resultat, groupe, fin = [], [], -1
    for d in sorted(detections, key=lambda x: (x.debut, x.fin)):
        if groupe and d.debut < fin:
            groupe.append(d)
            fin = max(fin, d.fin)
            continue
        if groupe:
            resultat.append(_regrouper(texte, groupe))
        groupe, fin = [d], d.fin
    if groupe:
        resultat.append(_regrouper(texte, groupe))
    return resultat