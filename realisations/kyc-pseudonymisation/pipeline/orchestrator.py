"""
K1 — Préparation des jeux d'évaluation au format d'annotation unique.

Étapes (relançables) :
  collecte    XFUND-fr (JSON + images) et échantillon ai4privacy-fr ; réutilise les fichiers de K0
  conversion  ai4privacy -> data/annotations/ai4privacy_fr.jsonl ; XFUND -> xfund_fr_<split>.jsonl
              (lit les annotations de pipeline/annotations/, à préparer avec scripts/aide_annotation_xfund.py)
  controle    validation du format et synthèse (effectifs par code, famille, statut, écriture)
  tout        les trois dans l'ordre

Usage (depuis realisations\\kyc-pseudonymisation) :
  docker compose -f pipeline\\docker-compose.yml run --rm pipeline python pipeline/orchestrator.py --etape tout
Sorties : data/annotations/*.jsonl, data/reports/k1_preparation.json + .md (une section par étape)
"""
import argparse
import json
import time
from collections import Counter

from pipeline.collectors import ai4privacy as col_ai4p
from pipeline.collectors import xfund as col_xfund
from pipeline.config import (AI4P_LICENCE, RAPPORT_JSON, RAPPORT_MD, REPORTS_DIR, SORTIES_DIR,
                             TAXONOMIE_FICHIER, XFUND_LICENCE)
from pipeline.transformation import ai4privacy as tr_ai4p
from pipeline.transformation import xfund as tr_xfund
from pipeline.transformation.taxonomie import charger_taxonomie
from pipeline.validators.format_annotation import valider


# ---------- Rapport ----------
def _cellule(v):
    if isinstance(v, (dict, list)):
        v = json.dumps(v, ensure_ascii=False)
    return str(v).replace("|", "/").replace("\n", " ")


def _md(cle, v):
    if isinstance(v, list) and v and all(isinstance(x, dict) for x in v):
        cols = list(dict.fromkeys(k for x in v for k in x))
        lignes = [f"**{cle}**", "", "| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
        return lignes + ["| " + " | ".join(_cellule(x.get(c, "")) for c in cols) + " |" for x in v] + [""]
    if isinstance(v, dict) and v and all(not isinstance(x, (dict, list)) for x in v.values()):
        return [f"**{cle}**", "", "| clé | valeur |", "|---|---|"] + \
               [f"| {_cellule(k)} | {_cellule(x)} |" for k, x in v.items()] + [""]
    if isinstance(v, list) and v and all(isinstance(x, str) for x in v):
        return [f"**{cle}**", ""] + [f"- {_cellule(x)}" for x in v] + [""]
    return [f"- **{cle}** : {_cellule(v)}"]


def sauver_rapport(etape, resultat):
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    rapport = json.loads(RAPPORT_JSON.read_text(encoding="utf-8")) if RAPPORT_JSON.exists() else {}
    rapport[etape] = {"date": time.strftime("%Y-%m-%d %H:%M:%S"), **resultat}
    RAPPORT_JSON.write_text(json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8")
    lignes = ["# K1 — Préparation des jeux d'évaluation", ""]
    for nom, res in rapport.items():
        lignes += [f"## {nom}", ""]
        for cle, v in res.items():
            if isinstance(v, dict) and v and any(isinstance(x, (dict, list)) for x in v.values()):
                lignes.append(f"**{cle}**")
                lignes.append("")
                for sous_cle, sv in v.items():
                    lignes += _md(f"{cle} / {sous_cle}", sv)
            else:
                lignes += _md(cle, v)
        lignes.append("")
    RAPPORT_MD.write_text("\n".join(lignes), encoding="utf-8")
    print(f"Rapport mis à jour : {RAPPORT_MD}")


# ---------- JSONL ----------
def ecrire_jsonl(nom, docs):
    SORTIES_DIR.mkdir(parents=True, exist_ok=True)
    chemin = SORTIES_DIR / nom
    with chemin.open("w", encoding="utf-8") as f:
        for d in docs:
            f.write(json.dumps(d, ensure_ascii=False) + "\n")
    print(f"{chemin} : {len(docs)} documents")


def lire_jsonl(chemin):
    with chemin.open(encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


# ---------- Étapes ----------
def etape_collecte(tax):
    sauver_rapport("collecte", {
        "xfund": col_xfund.telecharger(), "xfund_licence": XFUND_LICENCE,
        "ai4privacy": col_ai4p.collecter(), "ai4privacy_licence": AI4P_LICENCE,
    })


def etape_conversion(tax):
    resultat = {"version_taxonomie": tax["version"]}
    docs, stats = tr_ai4p.convertir(tax)
    ecrire_jsonl("ai4privacy_fr.jsonl", docs)
    resultat["ai4privacy"] = stats

    annotations = tr_xfund.charger_annotations()
    resultat["annotations_chargees"] = {k: len(v) for k, v in annotations.items()}
    for split, liste in sorted(col_xfund.documents().items()):
        docs, stats = tr_xfund.convertir(split, liste, tax, annotations)
        ecrire_jsonl(f"xfund_fr_{split}.jsonl", docs)
        resultat[f"xfund_{split}"] = stats
    sauver_rapport("conversion", resultat)


def etape_controle(tax):
    resultat = {}
    for chemin in sorted(SORTIES_DIR.glob("*.jsonl")):
        docs = lire_jsonl(chemin)
        verif = valider(docs, tax)
        entites = [e for d in docs for e in d["entites"]]
        sensibles = [e for e in entites if e["statut"] == "sensible"]
        resultat[chemin.stem] = {
            **verif,
            "entites": len(entites),
            "par_statut": dict(Counter(e["statut"] or "non_annote" for e in entites).most_common()),
            "par_famille": dict(Counter(e["famille"] for e in sensibles).most_common()),
            "par_code": dict(Counter(e["code"] for e in sensibles).most_common()),
            "par_ecriture_sensibles": dict(Counter(e.get("ecriture") or "-" for e in sensibles).most_common()),
        }
        print(f"{chemin.name} : {verif['nb_erreurs']} erreur(s)")
    sauver_rapport("controle", resultat)


ETAPES = {"collecte": etape_collecte, "conversion": etape_conversion, "controle": etape_controle}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--etape", required=True, help="collecte, conversion, controle, tout (ou liste séparée par des virgules)")
    args = parser.parse_args()
    noms = list(ETAPES) if args.etape == "tout" else [e.strip() for e in args.etape.split(",")]
    inconnues = [n for n in noms if n not in ETAPES]
    if inconnues:
        parser.error(f"étape(s) inconnue(s) : {inconnues}")
    tax = charger_taxonomie(TAXONOMIE_FICHIER)
    print(f"Taxonomie v{tax['version']} : {len(tax['codes'])} codes")
    for nom in noms:
        print(f"=== [{nom}] ===")
        ETAPES[nom](tax)


if __name__ == "__main__":
    main()
