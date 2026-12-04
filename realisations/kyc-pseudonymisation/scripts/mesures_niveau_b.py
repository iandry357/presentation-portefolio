"""K3 — Mesures du niveau B (OCR en K3a ; fuite et sur-masquage en K3b). Boîtes [x0, y0, x1, y1] en pixels."""
import math
from collections import Counter, defaultdict

import numpy as np


def aire(b) -> float:
    return max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])


def intersection(a, b) -> float:
    return max(0.0, min(a[2], b[2]) - max(a[0], b[0])) * max(0.0, min(a[3], b[3]) - max(a[1], b[1]))


def iou(a, b) -> float:
    inter = intersection(a, b)
    union = aire(a) + aire(b) - inter
    return inter / union if union > 0 else 0.0


def couvert(v, boites, seuil) -> bool:
    """Vrai si la boîte v est couverte à au moins `seuil` de sa surface par une même boîte (convention K0)."""
    a = max(1e-6, aire(v))
    return any(intersection(v, b) / a >= seuil for b in boites)


def statut_des_mots(doc_verite) -> list[str]:
    """Statut de chaque mot de vérité : celui de sa valeur (sensible, non_sensible, neutre), « hors_valeur » sinon
    (clés, en-têtes, cases à cocher exclues de l'annotation)."""
    par_champ = {e["id_champ"]: e["statut"] for e in doc_verite["entites"]}
    return [par_champ.get(m["id_champ"], "hors_valeur") for m in doc_verite["mots"]]


def genre_des_mots(doc_verite, statuts) -> list[str | None]:
    """Option A : genre d'un mot hors valeur, « cle_liee » si son champ est la clé XFUND d'une valeur annotée
    (id_cle_liee), « autre_texte » sinon (en-têtes, paragraphes, clés sans valeur) ; None pour un mot de valeur."""
    cles = {e.get("id_cle_liee") for e in doc_verite["entites"]} - {None}
    return [None if s != "hors_valeur" else "cle_liee" if m["id_champ"] in cles else "autre_texte"
            for m, s in zip(doc_verite["mots"], statuts)]


def unites_mixtes(unites, mots_verite, statuts, seuil_contact) -> Counter:
    """Unités OCR (lignes ou mots) qui touchent un mot de valeur, et parmi elles celles qui touchent aussi un mot
    hors valeur (masquer la valeur masquerait alors une clé). Toucher = couvrir au moins `seuil_contact` du mot."""
    r = Counter()
    for u in unites:
        touches = {s for m, s in zip(mots_verite, statuts)
                   if intersection(m["boite"], u) / max(1e-6, aire(m["boite"])) >= seuil_contact}
        if touches - {"hors_valeur"}:
            r["touchent_valeur"] += 1
            r["mixtes"] += "hors_valeur" in touches
    return r


def mesurer_ocr(doc_verite, doc_ocr, seuil_couverture, seuil_contact) -> dict:
    """Couverture des mots de vérité par les lignes et par les mots OCR, IoU du découpage, unités OCR mixtes."""
    statuts = statut_des_mots(doc_verite)
    lignes = [l["boite"] for l in doc_ocr["lignes"]]
    mots = [m["boite"] for m in doc_ocr["mots"]]
    couverture, ious = defaultdict(Counter), defaultdict(list)
    for m, s in zip(doc_verite["mots"], statuts):
        couverture[s]["n"] += 1
        couverture[s]["par_ligne"] += couvert(m["boite"], lignes, seuil_couverture)
        couverture[s]["par_mot"] += couvert(m["boite"], mots, seuil_couverture)
        ious[s].append(max((iou(m["boite"], b) for b in mots), default=0.0))
    return {"couverture": couverture, "ious": ious,
            "mixtes_ligne": unites_mixtes(lignes, doc_verite["mots"], statuts, seuil_contact),
            "mixtes_mot": unites_mixtes(mots, doc_verite["mots"], statuts, seuil_contact)}


def agreger_ocr(mesures: list[dict]) -> dict:
    couverture, ious = defaultdict(Counter), defaultdict(list)
    mixtes = {"ligne": Counter(), "mot": Counter()}
    for m in mesures:
        for s, c in m["couverture"].items():
            couverture[s].update(c)
        for s, v in m["ious"].items():
            ious[s].extend(v)
        mixtes["ligne"].update(m["mixtes_ligne"])
        mixtes["mot"].update(m["mixtes_mot"])

    def part(a, b):
        return round(a / b, 4) if b else None

    return {
        "par_statut": {s: {"mots": c["n"], "couverture_lignes": part(c["par_ligne"], c["n"]),
                           "couverture_mots": part(c["par_mot"], c["n"]),
                           "iou_moyen_mots": part(sum(ious[s]), len(ious[s]))}
                       for s, c in sorted(couverture.items())},
        "unites_mixtes": {k: {"touchent_valeur": v["touchent_valeur"], "mixtes": v["mixtes"],
                              "part_mixtes": part(v["mixtes"], v["touchent_valeur"])}
                          for k, v in mixtes.items()},
    }


# ---------- K3b : fuite et sur-masquage, à partir du masque en pixels des aplats ----------
def couverture_masque(m: np.ndarray, boite) -> float:
    """Part de la boîte (pixels entiers, bornée à l'image) couverte par le masque."""
    h, w = m.shape
    x0, y0 = max(0, math.floor(boite[0])), max(0, math.floor(boite[1]))
    x1, y1 = min(w, math.ceil(boite[2])), min(h, math.ceil(boite[3]))
    if x1 <= x0 or y1 <= y0:
        return 0.0
    return float(m[y0:y1, x0:x1].mean())


def a_lire(mot: dict) -> bool:
    """Mot porteur d'information (au moins un caractère alphanumérique) ; la ponctuation seule est ignorée."""
    return any(c.isalnum() for c in mot["texte"])


def mesurer_masquage(doc_verite, doc_ocr, m, seuil_x, seuil_contact, seuil_couverture_ocr) -> dict:
    """Pour chaque valeur sensible : masquée (tous ses mots couverts à ≥ seuil_x), partielle ou fuite, et cause du
    premier mot non couvert : « ocr » (mot non couvert par les lignes lues), « ner » (aucun aplat sur le mot),
    « alignement » (aplat présent mais couverture < seuil_x). Sur-masquage : valeur non sensible dont un mot est
    couvert à ≥ seuil_contact. Mots hors valeur touchés (« clés touchées » jusqu'en K3c) : couverts à ≥ seuil_contact,
    séparés en clés liées et autre texte (option A). Neutres ignorées."""
    statuts = statut_des_mots(doc_verite)
    genres = genre_des_mots(doc_verite, statuts)
    lignes = [l["boite"] for l in doc_ocr["lignes"]]
    par_champ, hors = defaultdict(list), Counter()
    for mot, s, g in zip(doc_verite["mots"], statuts, genres):
        if not a_lire(mot):
            continue
        c = couverture_masque(m, mot["boite"])
        if s == "hors_valeur":
            hors[g] += 1
            hors[f"{g}_touches"] += c >= seuil_contact
        else:
            par_champ[mot["id_champ"]].append((mot, c))

    valeurs, non_sensibles, non_sensibles_touchees = [], 0, 0
    for e in doc_verite["entites"]:
        mots = par_champ.get(e["id_champ"], [])
        if not mots:
            continue
        if e["statut"] == "non_sensible":
            non_sensibles += 1
            non_sensibles_touchees += any(c >= seuil_contact for _, c in mots)
        elif e["statut"] == "sensible":
            masques = [c >= seuil_x for _, c in mots]
            etat = "masquee" if all(masques) else "partielle" if any(masques) else "fuite"
            cause = None
            if etat != "masquee":
                mot, c = next((mot, c) for mot, c in mots if c < seuil_x)
                cause = ("ocr" if not couvert(mot["boite"], lignes, seuil_couverture_ocr)
                         else "ner" if c == 0 else "alignement")
            valeurs.append({"id": doc_verite["id"], "code": e["code"], "famille": e["famille"],
                            "origine": e.get("origine"), "etat": etat, "cause": cause})
    return {"valeurs": valeurs, "non_sensibles": non_sensibles, "non_sensibles_touchees": non_sensibles_touchees,
            "cles": hors["cle_liee"] + hors["autre_texte"],
            "cles_touchees": hors["cle_liee_touches"] + hors["autre_texte_touches"],
            "cles_liees": hors["cle_liee"], "cles_liees_touchees": hors["cle_liee_touches"],
            "autre_texte": hors["autre_texte"], "autre_texte_touche": hors["autre_texte_touches"]}


def wilson(k: int, n: int, z: float = 1.96):
    """Intervalle de confiance à 95 % (Wilson) d'une proportion k / n."""
    if not n:
        return None
    p, z2 = k / n, z * z
    centre = (p + z2 / (2 * n)) / (1 + z2 / n)
    demi = z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / (1 + z2 / n)
    return [round(max(0.0, centre - demi), 4), round(min(1.0, centre + demi), 4)]


def _resume(valeurs: list[dict]) -> dict:
    n = len(valeurs)
    fuites = sum(v["etat"] != "masquee" for v in valeurs)
    return {"n": n, "fuite": round(fuites / n, 4) if n else None, "ic95_fuite": wilson(fuites, n),
            "partielles": sum(v["etat"] == "partielle" for v in valeurs),
            "causes": dict(Counter(v["cause"] for v in valeurs if v["cause"]).most_common())}


def agreger_masquage(mesures: list[dict], cles=("famille", "code")) -> dict:
    """Fuite (valeur non entièrement masquée, partielles comprises) avec IC à 95 %, causes, sur-masquage ; mots hors
    valeur touchés (cles_touchees, nom gardé pour comparer à K3b et K3c), dont clés liées et autre texte."""
    valeurs = [v for m in mesures for v in m["valeurs"]]

    def somme(k):
        return sum(m[k] for m in mesures)

    def ratio(a, b):
        return round(a / b, 4) if b else None
    ns, nst = somme("non_sensibles"), somme("non_sensibles_touchees")
    resultat = {**_resume(valeurs),
                "non_sensibles": ns, "sur_masquage": ratio(nst, ns), "ic95_sur_masquage": wilson(nst, ns),
                "mots_cles": somme("cles"), "cles_touchees": ratio(somme("cles_touchees"), somme("cles")),
                "mots_cles_lies": somme("cles_liees"),
                "cles_liees_touchees": ratio(somme("cles_liees_touchees"), somme("cles_liees")),
                "mots_autre_texte": somme("autre_texte"),
                "autre_texte_touche": ratio(somme("autre_texte_touche"), somme("autre_texte"))}
    for cle in cles:
        groupes = defaultdict(list)
        for v in valeurs:
            groupes[v[cle] or "-"].append(v)
        resultat[f"par_{cle}"] = {k: _resume(g) for k, g in sorted(groupes.items())}
    return resultat


# ---------- K3c-0 : diagnostic des valeurs non masquées et des valeurs non sensibles touchées ----------
COLONNES_DIAGNOSTIC = ["id", "type", "cause", "code", "cle", "verite", "lu", "lignes_ocr", "detections",
                       "couverture_min"]


def _texte_lu(doc_ocr, boites, part_min=0.3):
    """Mots OCR dont au moins `part_min` de la boîte recouvre une boîte de vérité, et textes de leurs lignes."""
    mots = [mo for mo in doc_ocr["mots"]
            if any(intersection(mo["boite"], b) / max(1e-6, aire(mo["boite"])) >= part_min for b in boites)]
    lignes = sorted({mo["ligne"] for mo in mots})
    return " ".join(mo["texte"] for mo in mots), [doc_ocr["lignes"][i]["texte"] for i in lignes]


def _cause_cle(boite, doc_ocr, zones, boites_valeurs, marge_x, seuil_contact, part_min=0.3) -> str:
    """Cause d'un mot de clé touché (option A), dans l'ordre : « mot_mixte » (une détection couvre le mot OCR de la
    clé, qui recouvre aussi une valeur : clé et valeur collées par l'OCR), « detection » (une détection couvre le mot
    OCR de la clé seul), « ecart » (zone couvrante sans détection sur la clé, qui la couvre encore sans sa marge
    horizontale : comblement ou ligne voisine), « marge » (couverte seulement par la marge horizontale)."""
    mots_ocr = [mo for mo in doc_ocr["mots"]
                if intersection(mo["boite"], boite) / max(1e-6, aire(mo["boite"])) >= part_min]
    couvrantes = [z for z in zones if intersection(z.boite, boite) > 0]
    par_span = [mo for mo in mots_ocr if any(z.debut < mo["fin"] and mo["debut"] < z.fin for z in couvrantes)]
    if par_span:
        mixte = any(intersection(mo["boite"], v) / max(1e-6, aire(v)) >= part_min
                    for mo in par_span for v in boites_valeurs)
        return "mot_mixte" if mixte else "detection"
    sans_marge = [(z.boite[0] + marge_x, z.boite[1], z.boite[2] - marge_x, z.boite[3]) for z in couvrantes]
    return "ecart" if couvert(boite, sans_marge, seuil_contact) else "marge"


def _famille_source(zones_couvrantes) -> str:
    """Famille de source des zones qui couvrent un mot : « regle_mise_en_page » si une détection fusionnée vient de
    la règle [1], sinon « regle » si une autre règle y contribue, sinon « gliner »."""
    sources = [z.source for z in zones_couvrantes]
    if any("regle:cle_valeur" in s for s in sources):
        return "regle_mise_en_page"
    if any("regle:" in s for s in sources):
        return "regle"
    return "gliner"


def diagnostiquer(doc_verite, doc_ocr, zones, m, seuil_x, seuil_contact, seuil_couverture_ocr,
                  marge_x: float = 0.0) -> list[dict]:
    """Une ligne par valeur sensible non entièrement masquée (type « fuite », même cause que mesurer_masquage),
    par valeur non sensible touchée (type « sur_masquage ») et par mot hors valeur touché (type « cle_touchee »,
    cause selon _cause_cle, colonne `cle` = genre « cle_liee » / « autre_texte », colonne `code` = famille de source ;
    marge_x = marge horizontale des zones) : clé, texte de vérité, texte lu par l'OCR à cet endroit, lignes OCR
    concernées, détections (code:source) dont la zone recouvre la valeur ou le mot."""
    lignes_ocr = [l["boite"] for l in doc_ocr["lignes"]]
    par_champ = defaultdict(list)
    for mot in doc_verite["mots"]:
        if a_lire(mot):
            par_champ[mot["id_champ"]].append(mot)
    sortie = []
    statuts = statut_des_mots(doc_verite)
    genres = genre_des_mots(doc_verite, statuts)
    boites_valeurs = [mot["boite"] for mot, s in zip(doc_verite["mots"], statuts) if s != "hors_valeur"]
    for mot, s, g in zip(doc_verite["mots"], statuts, genres):
        if s != "hors_valeur" or not a_lire(mot):
            continue
        c = couverture_masque(m, mot["boite"])
        if c < seuil_contact:
            continue
        lu, lignes = _texte_lu(doc_ocr, [mot["boite"]])
        couvrantes = [z for z in zones if intersection(z.boite, mot["boite"]) > 0]
        sortie.append({"id": doc_verite["id"], "type": "cle_touchee",
                       "cause": _cause_cle(mot["boite"], doc_ocr, zones, boites_valeurs, marge_x, seuil_contact),
                       "code": _famille_source(couvrantes), "cle": g, "verite": mot["texte"], "lu": lu,
                       "lignes_ocr": " | ".join(lignes),
                       "detections": " ; ".join(sorted({f"{z.code}:{z.source}" for z in couvrantes})),
                       "couverture_min": round(c, 2)})
    for e in doc_verite["entites"]:
        mots = par_champ.get(e["id_champ"], [])
        if not mots or e["statut"] not in ("sensible", "non_sensible"):
            continue
        couvertures = [couverture_masque(m, mot["boite"]) for mot in mots]
        if e["statut"] == "sensible":
            if all(c >= seuil_x for c in couvertures):
                continue
            mot, c = next((mot, c) for mot, c in zip(mots, couvertures) if c < seuil_x)
            type_ = "fuite"
            cause = ("ocr" if not couvert(mot["boite"], lignes_ocr, seuil_couverture_ocr)
                     else "ner" if c == 0 else "alignement")
        else:
            if not any(c >= seuil_contact for c in couvertures):
                continue
            type_, cause = "sur_masquage", None
        boites = [mot["boite"] for mot in mots]
        lu, lignes = _texte_lu(doc_ocr, boites)
        detections = sorted({f"{z.code}:{z.source}" for z in zones if any(intersection(z.boite, b) > 0 for b in boites)})
        sortie.append({"id": doc_verite["id"], "type": type_, "cause": cause, "code": e["code"],
                       "cle": (e.get("origine") or "").removeprefix("cle:"), "verite": e["texte"], "lu": lu,
                       "lignes_ocr": " | ".join(lignes), "detections": " ; ".join(detections),
                       "couverture_min": round(min(couvertures), 2)})
    return sortie


# ---------- K3d-2 : contrôle par re-OCR de l'image rendue ----------
COLONNES_CONTROLE = ["id", "code", "cle", "verite", "lu_relu", "similarite", "etat_couverture", "alerte",
                     "detections"]


def _similarite(a: str, b: str) -> float:
    """R2 (information) : ressemblance des textes de vérité et relu, casse et espaces ignorées."""
    from difflib import SequenceMatcher
    return round(SequenceMatcher(None, "".join(a.lower().split()), "".join(b.lower().split())).ratio(), 2)


def mesurer_controle(doc_verite, doc_relu, zones_alertes, m, seuil_x, seuil_recouvrement=0.5, alnum_min=2) -> dict:
    """Par valeur sensible : fuite relue (R1 : un de ses mots de vérité recouvert à ≥ seuil_recouvrement de sa
    surface par un mot relu hors aplat d'au moins alnum_min caractères alphanumériques), fuite par couverture (même
    définition que mesurer_masquage) et alerte (une zone d'alerte du contrôle touche la valeur). Zones d'alerte qui ne
    touchent aucune valeur sensible = fausses alertes. Diagnostic : une ligne par fuite relue."""
    mots_relus = [mo for mo in doc_relu["mots"] if sum(c.isalnum() for c in mo["texte"]) >= alnum_min]
    par_champ = defaultdict(list)
    for mot in doc_verite["mots"]:
        if a_lire(mot):
            par_champ[mot["id_champ"]].append(mot)
    valeurs, diagnostic, boites_sensibles = [], [], []
    for e in doc_verite["entites"]:
        mots = par_champ.get(e["id_champ"], [])
        if e["statut"] != "sensible" or not mots:
            continue
        boites_sensibles += [v["boite"] for v in mots]
        relus = [mo for mo in mots_relus
                 if any(intersection(mo["boite"], v["boite"]) / max(1e-6, aire(v["boite"])) >= seuil_recouvrement
                        for v in mots)]
        couvertures = [couverture_masque(m, v["boite"]) for v in mots]
        etat = ("masquee" if all(c >= seuil_x for c in couvertures)
                else "partielle" if any(c >= seuil_x for c in couvertures) else "fuite")
        alertes = [z for z in zones_alertes if any(intersection(z.boite, v["boite"]) > 0 for v in mots)]
        valeurs.append({"id": doc_verite["id"], "code": e["code"], "famille": e["famille"],
                        "fuite_relue": bool(relus), "fuite_couverture": etat != "masquee", "alerte": bool(alertes)})
        if relus:
            lu = " ".join(mo["texte"] for mo in relus)
            diagnostic.append({"id": doc_verite["id"], "code": e["code"],
                               "cle": (e.get("origine") or "").removeprefix("cle:"), "verite": e["texte"],
                               "lu_relu": lu, "similarite": _similarite(e["texte"], lu), "etat_couverture": etat,
                               "alerte": "oui" if alertes else "non",
                               "detections": " ; ".join(sorted({f"{z.code}:{z.source}" for z in alertes}))})
    fausses = sum(1 for z in zones_alertes if not any(intersection(z.boite, b) > 0 for b in boites_sensibles))
    return {"valeurs": valeurs, "alertes": len(zones_alertes), "fausses_alertes": fausses, "diagnostic": diagnostic}


def agreger_controle(mesures: list[dict]) -> dict:
    """Fuite relue (IC 95 %), croisement avec la fuite par couverture, rappel du contrôle, alertes par page."""
    valeurs = [v for m in mesures for v in m["valeurs"]]
    n, pages = len(valeurs), len(mesures)

    def compte(condition):
        return sum(1 for v in valeurs if condition(v))

    def ratio(a, b):
        return round(a / b, 4) if b else None
    fr, fc = compte(lambda v: v["fuite_relue"]), compte(lambda v: v["fuite_couverture"])
    alertes, fausses = sum(m["alertes"] for m in mesures), sum(m["fausses_alertes"] for m in mesures)
    groupes = defaultdict(list)
    for v in valeurs:
        groupes[v["famille"] or "-"].append(v)
    par_famille = {}
    for k, g in sorted(groupes.items()):
        f = sum(v["fuite_relue"] for v in g)
        par_famille[k] = {"n": len(g), "fuite_relue": ratio(f, len(g)), "ic95": wilson(f, len(g))}
    return {
        "pages": pages, "n": n, "fuite_relue": ratio(fr, n), "ic95_fuite_relue": wilson(fr, n),
        "fuites_relues": fr, "fuite_couverture": ratio(fc, n), "fuites_couverture": fc,
        "croisement": {
            "relue_et_couverture": compte(lambda v: v["fuite_relue"] and v["fuite_couverture"]),
            "relue_seule": compte(lambda v: v["fuite_relue"] and not v["fuite_couverture"]),
            "couverture_seule": compte(lambda v: v["fuite_couverture"] and not v["fuite_relue"]),
            "aucune": compte(lambda v: not v["fuite_relue"] and not v["fuite_couverture"])},
        "rappel_controle_relues": ratio(compte(lambda v: v["fuite_relue"] and v["alerte"]), fr),
        "rappel_controle_couverture": ratio(compte(lambda v: v["fuite_couverture"] and v["alerte"]), fc),
        "alertes_par_page": ratio(alertes, pages), "part_fausses_alertes": ratio(fausses, alertes),
        "mots_ecartes_par_page": ratio(sum(m.get("mots_ecartes", 0) for m in mesures), pages),
        "par_famille": par_famille,
    }
