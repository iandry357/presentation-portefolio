"""
K2 — Évaluation du niveau A (NER sur texte, sans OCR) : GLiNER et règles.

Étapes :
  inferer   prédictions GLiNER au seuil bas sur chaque jeu, mises en cache (data/predictions/k2/<modèle>/<jeu>.jsonl)
  temps     temps d'inférence en CPU sur un sous-échantillon ai4privacy (cible OVH)
  evaluer   (K2c) fusion avec les règles, balayage des seuils, rapport

Usage (depuis realisations\\kyc-pseudonymisation\\scripts) :
  docker compose run --rm explore python scripts/evaluer_niveau_a.py --etape inferer
"""
import argparse
import gc
import json
import random
import time
from collections import Counter
from pathlib import Path

from tqdm import tqdm

from mesures_niveau_a import agreger, mesurer_document
from ml.config import GLINER_MODELES, GLINER_SEUIL
from ml.detection.contrat import Detection
from ml.detection.gliner import DetecteurGliner, garde_fou_format
from ml.detection.regles import detecter as detecter_regles
from ml.fusion.union import fusionner
from ml.taxonomie import charger_taxonomie

# ===================== Paramètres =====================
ROOT = Path(__file__).resolve().parents[1]
ANNOTATIONS_DIR = ROOT / "data" / "annotations"
PREDICTIONS_DIR = ROOT / "data" / "predictions" / "k2"
REPORTS_DIR = ROOT / "data" / "reports"
RAPPORT_JSON = REPORTS_DIR / "k2_niveau_a.json"
JEUX = {"ai4privacy": "ai4privacy_fr.jsonl", "xfund_train": "xfund_fr_train.jsonl"}
SEUIL_INFERENCE = 0.02                  # seuil bas : le balayage se fait hors ligne sur les scores en cache
TEMPS_N = 100                          # phrases ai4privacy pour la mesure CPU
SEED = 42
RAPPORT_MD = REPORTS_DIR / "k2_niveau_a.md"
SEUILS = [0.02, 0.05] + [round(0.10 + 0.05 * i, 2) for i in range(17)]   # balayage GLiNER, 0,02 à 0,90
SEUILS_MD = [0.02, 0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]   # seuils affichés dans le rapport markdown
CONFIGS = {                                                 # nom : (modèle GLiNER ou None, règles, garde-fou)
    "C1 gliner_multi_pii": ("gliner_multi_pii", False, False),
    "C2 gliner2_pii": ("gliner2_pii", False, False),
    "C3 regles": (None, True, False),
    "C4a gliner_multi_pii+regles": ("gliner_multi_pii", True, False),
    "C4b gliner2_pii+regles": ("gliner2_pii", True, False),
    "C5 gliner2_pii+regles+garde_fou": ("gliner2_pii", True, True),
}
JEU_REFERENCE = "ai4privacy"         # jeu sur lequel le seuil est choisi (cibles du cahier)
NB_EXEMPLES = 20                      # entités non masquées listées par configuration (rapport local)
NB_DIAG = 15                          # clés d'origine listées pour les valeurs non sensibles touchées
# ======================================================


def lire_jsonl(chemin: Path) -> list[dict]:
    with chemin.open(encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def chemin_cache(modele: str, jeu: str) -> Path:
    return PREDICTIONS_DIR / modele / f"{jeu}.jsonl"


def sauver_rapport(section: str, resultat: dict):
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    rapport = json.loads(RAPPORT_JSON.read_text(encoding="utf-8")) if RAPPORT_JSON.exists() else {}
    rapport[section] = {"date": time.strftime("%Y-%m-%d %H:%M:%S"), **resultat}
    RAPPORT_JSON.write_text(json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Rapport mis à jour : {RAPPORT_JSON}")


def _liberer():
    gc.collect()
    try:
        import torch
        torch.cuda.empty_cache()
    except Exception:
        pass


# ---------- Étapes ----------
def etape_inferer(args):
    tax = charger_taxonomie()
    resume = []
    for modele in args.modeles:
        detecteur = DetecteurGliner(modele, tax)
        print(f"{modele} : {detecteur.modele_id} sur {detecteur.device}")
        for jeu in args.jeux:
            docs = lire_jsonl(ANNOTATIONS_DIR / JEUX[jeu])
            sortie = chemin_cache(modele, jeu)
            sortie.parent.mkdir(parents=True, exist_ok=True)
            nb_detections, temps_total = 0, 0.0
            with sortie.open("w", encoding="utf-8") as f:
                for d in tqdm(docs, desc=f"{modele} / {jeu}"):
                    t = time.perf_counter()
                    dets = detecteur.detecter(d["texte"], SEUIL_INFERENCE, garde_fou=False)   # cache brut
                    duree = time.perf_counter() - t
                    temps_total += duree
                    nb_detections += len(dets)
                    f.write(json.dumps({"id": d["id"], "temps_ms": round(1000 * duree, 1),
                                        "detections": [x.en_dict() for x in dets]}, ensure_ascii=False) + "\n")
            resume.append({"modele": modele, "jeu": jeu, "device": detecteur.device, "documents": len(docs),
                           "detections": nb_detections, "temps_total_s": round(temps_total, 1),
                           "cache": str(sortie.relative_to(ROOT))})
            print(f"{sortie} : {len(docs)} documents, {nb_detections} détections")
        del detecteur
        _liberer()
    sauver_rapport("inferer", {"seuil_inference": SEUIL_INFERENCE, "taxonomie": tax["version"], "runs": resume})


def etape_temps(args):
    tax = charger_taxonomie()
    docs = lire_jsonl(ANNOTATIONS_DIR / JEUX["ai4privacy"])
    echantillon = random.Random(SEED).sample(docs, min(TEMPS_N, len(docs)))
    resultats = []
    for modele in args.modeles:
        detecteur = DetecteurGliner(modele, tax, device="cpu")
        detecteur.detecter(echantillon[0]["texte"], SEUIL_INFERENCE)       # chauffe
        temps = []
        for d in tqdm(echantillon, desc=f"{modele} / cpu"):
            t = time.perf_counter()
            detecteur.detecter(d["texte"], SEUIL_INFERENCE)
            temps.append(1000 * (time.perf_counter() - t))
        temps.sort()
        resultats.append({"modele": modele, "phrases": len(temps), "moyenne_ms": round(sum(temps) / len(temps)),
                          "mediane_ms": round(temps[len(temps) // 2]),
                          "p95_ms": round(temps[int(0.95 * (len(temps) - 1))])})
        del detecteur
        _liberer()
    sauver_rapport("temps_cpu", {"graine": SEED, "note": "CPU du poste local, à revérifier sur OVH",
                                 "modeles": resultats})


# ---------- Évaluation ----------
def charger_cache(modele: str, jeu: str) -> dict:
    return {l["id"]: [Detection(**d) for d in l["detections"]] for l in lire_jsonl(chemin_cache(modele, jeu))}


def mesurer(docs, regles, cache, seuil, avec_regles, garde_fou=False):
    mesures = []
    for d in docs:
        brutes = list(regles[d["id"]]) if avec_regles else []
        if cache is not None:
            gliner = [x for x in cache.get(d["id"], []) if x.score >= seuil]
            brutes += garde_fou_format(gliner) if garde_fou else gliner
        mesures.append(mesurer_document(d, brutes, fusionner(d["texte"], brutes)))
    return mesures


def conforme(agregat, cibles) -> bool:
    return all((agregat["par_famille"].get(f) or {}).get("masquage", 1.0) >= c for f, c in cibles.items())


def etape_evaluer(args):
    tax = charger_taxonomie()
    cibles = {f: d["cible_rappel"] for f, d in tax["familles"].items() if d.get("cible_rappel")}
    resultat = {"taxonomie": tax["version"], "seuils": SEUILS, "cibles": cibles,
                "jeu_reference": JEU_REFERENCE, "jeux": {}}
    seuils_ref = {}
    for jeu in sorted(args.jeux, key=lambda j: j != JEU_REFERENCE):         # jeu de référence en premier
        docs = lire_jsonl(ANNOTATIONS_DIR / JEUX[jeu])
        regles = {d["id"]: detecter_regles(d["texte"], tax) for d in docs}
        caches = {m: charger_cache(m, jeu) for m in {c[0] for c in CONFIGS.values() if c[0]}}
        cles_detail = ("famille", "code", "origine") if jeu == "ai4privacy" else ("famille", "code")
        res_jeu = {}
        for nom, (modele, avec_regles, garde_fou) in CONFIGS.items():
            cache = caches.get(modele)
            courbe = [{"seuil": s, **agreger(mesurer(docs, regles, cache, s, avec_regles, garde_fou))}
                      for s in (SEUILS if modele else [None])]
            conformes = [c["seuil"] for c in courbe if conforme(c, cibles)]
            seuil_max = max(conformes) if modele and conformes else None
            if jeu == JEU_REFERENCE and modele:
                seuils_ref[nom] = seuil_max if seuil_max is not None else GLINER_SEUIL
            s_ref = seuils_ref.get(nom, GLINER_SEUIL) if modele else None
            detail = mesurer(docs, regles, cache, s_ref, avec_regles, garde_fou)
            entites = [e for m in detail for e in m["entites"]]
            res_jeu[nom] = {
                "conforme": bool(conformes), "seuil_max_conforme": seuil_max, "seuil_reference": s_ref,
                "au_seuil_reference": agreger(detail, cles_detail),
                "courbe": courbe,
                "exemples_non_masquees": [{k: e[k] for k in ("id", "code", "etat", "texte")}
                                          for e in entites if e["etat"] != "masquee"][:NB_EXEMPLES],
                "non_sensibles_par_cle": Counter(t["origine"] for m in detail
                                                 for t in m["non_sensibles_touchees"]).most_common(NB_DIAG),
                "non_sensibles_par_code": Counter(c for m in detail for t in m["non_sensibles_touchees"]
                                                  for c in t["codes"]).most_common(),
            }
            a = res_jeu[nom]["au_seuil_reference"]
            print(f"{jeu} / {nom} : seuil {s_ref}, masquage {a['masquage']}, précision {a['precision']}")
        resultat["jeux"][jeu] = res_jeu
    sauver_rapport("evaluer", resultat)
    RAPPORT_MD.write_text(rapport_markdown(resultat, list(tax["familles"])), encoding="utf-8")
    print(f"Rapport markdown : {RAPPORT_MD}")


# ---------- Rapport markdown ----------
def _table(colonnes, lignes):
    sortie = ["| " + " | ".join(colonnes) + " |", "|" + "---|" * len(colonnes)]
    sortie += ["| " + " | ".join("" if v is None else str(v).replace("|", "/").replace("\n", " ") for v in l) + " |"
               for l in lignes]
    return sortie + [""]


def _fam(agregat, famille):
    return (agregat["par_famille"].get(famille) or {}).get("masquage")


def rapport_markdown(r, familles):
    colonnes = ["masquage", "partielles", *familles, "précision", "sur-masquage hors entités", "non sensibles touchées"]

    def valeurs(a):
        return [a["masquage"], a["partielles"], *[_fam(a, f) for f in familles], a["precision"],
                a["sur_masquage_hors_entites"], a["sur_masquage_non_sensibles"]]

    L = ["# K2 — Niveau A (texte seul)", "",
         f"Taxonomie v{r['taxonomie']} ; cibles de masquage {r['cibles']} ; seuil choisi sur {r['jeu_reference']} "
         f"(sinon seuil de service {GLINER_SEUIL}).", ""]
    for jeu, res in r["jeux"].items():
        L += [f"## {jeu}", "", "### Synthèse au seuil de référence", ""]
        L += _table(["configuration", "seuil max conforme", "seuil de référence", *colonnes],
                    [[nom, c["seuil_max_conforme"], c["seuil_reference"], *valeurs(c["au_seuil_reference"])]
                     for nom, c in res.items()])
        L += ["### Courbes de seuil", ""]
        for nom, c in res.items():
            if c["seuil_reference"] is not None:
                L += [f"**{nom}**", ""]
                L += _table(["seuil", *colonnes], [[p["seuil"], *valeurs(p)] for p in c["courbe"] if p["seuil"] in SEUILS_MD])
        L += ["### Détail au seuil de référence", ""]
        for nom, c in res.items():
            a = c["au_seuil_reference"]
            for cle in ("code", "origine"):
                if f"par_{cle}" in a:
                    L += [f"**{nom}, par {cle}**", ""]
                    L += _table([cle, "n", "masquage", "partielles", "rappel strict", "rappel partiel"],
                                [[k, v["n"], v["masquage"], v["partielles"], v["rappel_strict"], v["rappel_partiel"]]
                                 for k, v in a[f"par_{cle}"].items()])
        L += ["### Entités non masquées (données synthétiques, rapport local)", ""]
        for nom, c in res.items():
            L += [f"**{nom}**", ""]
            L += _table(["id", "code", "état", "texte"],
                        [[e["id"], e["code"], e["etat"], e["texte"]] for e in c["exemples_non_masquees"]])
        if any(c["non_sensibles_par_cle"] for c in res.values()):
            L += ["### Valeurs non sensibles touchées (au seuil de référence)", ""]
            for nom, c in res.items():
                if c["non_sensibles_par_cle"]:
                    L += [f"**{nom}** : codes détectés {dict(c['non_sensibles_par_code'])}", ""]
                    L += _table(["clé d'origine", "valeurs touchées"], c["non_sensibles_par_cle"])
    return "\n".join(L)

ETAPES = {"inferer": etape_inferer, "temps": etape_temps, "evaluer": etape_evaluer}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--etape", required=True, choices=list(ETAPES))
    parser.add_argument("--modeles", nargs="+", default=list(GLINER_MODELES), choices=list(GLINER_MODELES))
    parser.add_argument("--jeux", nargs="+", default=list(JEUX), choices=list(JEUX))
    args = parser.parse_args()
    ETAPES[args.etape](args)


if __name__ == "__main__":
    main()