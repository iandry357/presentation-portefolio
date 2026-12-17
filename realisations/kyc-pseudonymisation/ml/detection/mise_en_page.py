"""Règles de mise en page (K3c) sur le document OCR : une clé reconnue en début de ligne est associée à sa valeur,
la suite de la ligne (séparateurs retirés), sinon la ligne suivante de la même rangée (à droite).
[1] valeur d'une clé sensible -> Detection au code de la clé (source « regle:cle_valeur_<origine> ») ; C1 : pour une
    clé d'origine « contient », la valeur doit être nettement séparée de la clé (« : », ou écart horizontal suffisant,
    et pas de « ( » en tête).
[3] valeur d'une clé non sensible -> détections GLiNER seules retirées (les règles ne le sont jamais) ; avec E1, la
    valeur est étendue aux lignes placées sous la clé, dans sa colonne (zones_etendues) ; C2 : détections GLiNER
    comprises dans l'intitulé d'une clé reconnue retirées aussi (spans_cles)."""
from dataclasses import dataclass

from ml.config import (MISE_EN_PAGE_CLE_CARACTERES_MAX, MISE_EN_PAGE_CONTIENT_ECART_MIN,
                       MISE_EN_PAGE_EXTENSION_ACTIVE, MISE_EN_PAGE_EXTENSION_ECART_MAX,
                       MISE_EN_PAGE_EXTENSION_LIGNES_MAX, MISE_EN_PAGE_EXTENSION_RANGEES_CONTIGUES,
                       MISE_EN_PAGE_EXTENSION_TOLERANCE_X, MISE_EN_PAGE_RETRAIT_CLES_ACTIF,
                       MISE_EN_PAGE_RETRAIT_CLES_RECOUVREMENT, MISE_EN_PAGE_RETRAIT_RECOUVREMENT,
                       MISE_EN_PAGE_RETRAIT_SCORE_MAX, MISE_EN_PAGE_SCORE, MISE_EN_PAGE_SEPARATEURS,
                       MISE_EN_PAGE_VALEUR_MOTS_MAX)
from ml.detection.cles import Reconnaissance, charger_lexique, reconnaitre
from ml.detection.contrat import Detection


@dataclass(frozen=True)
class Association:
    statut: str
    code: str | None
    origine: str                    # « cle », « egal » ou « contient »
    cle: tuple[int, int]            # span de la clé dans le texte OCR
    valeur: tuple[int, int]         # span de la valeur dans le texte OCR


def _fins_possibles(ligne: str) -> list[int]:
    """Positions où une clé peut finir : fin de ligne, avant un caractère non alphanumérique, ou entre une lettre et
    un chiffre (clé et valeur collées par l'OCR : « Tél. portable06 56… »)."""
    n = min(len(ligne), MISE_EN_PAGE_CLE_CARACTERES_MAX)
    return [k for k in range(1, n + 1)
            if k == len(ligne) or not ligne[k].isalnum() or (ligne[k - 1].isalpha() and ligne[k].isdigit())]


def cle_en_tete(ligne: str, lexique: dict) -> tuple[int, Reconnaissance] | None:
    """(fin de la clé dans la ligne, reconnaissance) ou None. Ordre : texte avant un « : » ; sinon le plus long
    intitulé connu, puis le plus long « egal », puis le plus court préfixe « contient » (la clé ne déborde pas sur la
    valeur : « Prénom Marie »)."""
    deux_points = ligne.find(":")
    if 0 < deux_points <= MISE_EN_PAGE_CLE_CARACTERES_MAX:
        r = reconnaitre(ligne[:deux_points], lexique)
        if r:
            return deux_points, r
    candidats = [(k, r) for k in _fins_possibles(ligne) if (r := reconnaitre(ligne[:k], lexique))]
    for origine, choisir in (("cle", max), ("egal", max), ("contient", min)):
        fins = [k for k, r in candidats if r[2] == origine]
        if fins:
            k = choisir(fins)
            return k, next(r for kk, r in candidats if kk == k)
    return None


def _valeur_dans_ligne(ligne: str, fin_cle: int) -> tuple[int, int] | None:
    debut, fin = fin_cle, len(ligne)
    while debut < fin and ligne[debut] in MISE_EN_PAGE_SEPARATEURS:
        debut += 1
    while fin > debut and ligne[fin - 1] in MISE_EN_PAGE_SEPARATEURS:
        fin -= 1
    return (debut, fin) if any(c.isalnum() for c in ligne[debut:fin]) else None


def _est_cle_seule(ligne: str, lexique: dict) -> bool:
    trouve = cle_en_tete(ligne, lexique)
    return bool(trouve) and _valeur_dans_ligne(ligne, trouve[0]) is None


def associations(doc_ocr: dict, lexique: dict) -> list[Association]:
    """Toutes les associations clé -> valeur, quelle que soit la longueur de la valeur (filtrée par la règle [1])."""
    lignes, sortie = doc_ocr["lignes"], []
    for i, l in enumerate(lignes):
        trouve = cle_en_tete(l["texte"], lexique)
        if not trouve:
            continue
        fin_cle, (statut, code, origine) = trouve
        dans_ligne = _valeur_dans_ligne(l["texte"], fin_cle)
        if dans_ligne:
            valeur = (l["debut"] + dans_ligne[0], l["debut"] + dans_ligne[1])
        else:                                        # ligne suivante de la même rangée, si ce n'est pas une autre clé
            if i + 1 >= len(lignes) or lignes[i + 1]["rangee"] != l["rangee"]:
                continue
            voisine = lignes[i + 1]
            if _est_cle_seule(voisine["texte"], lexique):
                continue
            bornes = _valeur_dans_ligne(voisine["texte"], 0)
            if not bornes:
                continue
            valeur = (voisine["debut"] + bornes[0], voisine["debut"] + bornes[1])
        sortie.append(Association(statut, code, origine, (l["debut"], l["debut"] + fin_cle), valeur))
    return sortie


def spans_cles(doc_ocr: dict, lexique: dict) -> list[tuple[int, int]]:
    """C2 : span de chaque clé reconnue en tête de ligne (tout statut, avec ou sans valeur)."""
    return [(l["debut"], l["debut"] + trouve[0]) for l in doc_ocr["lignes"]
            if (trouve := cle_en_tete(l["texte"], lexique))]


def separation_nette(a: Association, doc_ocr: dict, ecart_min: float | None = MISE_EN_PAGE_CONTIENT_ECART_MIN) -> bool:
    """C1 : la valeur d'une clé « contient » en est nettement séparée. Faux si elle commence par « ( » (qualificatif
    d'intitulé : « (bureau) », « (raison sociale) ») ; vrai si un « : » sépare clé et valeur ; vrai si la valeur est
    sur une autre ligne OCR que la clé (C1′ : l'OCR a déjà vu une séparation) ; sinon (même ligne OCR), l'écart entre
    la boîte du dernier mot OCR de la clé et celle du premier mot de la valeur doit atteindre ecart_min × la hauteur
    du mot de la clé (faux si clé et valeur tombent dans le même mot OCR). ecart_min None : toujours vrai."""
    if ecart_min is None:
        return True
    texte = doc_ocr["texte"]
    if texte[a.valeur[0]] == "(":
        return False
    if ":" in texte[a.cle[1]:a.valeur[0]]:
        return True
    mots = doc_ocr["mots"]
    dernier = next((m for m in reversed(mots) if m["debut"] < a.cle[1] and m["fin"] > a.cle[0]), None)
    premier = next((m for m in mots if m["debut"] < a.valeur[1] and m["fin"] > a.valeur[0]), None)
    if dernier is None or premier is None or dernier is premier:
        return False
    if dernier["ligne"] != premier["ligne"]:
        return True
    h = max(1.0, dernier["boite"][3] - dernier["boite"][1])
    return premier["boite"][0] - dernier["boite"][2] >= ecart_min * h


def _extension(lignes: list[dict], i: int, fin_cle: int, lexique: dict) -> list[tuple[int, int]]:
    """Spans des lignes placées sous la clé de la ligne i, rangée par rangée : une ligne par rangée, la plus à gauche
    dont le début tombe dans la colonne de la clé [x0 − tolérance, fin de la clé (prorata)]. Arrêt sur une autre clé
    reconnue, un écart vertical > ECART_MAX × hauteur, le plafond de lignes ou, si RANGEES_CONTIGUES, une rangée sans
    ligne dans la colonne (formulaires en grille) ; sinon cette rangée est sautée."""
    l = lignes[i]
    x0, haut_cle, x1, bas = l["boite"]
    h = max(1.0, bas - haut_cle)
    x_fin_cle = x0 + (x1 - x0) * fin_cle / max(1, len(l["texte"]))
    tolerance, ecart_max = MISE_EN_PAGE_EXTENSION_TOLERANCE_X * h, MISE_EN_PAGE_EXTENSION_ECART_MAX * h
    suivantes = [m for m in lignes[i + 1:] if m["rangee"] != l["rangee"]]
    sortie = []
    for rangee in sorted({m["rangee"] for m in suivantes}):
        if len(sortie) >= MISE_EN_PAGE_EXTENSION_LIGNES_MAX:
            break
        lignes_r = [m for m in suivantes if m["rangee"] == rangee]
        dans_colonne = sorted((m for m in lignes_r if x0 - tolerance <= m["boite"][0] <= x_fin_cle),
                              key=lambda m: m["boite"][0])
        if min(m["boite"][1] for m in (dans_colonne or lignes_r)) - bas > ecart_max:
            break
        if not dans_colonne:
            if MISE_EN_PAGE_EXTENSION_RANGEES_CONTIGUES:
                break
            continue
        m = dans_colonne[0]
        if cle_en_tete(m["texte"], lexique):
            break
        bornes = _valeur_dans_ligne(m["texte"], 0)
        if bornes:
            sortie.append((m["debut"] + bornes[0], m["debut"] + bornes[1]))
        bas = max(bas, m["boite"][3])
    return sortie


def zones_etendues(doc_ocr: dict, lexique: dict) -> list[tuple[int, int]]:
    """E1 : spans des lignes placées sous chaque clé non sensible (avec ou sans valeur sur sa propre ligne)."""
    lignes, sortie = doc_ocr["lignes"], []
    for i, l in enumerate(lignes):
        trouve = cle_en_tete(l["texte"], lexique)
        if trouve and trouve[1][0] == "non_sensible":
            sortie += _extension(lignes, i, trouve[0], lexique)
    return sortie


def detecter(doc_ocr: dict, tax: dict, lexique: dict | None = None) -> list[Detection]:
    """Règle [1] : une Detection par valeur de clé sensible (code connu de la taxonomie, valeur d'au plus
    MISE_EN_PAGE_VALEUR_MOTS_MAX mots ; clé « contient » : valeur nettement séparée, C1)."""
    lexique = lexique or charger_lexique()
    texte = doc_ocr["texte"]
    return [Detection(a.valeur[0], a.valeur[1], texte[a.valeur[0]:a.valeur[1]], a.code,
                      tax["codes"][a.code]["famille"], MISE_EN_PAGE_SCORE, f"regle:cle_valeur_{a.origine}")
            for a in associations(doc_ocr, lexique)
            if a.statut == "sensible" and a.code in tax["codes"]
            and len(texte[a.valeur[0]:a.valeur[1]].split()) <= MISE_EN_PAGE_VALEUR_MOTS_MAX
            and (a.origine != "contient" or separation_nette(a, doc_ocr))]


def filtrer_non_sensibles(detections: list[Detection], doc_ocr: dict, lexique: dict | None = None,
                          score_max: float = MISE_EN_PAGE_RETRAIT_SCORE_MAX,
                          etendre: bool = MISE_EN_PAGE_EXTENSION_ACTIVE,
                          retirer_cles: bool = MISE_EN_PAGE_RETRAIT_CLES_ACTIF) -> list[Detection]:
    """Règle [3] : retire les détections GLiNER (source « gliner:… », score <= score_max) dont au moins
    MISE_EN_PAGE_RETRAIT_RECOUVREMENT de la longueur tombe dans la valeur d'une clé non sensible (étendue aux lignes
    placées dessous si etendre, E1), ou au moins MISE_EN_PAGE_RETRAIT_CLES_RECOUVREMENT dans l'intitulé d'une clé
    reconnue si retirer_cles (C2)."""
    lexique = lexique or charger_lexique()
    valeurs = [a.valeur for a in associations(doc_ocr, lexique) if a.statut == "non_sensible"]
    if etendre:
        valeurs += zones_etendues(doc_ocr, lexique)
    retraits = [(b, f, MISE_EN_PAGE_RETRAIT_RECOUVREMENT) for b, f in valeurs]
    if retirer_cles:
        retraits += [(b, f, MISE_EN_PAGE_RETRAIT_CLES_RECOUVREMENT) for b, f in spans_cles(doc_ocr, lexique)]
    if not retraits:
        return list(detections)

    def a_retirer(d: Detection) -> bool:
        if not d.source.startswith("gliner:") or d.score > score_max:
            return False
        longueur = max(1, d.fin - d.debut)
        return any((min(d.fin, f) - max(d.debut, b)) / longueur >= r for b, f, r in retraits)

    return [d for d in detections if not a_retirer(d)]
