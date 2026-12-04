"""
XFUND-fr -> format d'annotation unique.
Chaque valeur (answer) hérite du statut / code de sa clé (question, via les liens XFUND) ;
valeurs isolées tranchées à la main sur le split de contrôle ; cases à cocher et ponctuation exclues ;
convention F1 (K3c) : une valeur sans donnée personnelle (« rien », gabarit « jj/mm/aaaa »…) passe en neutre.
"""
import csv
import re
from collections import Counter
from pathlib import Path

from pipeline.collectors import xfund
from pipeline.config import (CLES_CSV, CSV_ENCODAGE, CSV_SEPARATEUR, ECRITURE_CHAMPS_CSV,
                             ECRITURE_FORMULAIRES_CSV, MOTIF_NON_TEXTE, VALEURS_ISOLEES_CSV, VIDES_ALNUM_MIN,
                             VIDES_CASES, VIDES_ENUMERATION, VIDES_MOTS, XFUND_SPLIT_CONTROLE)
from pipeline.transformation.taxonomie import famille, normaliser_cle, sans_accents


# ---------- CSV d'annotation ----------
def lire_csv(chemin: Path) -> list[dict]:
    if not chemin.exists():
        return []
    lignes = []
    with chemin.open(encoding=CSV_ENCODAGE, newline="") as f:
        for n, ligne in enumerate(csv.DictReader(f, delimiter=CSV_SEPARATEUR), start=2):
            if None in ligne:
                raise ValueError(f"{chemin.name} ligne {n} : trop de champs (« {CSV_SEPARATEUR} » dans une valeur ? "
                                 f"mettre la valeur entre guillemets)")
            lignes.append({k: (v or "").strip() for k, v in ligne.items()})
    return lignes


def ecrire_csv(chemin: Path, colonnes: list[str], lignes: list[dict]):
    chemin.parent.mkdir(parents=True, exist_ok=True)
    with chemin.open("w", encoding=CSV_ENCODAGE, newline="") as f:
        w = csv.DictWriter(f, fieldnames=colonnes, delimiter=CSV_SEPARATEUR, extrasaction="ignore")
        w.writeheader()
        w.writerows(lignes)


def charger_annotations() -> dict:
    return {
        "cles": {l["cle_normalisee"]: (l["statut"] or None, l["code"] or None) for l in lire_csv(CLES_CSV)},
        "ecriture_formulaires": {l["image"]: l["ecriture"] or None for l in lire_csv(ECRITURE_FORMULAIRES_CSV)},
        "ecriture_champs": {(l["image"], l["id_champ"]): l["ecriture"] or None for l in lire_csv(ECRITURE_CHAMPS_CSV)},
        "isolees": {(l["image"], l["id_champ"]): (l["statut"] or None, l["code"] or None)
                    for l in lire_csv(VALEURS_ISOLEES_CSV)},
    }


# ---------- Texte et mots ----------
def est_non_texte(texte: str) -> bool:
    return bool(re.match(MOTIF_NON_TEXTE, texte))


def vide_de_sens(valeur: str) -> str | None:
    """Convention F1 : nom du motif si la valeur ne porte aucune donnée personnelle, sinon None."""
    if any(c in VIDES_CASES for c in valeur):
        return "case_option"
    if sum(c.isalnum() for c in valeur) < VIDES_ALNUM_MIN:
        return "trop_court"
    if re.match(VIDES_ENUMERATION, valeur):
        return "enumeration"
    t = sans_accents(valeur).lower()
    lettres = set(re.sub(r"[^a-z]", "", t))
    if not re.search(r"\d", t) and lettres == {"j", "m", "a"}:
        return "gabarit_date"
    if re.sub(r"[\W_]+", " ", t).strip() in VIDES_MOTS:
        return "mot_vide"
    return None


def texte_et_mots(doc: dict) -> tuple[str, list, dict]:
    """Texte du formulaire (mots joints par une espace, champs par un saut de ligne), mots avec span et boîte,
    et {id_champ: (debut, fin)}. Le texte est reconstruit depuis les mots pour un alignement exact."""
    morceaux, mots, spans, pos = [], [], {}, 0
    for e in doc.get("document", []):
        mots_champ = [w for w in e.get("words", []) if w.get("text", "").strip()]
        if not mots_champ:
            continue
        if morceaux:
            morceaux.append("\n")
            pos += 1
        debut = pos
        for j, w in enumerate(mots_champ):
            if j:
                morceaux.append(" ")
                pos += 1
            t = w["text"].strip()
            mots.append({"texte": t, "boite": xfund.boite(w["box"]), "id_champ": e["id"],
                         "debut": pos, "fin": pos + len(t)})
            morceaux.append(t)
            pos += len(t)
        spans[e["id"]] = (debut, pos)
    return "".join(morceaux), mots, spans


# ---------- Conversion ----------
def convertir(split: str, liste: list, tax: dict, annotations: dict) -> tuple[list, dict]:
    controle = split == XFUND_SPLIT_CONTROLE
    stats = {"valeurs": 0, "exclues_non_texte": 0, "isolees": 0, "cles_non_annotees": Counter(),
             "isolees_non_tranchees": 0, "vides_de_sens_f1": Counter(), "statuts": Counter(), "codes": Counter(),
             "ecritures": Counter()}
    docs = []

    for d in liste:
        image = xfund.fname(d)
        texte, mots, spans = texte_et_mots(d)
        entites_xfund = {e["id"]: e for e in d.get("document", [])}
        liens = xfund.cle_par_valeur(d)
        ecriture_form = annotations["ecriture_formulaires"].get(image) if controle else None
        entites = []

        for id_champ, e in entites_xfund.items():
            if e.get("label") != "answer" or id_champ not in spans:
                continue
            debut, fin = spans[id_champ]
            valeur = texte[debut:fin]
            if est_non_texte(valeur):
                stats["exclues_non_texte"] += 1
                continue
            stats["valeurs"] += 1
            id_cle = liens.get(id_champ)

            if id_cle is not None:
                cle = normaliser_cle(entites_xfund[id_cle].get("text", ""))
                statut, code = annotations["cles"].get(cle, (None, None))
                if statut is None:
                    stats["cles_non_annotees"][cle] += 1
                origine = f"cle:{cle}"
            else:
                stats["isolees"] += 1
                if controle:
                    statut, code = annotations["isolees"].get((image, str(id_champ)), (None, None))
                    if statut is None:
                        stats["isolees_non_tranchees"] += 1
                    origine = "isolee"
                else:
                    statut, code, origine = "neutre", None, "isolee_non_controlee"

            motif_f1 = vide_de_sens(valeur) if statut in ("sensible", "non_sensible") else None
            if motif_f1:
                stats["vides_de_sens_f1"][f"{statut}:{motif_f1}"] += 1
                statut, code = "neutre", None

            ecriture = ecriture_form
            if ecriture_form == "mixte":
                ecriture = annotations["ecriture_champs"].get((image, str(id_champ)))

            code = code if statut == "sensible" else None
            stats["statuts"][statut or "non_annote"] += 1
            if code:
                stats["codes"][code] += 1
            if controle:
                stats["ecritures"][ecriture or "non_tague"] += 1
            entites.append({"debut": debut, "fin": fin, "texte": valeur, "code": code,
                            "famille": famille(tax, code) if code in tax["codes"] else None,
                            "statut": statut, "origine": origine, "id_champ": id_champ,
                            "id_cle_liee": id_cle, "ecriture": ecriture, "convention_f1": motif_f1})

        img = d.get("img") or {}
        docs.append({"id": f"xfund_{Path(image or str(d.get('id'))).stem}", "jeu": "xfund", "split": split,
                     "version_taxonomie": tax["version"], "texte": texte, "image": image,
                     "largeur": img.get("width"), "hauteur": img.get("height"),
                     "ecriture": ecriture_form, "mots": mots, "entites": entites})

    stats = {k: dict(v.most_common()) if isinstance(v, Counter) else v for k, v in stats.items()}
    return docs, stats
