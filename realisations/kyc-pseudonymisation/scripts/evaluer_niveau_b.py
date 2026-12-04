"""
K3 — Évaluation du niveau B (bout en bout sur images XFUND-fr) : OCR, détection, alignement, rendu, mesure ;
K4d — seconde passe guidée par le contrôle (train seulement).

Étapes :
  ocr        OCR RapidOCR de chaque formulaire (train et val), mis en cache (data/ocr/k3/<split>/<image>.json) ;
             mesures sur train seulement : couverture des mots de vérité par les lignes et par les mots découpés,
             IoU du découpage, unités OCR mixtes clé + valeur ; planches de contrôle
  detecter   GLiNER au seuil bas sur le texte OCR, mis en cache (data/predictions/k3/<modèle>/<split>/<image>.json) ;
             les règles sont recalculées à l'évaluation (rapides)
  evaluer    règles ∪ GLiNER au seuil de service, fusion, zones, masque en pixels ; fuite, sur-masquage, clés
             touchées, causes ; balayage des marges et du seuil de couverture X, détail au couple de référence
  controler  K3d-2 : rendu au couple de référence, re-OCR de l'image rendue (cache data/ocr/k3_controle/, invalidé si
             les zones changent), détection de service sur le texte relu hors aplats (GLiNER en cache
             data/predictions/k3_controle/) ; fuite relue (R1), croisement avec la fuite par couverture, rappel du
             contrôle, alertes par page ; diagnostic data/reports/k3_controle_<split>.csv
  rendre     images pseudonymisées (aplats) des premiers formulaires + zones en JSON (data/rendus/k3/<split>/)
  seconde_passe
             K4d-1 : contrôle de la passe 1 (caches de « controler »), alertes sélectionnées selon chaque variante de
             VARIANTES_K4D, réalignées sur les mots relus (marge de service), aplats ajoutés au premier rendu ;
             fuite par couverture, sur-masquage, clés liées / autre texte, puis relecture du nouveau rendu (cache
             data/ocr/k4d/, par empreinte des zones) et fuite relue ; train seulement (val non remesuré, même avec
             --val) ; rapport data/reports/k4d_seconde_passe.{md,json}, fuites relues restantes dans
             data/reports/k4d_seconde_passe_train.csv

Val est réservé à la mesure finale de K3d : « evaluer », « controler » et « rendre » ne le traitent qu'avec --val ;
« seconde_passe » ne le traite jamais.

Usage (depuis realisations\\kyc-pseudonymisation\\scripts) :
  docker compose run --rm explore python scripts/evaluer_niveau_b.py --etape ocr
  options : --splits train val · --limite N (essai) · --forcer (recalcule les caches) · --val (K3d)
"""
import argparse
import csv
import hashlib
import json
import time
from pathlib import Path

from tqdm import tqdm

from mesures_niveau_b import (COLONNES_CONTROLE, COLONNES_DIAGNOSTIC, agreger_controle, agreger_masquage, agreger_ocr,
                              diagnostiquer, mesurer_controle, mesurer_masquage, mesurer_ocr)
from ml.alignement import zones as calculer_zones
from ml.chaine import detections_service         # K4c : configuration de service, définie une seule fois dans ml/
from ml.config import (GLINER_MODELE, GLINER_SEUIL, OCR_BOITES_MOTS, OCR_COTE_MAX, OCR_DET_PARAMS, OCR_DET_TAILLE, OCR_DET_VERSION,
                       OCR_REC_TAILLE, OCR_REC_VERSION, OCR_TOLERANCE_RANGEE, RENDU_MARGE_X, RENDU_MARGE_Y)
from ml.config import MISE_EN_PAGE_ACTIVE
from ml.config import CONTROLE_SEUIL_APLAT, RENDU_ETIQUETTE
from ml.controle import controler, selectionner
from ml.detection.contrat import Detection
from ml.ocr import Ligne, MoteurOCR, lire_document
from ml.rendu import masque, rendre
from ml.taxonomie import charger_taxonomie

# ===================== Paramètres =====================
ROOT = Path(__file__).resolve().parents[1]
ANNOTATIONS_DIR = ROOT / "data" / "annotations"
XFUND_DIR = ROOT / "data" / "raw" / "xfund"
OCR_CACHE_DIR = ROOT / "data" / "ocr" / "k3"
PREDICTIONS_DIR = ROOT / "data" / "predictions" / "k3"
RENDUS_DIR = ROOT / "data" / "rendus" / "k3"
REPORTS_DIR = ROOT / "data" / "reports"
RAPPORT_JSON = REPORTS_DIR / "k3_niveau_b.json"
RAPPORT_MD = REPORTS_DIR / "k3_niveau_b.md"
PLANCHES_DIR = REPORTS_DIR / "k3_planches" / "ocr"
JEUX = {"train": "xfund_fr_train.jsonl", "val": "xfund_fr_val.jsonl"}
SPLITS_MESURES = ["train"]             # val : cache seulement, mesuré une seule fois en K3d (option --val)
SEUIL_COUVERTURE = 0.5                 # part de la boîte d'un mot de vérité couverte par une même boîte lue (K0)
SEUIL_CONTACT = 0.5                    # part d'un mot de vérité couverte pour qu'une unité OCR / un aplat le « touche »
PLANCHES_N = 10                        # formulaires train dessinés (vert vérité, bleu lignes, orange mots)
SEUIL_INFERENCE = 0.02                 # GLiNER mis en cache à seuil bas ; filtrage au seuil de service à l'évaluation
MARGES_X = [0, 8, 16, 24, 32]          # px, marge horizontale balayée (K3b, levier A ; ≈ 25 px par caractère)
MARGE_Y_BALAYAGE = 0                   # px, marge verticale pendant le balayage (la hauteur de ligne suffit)
SEUILS_X = [0.8, 0.9, 0.95]            # couverture minimale d'un mot sensible pour le dire masqué
SEUIL_X_REF = 0.9                      # D3 : seuil de référence (marges de référence : RENDU_MARGE_X / Y)
NB_FUITES_LISTEES = 40                 # valeurs non masquées listées au couple de référence
RENDUS_N = 10                          # formulaires rendus par l'étape « rendre »
DIAGNOSTIC_CSV = REPORTS_DIR / "k3_diagnostic_{split}.csv"   # K3c-0 : fuites et sur-masquage au couple de référence
# K3d-2 : contrôle par re-OCR de l'image rendue
OCR_CONTROLE_DIR = ROOT / "data" / "ocr" / "k3_controle"
PREDICTIONS_CONTROLE_DIR = ROOT / "data" / "predictions" / "k3_controle"
CONTROLE_CSV = REPORTS_DIR / "k3_controle_{split}.csv"
SEUIL_RELU = 0.5                       # R1 : part de la surface d'un mot de vérité recouverte par un mot relu
ALNUM_MIN_RELU = 2                     # R1 : caractères alphanumériques minimaux d'un mot relu
# K4d-1 : seconde passe guidée par le contrôle (train seulement ; val non remesuré)
OCR_K4D_DIR = ROOT / "data" / "ocr" / "k4d"                  # relectures après seconde passe, une par empreinte de zones
RAPPORT_K4D_JSON = REPORTS_DIR / "k4d_seconde_passe.json"
RAPPORT_K4D_MD = REPORTS_DIR / "k4d_seconde_passe.md"
SECONDE_PASSE_CSV = REPORTS_DIR / "k4d_seconde_passe_{split}.csv"
VARIANTES_K4D = [                      # (nom, variante de ml.controle.selectionner, paramètres) ; V0 en premier
    ("V0", "aucune", {}),
    ("V1", "toutes", {}),
    ("V2", "adjacentes", {}),
    ("V3", "regles", {}),
    ("V4-0.1", "score", {"score_min": 0.1}),
    ("V4-0.3", "score", {"score_min": 0.3}),
    ("V4-0.5", "score", {"score_min": 0.5}),
    ("V4-0.7", "score", {"score_min": 0.7}),
]
FORMULAIRES_BRUIT = ["xfund_fr_train_3", "xfund_fr_train_7", "xfund_fr_train_53", "xfund_fr_train_90"]  # fuites
                                       # relues de train dues à l'annotation (backlog 28) : comptées à part
CRITERE_SUR_MASQUAGE_MAX = 0.01        # critère K4d : sur-masquage ≤ V0 + 1 pt
CRITERE_CLES_LIEES_MAX = 0.01          # critère K4d : clés liées touchées ≤ V0 + 1 pt
# ======================================================


# ---------- Utilitaires ----------
def lire_jsonl(chemin: Path) -> list[dict]:
    with chemin.open(encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def index_images() -> dict:
    return {p.name: p for p in XFUND_DIR.rglob("*")
            if p.suffix.lower() in {".jpg", ".jpeg", ".png"} and ".cache" not in p.parts}


def chemin_cache(split: str, image: str) -> Path:
    return OCR_CACHE_DIR / split / f"{Path(image).stem}.json"


def chemin_predictions(split: str, image: str) -> Path:
    return PREDICTIONS_DIR / GLINER_MODELE / split / f"{Path(image).stem}.json"


def charger_ocr(split: str, image: str) -> dict:
    chemin = chemin_cache(split, image)
    if not chemin.exists():
        raise SystemExit(f"OCR absent du cache : {chemin} (lancer d'abord --etape ocr)")
    return json.loads(chemin.read_text(encoding="utf-8"))


def charger_gliner(split: str, image: str) -> list[Detection]:
    chemin = chemin_predictions(split, image)
    if not chemin.exists():
        raise SystemExit(f"Détections GLiNER absentes du cache : {chemin} (lancer d'abord --etape detecter)")
    return [Detection(**d) for d in json.loads(chemin.read_text(encoding="utf-8"))["detections"]]


def splits_autorises(args, etape: str) -> list[str]:
    autorises = [s for s in args.splits if s in SPLITS_MESURES or args.val]
    ignores = sorted(set(args.splits) - set(autorises))
    if ignores:
        print(f"{etape} : {ignores} ignoré(s) (réservé(s) à K3d, option --val)")
    return autorises


def dessiner_planche(chemin_image: Path, doc: dict, doc_ocr: dict, sortie: Path):
    from PIL import Image, ImageDraw
    img = Image.open(chemin_image).convert("RGB")
    dessin = ImageDraw.Draw(img)
    valeurs = {e["id_champ"] for e in doc["entites"]}
    for m in doc["mots"]:
        if m["id_champ"] in valeurs:
            dessin.rectangle(m["boite"], outline=(0, 170, 0), width=5)
    for l in doc_ocr["lignes"]:
        dessin.rectangle(l["boite"], outline=(0, 90, 255), width=3)
    for m in doc_ocr["mots"]:
        dessin.rectangle(m["boite"], outline=(255, 140, 0), width=1)
    sortie.parent.mkdir(parents=True, exist_ok=True)
    img.save(sortie, quality=85)


def empreinte(objet) -> str:
    return hashlib.sha1(json.dumps(objet, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def empreinte_rendu(zs) -> str:
    """Empreinte d'un rendu (zones et étiquetage) : clé des caches de relecture."""
    return empreinte({"zones": [[round(v, 1) for v in z.boite] + [z.code] for z in zs], "etiquette": RENDU_ETIQUETTE})


class MoteurEnCache:
    """Moteur OCR du contrôle : relit le cache préparé si son empreinte (zones et étiquettes du rendu) correspond,
    sinon lance RapidOCR (créé à la demande) sur l'image rendue et écrit le cache (lignes brutes, avant filtrage)."""

    def __init__(self, forcer: bool):
        self.moteur, self.forcer, self.lus = None, forcer, 0
        self.chemin, self.empreinte = None, None

    def preparer(self, chemin: Path, empreinte_rendu: str):
        self.chemin, self.empreinte = chemin, empreinte_rendu

    def lire(self, image) -> list[Ligne]:
        if self.chemin.exists() and not self.forcer:
            cache = json.loads(self.chemin.read_text(encoding="utf-8"))
            if cache.get("empreinte") == self.empreinte:
                return [Ligne(l["texte"], l["boite"], l["score"],
                              tuple((t, b) for t, b in l["mots"]) if l["mots"] else None) for l in cache["lignes"]]
        self.moteur = self.moteur or MoteurOCR()
        lignes = self.moteur.lire(image)
        self.chemin.parent.mkdir(parents=True, exist_ok=True)
        self.chemin.write_text(json.dumps({"empreinte": self.empreinte, "lignes": [
            {"texte": l.texte, "boite": l.boite, "score": l.score, "mots": [list(m) for m in l.mots] if l.mots else None}
            for l in lignes]}, ensure_ascii=False), encoding="utf-8")
        self.lus += 1
        return lignes


class GlinerEnCache:
    """GLiNER au seuil bas sur un texte relu, en cache (invalidé si le texte relu change) ; modèle chargé à la
    demande."""

    def __init__(self, forcer: bool, tax: dict):
        self.forcer, self.tax, self.detecteur, self.inferes = forcer, tax, None, 0

    def detecter(self, texte: str, chemin: Path) -> list[Detection]:
        cle = empreinte(texte)
        if chemin.exists() and not self.forcer:
            cache = json.loads(chemin.read_text(encoding="utf-8"))
            if cache.get("empreinte") == cle:
                return [Detection(**x) for x in cache["detections"]]
        if not texte.strip():
            dets = []
        else:
            if self.detecteur is None:
                from ml.detection.gliner import DetecteurGliner
                self.detecteur = DetecteurGliner(GLINER_MODELE, self.tax)
            dets = self.detecteur.detecter(texte, SEUIL_INFERENCE, garde_fou=False)
        chemin.parent.mkdir(parents=True, exist_ok=True)
        chemin.write_text(json.dumps({"empreinte": cle, "seuil_inference": SEUIL_INFERENCE,
                                      "detections": [x.en_dict() for x in dets]}, ensure_ascii=False),
                          encoding="utf-8")
        self.inferes += 1
        return dets


# ---------- Rapport ----------
def _table(colonnes, lignes):
    sortie = ["| " + " | ".join(colonnes) + " |", "|" + "---|" * len(colonnes)]
    sortie += ["| " + " | ".join("" if v is None else str(v).replace("|", "/") for v in l) + " |" for l in lignes]
    return sortie + [""]


def _rapport_ocr(ocr: dict) -> list[str]:
    L = ["## OCR", "", f"Date {ocr['date']} ; configuration {ocr['configuration']}.", ""]
    L += _table(["split", "formulaires", "images manquantes", "lus cette fois", "temps moyen (s)",
                 "lignes / page", "mots / page", "mots positionnés par RapidOCR"],
                [[s, r["formulaires"], len(r["images_manquantes"]), r["lus_cette_fois"], r["temps_moyen_s"],
                  r["lignes_moyen"], r["mots_moyen"], r.get("part_mots_rapidocr")] for s, r in ocr["splits"].items()])
    for s, r in ocr["splits"].items():
        if "mesures" not in r:
            continue
        m = r["mesures"]
        L += [f"### Mesures {s}", "",
              f"Couverture : mot de vérité couvert à ≥ {ocr['seuil_couverture']} par une même boîte lue.", ""]
        L += _table(["statut", "mots", "couverture par lignes", "couverture par mots", "IoU moyen (mots)"],
                    [[st, v["mots"], v["couverture_lignes"], v["couverture_mots"], v["iou_moyen_mots"]]
                     for st, v in m["par_statut"].items()])
        L += [f"Unités OCR mixtes (touchent une valeur et un mot hors valeur, contact ≥ {ocr['seuil_contact']}) :", ""]
        L += _table(["unités", "touchent une valeur", "mixtes", "part"],
                    [[k, v["touchent_valeur"], v["mixtes"], v["part_mixtes"]] for k, v in m["unites_mixtes"].items()])
    return L


def _rapport_evaluer(ev: dict) -> list[str]:
    ref = ev["reference"]
    L = ["## Fuite et sur-masquage", "",
         f"Date {ev['date']} ; GLiNER {ev['gliner']} au seuil {ev['seuil_gliner']} ∪ règles, fusion par union ; "
         f"fuite = valeur sensible dont un mot n'est pas couvert à ≥ X ; sur-masquage = valeur non sensible dont un mot "
         f"est couvert à ≥ {ev['seuil_contact']} ; clés touchées = mots hors valeur couverts à ≥ {ev['seuil_contact']}.",
         ""]
    for s, r in ev["splits"].items():
        L += [f"### {s} ({r['formulaires']} formulaires, {r['detections_par_page']} détections / page)", "",
              f"**Balayage marge horizontale × X** (marge verticale {ev.get('marge_y_balayage', 0)} px)", ""]
        L += _table(["marge x (px)", "X", "fuite", "IC 95 %", "sur-masquage", "clés touchées", "causes"],
                    [[b["marge"], b["seuil_x"], b["fuite"], b["ic95_fuite"], b["sur_masquage"], b["cles_touchees"],
                      b["causes"]] for b in r["balayage"]])
        a = r["reference"]
        L += [f"**Référence : marge x {ref['marge_x']} / y {ref['marge_y']} px, X = {ref['seuil_x']}**", "",
              f"Valeurs sensibles {a['n']} ; fuite {a['fuite']} (IC 95 % {a['ic95_fuite']}, dont {a['partielles']} "
              f"partielles) ; causes {a['causes']} ; sur-masquage {a['sur_masquage']} (IC 95 % {a['ic95_sur_masquage']}, "
              f"{a['non_sensibles']} valeurs) ; mots hors valeur touchés {a['cles_touchees']} ({a['mots_cles']} mots), "
              f"dont clés liées {a.get('cles_liees_touchees')} ({a.get('mots_cles_lies')} mots) et autre texte "
              f"{a.get('autre_texte_touche')} ({a.get('mots_autre_texte')} mots).", ""]
        for cle in ("famille", "code"):
            L += _table([cle, "n", "fuite", "IC 95 %", "partielles", "causes"],
                        [[k, v["n"], v["fuite"], v["ic95_fuite"], v["partielles"], v["causes"]]
                         for k, v in a[f"par_{cle}"].items()])
        L += ["**Valeurs non masquées (extrait)**", ""]
        L += _table(["id", "code", "état", "cause", "origine"],
                    [[f["id"], f["code"], f["etat"], f["cause"], f["origine"]] for f in r["fuites"]])
    return L


def _rapport_controle(c: dict) -> list[str]:
    ref = c["reference"]
    L = ["## Contrôle (re-OCR de l'image rendue)", "",
         f"Date {c['date']} ; rendu au couple de référence (marge x {ref['marge_x']} px, X = {ref['seuil_x']}) ; "
         f"mots relus couverts à ≥ {c['seuil_aplat']} par un aplat écartés ; détection de service sur le texte relu ; "
         f"fuite relue (R1) = valeur sensible dont un mot de vérité est recouvert à ≥ {c['seuil_relu']} par un mot "
         f"relu hors aplat d'au moins {c['alnum_min_relu']} caractères alphanumériques.", ""]
    for s, a in c["splits"].items():
        L += [f"### {s} ({a['pages']} formulaires, {a['n']} valeurs sensibles)", ""]
        L += _table(["fuite relue", "IC 95 %", "fuite par couverture", "rappel du contrôle (relues)",
                     "rappel du contrôle (couverture)", "alertes / page", "part de fausses alertes",
                     "mots écartés / page"],
                    [[f"{a['fuite_relue']} ({a['fuites_relues']})", a["ic95_fuite_relue"],
                      f"{a['fuite_couverture']} ({a['fuites_couverture']})", a["rappel_controle_relues"],
                      a["rappel_controle_couverture"], a["alertes_par_page"], a["part_fausses_alertes"],
                      a["mots_ecartes_par_page"]]])
        L += ["**Croisement fuite relue × fuite par couverture**", ""]
        L += _table(["cas", "valeurs"], [[k, v] for k, v in a["croisement"].items()])
        L += _table(["famille", "n", "fuite relue", "IC 95 %"],
                    [[k, v["n"], v["fuite_relue"], v["ic95"]] for k, v in a["par_famille"].items()])
    return L


def rapport_markdown(rapport: dict) -> str:
    L = ["# K3 — Niveau B (images XFUND-fr)", ""]
    if rapport.get("ocr"):
        L += _rapport_ocr(rapport["ocr"])
    if rapport.get("evaluer"):
        L += _rapport_evaluer(rapport["evaluer"])
    if rapport.get("controle"):
        L += _rapport_controle(rapport["controle"])
    return "\n".join(L)


def sauver_rapport(section: str, resultat: dict):
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    rapport = json.loads(RAPPORT_JSON.read_text(encoding="utf-8")) if RAPPORT_JSON.exists() else {}
    rapport[section] = {"date": time.strftime("%Y-%m-%d %H:%M:%S"), **resultat}
    RAPPORT_JSON.write_text(json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8")
    RAPPORT_MD.write_text(rapport_markdown(rapport), encoding="utf-8")
    print(f"Rapport mis à jour : {RAPPORT_MD}")


def rapport_seconde_passe_md(res: dict) -> str:
    """Rapport K4d-1 (fichier à part du rapport K3)."""
    c = res["critere"]
    L = ["# K4d — Seconde passe guidée par le contrôle (train)", "",
         f"Date {res['date']} ; {res['split']} : {res['pages']} formulaires, {res['n']} valeurs sensibles "
         f"({res['n_hors_bruit']} hors bruit) ; val non remesuré. Rendu au couple de référence (marge x "
         f"{res['reference']['marge_x']} px, X = {res['reference']['seuil_x']}) ; alertes retenues réalignées sur les "
         f"mots relus avec la même marge. Critère : fuite relue en baisse par rapport à V0, sur-masquage ≤ V0 + "
         f"{c['sur_masquage_max']}, clés liées touchées ≤ V0 + {c['cles_liees_max']}. Hors bruit = hors formulaires "
         f"{', '.join(res['formulaires_bruit'])} (fuites dues à l'annotation, backlog 28).", ""]
    L += _table(["variante", "sélection", "alertes retenues", "zones ajoutées / page", "pages modifiées",
                 "fuite relue (n)", "IC 95 %", "fuite relue hors bruit (n)", "fuite par couverture (n)",
                 "sur-masquage (n)", "clés liées touchées", "autre texte touché", "critère"],
                [[v["nom"], f"{v['variante']} {v['params'] or ''}".strip(), v["alertes_retenues"],
                  v["zones_par_page"], v["pages_modifiees"], f"{v['fuite_relue']} ({v['fuites_relues']})",
                  v["ic95_fuite_relue"], f"{v['fuite_relue_hors_bruit']} ({v['fuites_relues_hors_bruit']})",
                  f"{v['fuite_couverture']} ({v['fuites_couverture']})", f"{v['sur_masquage']} ({v['sur_masquees']})",
                  v["cles_liees_touchees"], v["autre_texte_touche"], v["critere"]] for v in res["variantes"]])
    return "\n".join(L)


# ---------- Étapes ----------
def etape_ocr(args):
    images = index_images()
    moteur, splits = None, {}
    for split in args.splits:
        docs = lire_jsonl(ANNOTATIONS_DIR / JEUX[split])[:args.limite]
        manquantes = [d["id"] for d in docs if d["image"] not in images]
        nouveaux, temps, nb_lignes, nb_mots, nb_rapidocr, mesures = 0, [], [], [], [], []
        for d in tqdm(docs, desc=f"OCR {split}"):
            if d["image"] not in images:
                continue
            chemin = chemin_cache(split, d["image"])
            if chemin.exists() and not args.forcer:
                doc_ocr = json.loads(chemin.read_text(encoding="utf-8"))
            else:
                moteur = moteur or MoteurOCR()
                t = time.perf_counter()
                doc_ocr = lire_document(moteur, images[d["image"]])
                doc_ocr.update(image=d["image"], temps_s=round(time.perf_counter() - t, 2))
                chemin.parent.mkdir(parents=True, exist_ok=True)
                chemin.write_text(json.dumps(doc_ocr, ensure_ascii=False), encoding="utf-8")
                nouveaux += 1
            temps.append(doc_ocr["temps_s"])
            nb_lignes.append(len(doc_ocr["lignes"]))
            nb_mots.append(len(doc_ocr["mots"]))
            nb_rapidocr.append(sum(m.get("source") == "rapidocr" for m in doc_ocr["mots"]))
            if split in SPLITS_MESURES:
                mesures.append(mesurer_ocr(d, doc_ocr, SEUIL_COUVERTURE, SEUIL_CONTACT))
                if len(mesures) <= PLANCHES_N:
                    dessiner_planche(images[d["image"]], d, doc_ocr, PLANCHES_DIR / d["image"])
        moyenne = lambda xs, n=2: round(sum(xs) / len(xs), n) if xs else None
        splits[split] = {"formulaires": len(docs), "images_manquantes": manquantes, "lus_cette_fois": nouveaux,
                         "temps_moyen_s": moyenne(temps), "lignes_moyen": moyenne(nb_lignes, 0),
                         "mots_moyen": moyenne(nb_mots, 0),
                         "part_mots_rapidocr": round(sum(nb_rapidocr) / sum(nb_mots), 4) if sum(nb_mots) else None}
        if split in SPLITS_MESURES:
            splits[split]["mesures"] = agreger_ocr(mesures)
        print(f"{split} : {len(docs)} formulaires, {nouveaux} lus, {len(manquantes)} image(s) manquante(s), "
              f"mots positionnés par RapidOCR {splits[split]['part_mots_rapidocr']}")
    sauver_rapport("ocr", {
        "configuration": {"det": f"{OCR_DET_VERSION} {OCR_DET_TAILLE}", "rec": f"{OCR_REC_VERSION} {OCR_REC_TAILLE}",
                          "det_params": OCR_DET_PARAMS, "cote_max": OCR_COTE_MAX,
                          "tolerance_rangee": OCR_TOLERANCE_RANGEE, "boites_mots": OCR_BOITES_MOTS},
        "seuil_couverture": SEUIL_COUVERTURE, "seuil_contact": SEUIL_CONTACT,
        "limite": args.limite, "splits": splits,
    })


def etape_detecter(args):
    from ml.detection.gliner import DetecteurGliner
    tax = charger_taxonomie()
    detecteur = DetecteurGliner(GLINER_MODELE, tax)
    print(f"{GLINER_MODELE} : {detecteur.modele_id} sur {detecteur.device}")
    for split in args.splits:                    # inférence seule : val peut être mis en cache sans être mesuré
        docs = lire_jsonl(ANNOTATIONS_DIR / JEUX[split])[:args.limite]
        nouveaux, nb = 0, 0
        for d in tqdm(docs, desc=f"GLiNER {split}"):
            sortie = chemin_predictions(split, d["image"])
            if sortie.exists() and not args.forcer:
                continue
            doc_ocr = charger_ocr(split, d["image"])
            t = time.perf_counter()
            dets = detecteur.detecter(doc_ocr["texte"], SEUIL_INFERENCE, garde_fou=False)
            sortie.parent.mkdir(parents=True, exist_ok=True)
            sortie.write_text(json.dumps({"image": d["image"], "seuil_inference": SEUIL_INFERENCE,
                                          "temps_s": round(time.perf_counter() - t, 3),
                                          "detections": [x.en_dict() for x in dets]}, ensure_ascii=False),
                              encoding="utf-8")
            nouveaux, nb = nouveaux + 1, nb + len(dets)
        print(f"{split} : {len(docs)} formulaires, {nouveaux} inférés ({nb} détections au seuil {SEUIL_INFERENCE})")


def etape_evaluer(args):
    from PIL import Image
    tax = charger_taxonomie()
    images = index_images()
    resultat = {"gliner": GLINER_MODELE, "seuil_gliner": GLINER_SEUIL, "mise_en_page": MISE_EN_PAGE_ACTIVE,
                "seuil_contact": SEUIL_CONTACT,
                "seuil_couverture_ocr": SEUIL_COUVERTURE, "marges_x": MARGES_X, "marge_y_balayage": MARGE_Y_BALAYAGE,
                "seuils_x": SEUILS_X,
                "reference": {"marge_x": RENDU_MARGE_X, "marge_y": RENDU_MARGE_Y, "seuil_x": SEUIL_X_REF},
                "limite": args.limite, "splits": {}}
    for split in splits_autorises(args, "evaluer"):
        docs = lire_jsonl(ANNOTATIONS_DIR / JEUX[split])[:args.limite]
        prepares = []
        for d in docs:
            doc_ocr = charger_ocr(split, d["image"])
            largeur, hauteur = Image.open(images[d["image"]]).size
            prepares.append((d, doc_ocr, detections_service(doc_ocr, charger_gliner(split, d["image"]), tax),
                             largeur, hauteur))

        def mesurer(marge_x, marge_y, seuils_x):
            par_x = {x: [] for x in seuils_x}
            for d, doc_ocr, dets, largeur, hauteur in prepares:
                m = masque(calculer_zones(dets, doc_ocr["mots"], marge_x, marge_y), largeur, hauteur)
                for x in seuils_x:
                    par_x[x].append(mesurer_masquage(d, doc_ocr, m, x, SEUIL_CONTACT, SEUIL_COUVERTURE))
            return par_x

        balayage = []
        for marge in tqdm(MARGES_X, desc=f"{split} : balayage des marges"):
            for x, mesures in mesurer(marge, MARGE_Y_BALAYAGE, SEUILS_X).items():
                a = agreger_masquage(mesures, cles=())
                balayage.append({"marge": marge, "seuil_x": x,
                                 **{k: a[k] for k in ("fuite", "ic95_fuite", "sur_masquage", "cles_touchees", "causes")}})
        mesures_ref = mesurer(RENDU_MARGE_X, RENDU_MARGE_Y, [SEUIL_X_REF])[SEUIL_X_REF]
        fuites = [v for m in mesures_ref for v in m["valeurs"] if v["etat"] != "masquee"]

        diagnostic = []                          # K3c-0 : une ligne par fuite, valeur non sensible et mot de clé touchés
        for d, doc_ocr, dets, largeur, hauteur in prepares:
            zs = calculer_zones(dets, doc_ocr["mots"], RENDU_MARGE_X, RENDU_MARGE_Y)
            diagnostic += diagnostiquer(d, doc_ocr, zs, masque(zs, largeur, hauteur), SEUIL_X_REF, SEUIL_CONTACT,
                                        SEUIL_COUVERTURE, marge_x=RENDU_MARGE_X)
        chemin_diag = Path(str(DIAGNOSTIC_CSV).format(split=split))
        with chemin_diag.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=COLONNES_DIAGNOSTIC, delimiter=";")
            w.writeheader()
            w.writerows(diagnostic)
        causes_cles = {}                         # option A : mots hors valeur touchés, genre / cause / source
        for ligne in diagnostic:
            if ligne["type"] == "cle_touchee":
                k = f"{ligne['cle']}/{ligne['cause']}/{ligne['code']}"
                causes_cles[k] = causes_cles.get(k, 0) + 1
        print(f"{split} : diagnostic {len(diagnostic)} lignes -> {chemin_diag}")
        print(f"{split} : mots hors valeur touchés (genre/cause/source) :")
        for k, n in sorted(causes_cles.items(), key=lambda kv: -kv[1]):
            print(f"    {k} : {n}")
        resultat["splits"][split] = {
            "formulaires": len(prepares),
            "detections_par_page": round(sum(len(p[2]) for p in prepares) / len(prepares), 1) if prepares else None,
            "balayage": balayage, "reference": agreger_masquage(mesures_ref),
            "fuites": fuites[:NB_FUITES_LISTEES]}
        a = resultat["splits"][split]["reference"]
        touchees = sum(m["non_sensibles_touchees"] for m in mesures_ref)
        print(f"{split} : {a['n']} valeurs sensibles, {a['non_sensibles']} non sensibles dont {touchees} touchées")
        print(f"{split} : fuite {a['fuite']} {a['ic95_fuite']}, sur-masquage {a['sur_masquage']}, "
              f"clés touchées {a['cles_touchees']}, causes {a['causes']}")
        print(f"{split} : hors valeur touchés {a['cles_touchees']} dont clés liées {a['cles_liees_touchees']} "
              f"({a['mots_cles_lies']} mots), autre texte {a['autre_texte_touche']} ({a['mots_autre_texte']} mots)")
    sauver_rapport("evaluer", resultat)


def etape_controler(args):
    """K3d-2 : contrôle [7] au couple de référence, mesuré contre la vérité (fuite relue R1, rappel du contrôle)."""
    from PIL import Image
    tax = charger_taxonomie()
    images = index_images()
    moteur = MoteurEnCache(args.forcer)
    gliner = GlinerEnCache(args.forcer, tax)
    resultat = {"gliner": GLINER_MODELE, "seuil_gliner": GLINER_SEUIL, "seuil_aplat": CONTROLE_SEUIL_APLAT,
                "seuil_relu": SEUIL_RELU, "alnum_min_relu": ALNUM_MIN_RELU,
                "reference": {"marge_x": RENDU_MARGE_X, "marge_y": RENDU_MARGE_Y, "seuil_x": SEUIL_X_REF},
                "limite": args.limite, "splits": {}}

    for split in splits_autorises(args, "controler"):
        docs = lire_jsonl(ANNOTATIONS_DIR / JEUX[split])[:args.limite]
        mesures, diagnostic = [], []
        for d in tqdm(docs, desc=f"contrôle {split}"):
            doc_ocr = charger_ocr(split, d["image"])
            zs = calculer_zones(detections_service(doc_ocr, charger_gliner(split, d["image"]), tax),
                                doc_ocr["mots"], RENDU_MARGE_X, RENDU_MARGE_Y)
            image = Image.open(images[d["image"]])
            largeur, hauteur = image.size
            m = masque(zs, largeur, hauteur)
            stem = Path(d["image"]).stem
            moteur.preparer(OCR_CONTROLE_DIR / split / f"{stem}.json", empreinte_rendu(zs))
            chemin_gl = PREDICTIONS_CONTROLE_DIR / GLINER_MODELE / split / f"{stem}.json"
            r = controler(rendre(image, zs), m, moteur,
                          lambda doc, chemin_gl=chemin_gl: detections_service(
                              doc, gliner.detecter(doc["texte"], chemin_gl), tax))
            mc = mesurer_controle(d, r.doc_ocr, r.zones, m, SEUIL_X_REF, SEUIL_RELU, ALNUM_MIN_RELU)
            mc["mots_ecartes"] = r.mots_ecartes
            diagnostic += mc.pop("diagnostic")
            mesures.append(mc)
        chemin_csv = Path(str(CONTROLE_CSV).format(split=split))
        with chemin_csv.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=COLONNES_CONTROLE, delimiter=";")
            w.writeheader()
            w.writerows(diagnostic)
        a = agreger_controle(mesures)
        resultat["splits"][split] = a
        print(f"{split} : re-OCR {moteur.lus} pages, GLiNER relu {gliner.inferes} pages ; "
              f"diagnostic {len(diagnostic)} lignes -> {chemin_csv}")
        print(f"{split} : fuite relue {a['fuite_relue']} ({a['fuites_relues']}) {a['ic95_fuite_relue']}, "
              f"fuite par couverture {a['fuite_couverture']} ({a['fuites_couverture']}), croisement {a['croisement']}")
        print(f"{split} : rappel du contrôle {a['rappel_controle_relues']} (relues) / "
              f"{a['rappel_controle_couverture']} (couverture), alertes / page {a['alertes_par_page']}, "
              f"fausses alertes {a['part_fausses_alertes']}, mots écartés / page {a['mots_ecartes_par_page']}")
    sauver_rapport("controle", resultat)


def etape_rendre(args):
    from PIL import Image
    tax = charger_taxonomie()
    images = index_images()
    for split in splits_autorises(args, "rendre"):
        docs = lire_jsonl(ANNOTATIONS_DIR / JEUX[split])[:args.limite or RENDUS_N]
        for d in tqdm(docs, desc=f"rendu {split}"):
            doc_ocr = charger_ocr(split, d["image"])
            dets = detections_service(doc_ocr, charger_gliner(split, d["image"]), tax)
            zs = calculer_zones(dets, doc_ocr["mots"], RENDU_MARGE_X, RENDU_MARGE_Y)
            sortie = RENDUS_DIR / split / f"{Path(d['image']).stem}.png"
            sortie.parent.mkdir(parents=True, exist_ok=True)
            rendre(Image.open(images[d["image"]]), zs).save(sortie)
            sortie.with_suffix(".json").write_text(json.dumps([z.en_dict() for z in zs], ensure_ascii=False),
                                                   encoding="utf-8")
        print(f"{split} : {len(docs)} rendus dans {RENDUS_DIR / split}")


def _critere(v: dict, ref: dict) -> str:
    """Critère K4d par rapport à V0 : fuite relue en baisse, sur-masquage et clés liées touchées ≤ +1 pt."""
    if v is ref:
        return "référence"
    tenu = (v["fuites_relues"] < ref["fuites_relues"]
            and v["sur_masquage"] - ref["sur_masquage"] <= CRITERE_SUR_MASQUAGE_MAX + 1e-9
            and v["cles_liees_touchees"] - ref["cles_liees_touchees"] <= CRITERE_CLES_LIEES_MAX + 1e-9)
    return "tenu" if tenu else "non tenu"


def etape_seconde_passe(args):
    """K4d-1 : seconde passe guidée par le contrôle, variantes VARIANTES_K4D mesurées sur train seulement."""
    from PIL import Image
    split = "train"
    print("seconde_passe : train seulement (K4d : val non remesuré, --val et --splits ignorés)")
    tax = charger_taxonomie()
    images = index_images()
    moteur_k3 = MoteurEnCache(args.forcer)       # relecture du rendu de la passe 1 (cache k3_controle)
    moteur_k4d = MoteurEnCache(args.forcer)      # relecture du rendu après seconde passe (cache k4d, par empreinte)
    gliner = GlinerEnCache(args.forcer, tax)
    docs = lire_jsonl(ANNOTATIONS_DIR / JEUX[split])[:args.limite]
    cumul = {nom: {"masquage": [], "controle": [], "alertes": 0, "zones": 0, "pages_modifiees": 0}
             for nom, _, _ in VARIANTES_K4D}
    diagnostic = []
    for d in tqdm(docs, desc=f"seconde passe {split}"):
        doc_ocr = charger_ocr(split, d["image"])
        zs = calculer_zones(detections_service(doc_ocr, charger_gliner(split, d["image"]), tax),
                            doc_ocr["mots"], RENDU_MARGE_X, RENDU_MARGE_Y)
        image = Image.open(images[d["image"]])
        largeur, hauteur = image.size
        m1 = masque(zs, largeur, hauteur)
        rendu1 = rendre(image, zs)
        stem = Path(d["image"]).stem
        moteur_k3.preparer(OCR_CONTROLE_DIR / split / f"{stem}.json", empreinte_rendu(zs))
        chemin_gl = PREDICTIONS_CONTROLE_DIR / GLINER_MODELE / split / f"{stem}.json"
        r = controler(rendu1, m1, moteur_k3,
                      lambda doc, chemin_gl=chemin_gl: detections_service(
                          doc, gliner.detecter(doc["texte"], chemin_gl), tax))
        for nom, variante, params in VARIANTES_K4D:
            selection = selectionner(r.alertes, r.zones, zs, variante, **params)
            zs2 = calculer_zones(selection, r.doc_ocr["mots"], RENDU_MARGE_X, RENDU_MARGE_Y)
            c = cumul[nom]
            c["alertes"] += len(selection)
            c["zones"] += len(zs2)
            if zs2:
                c["pages_modifiees"] += 1
                m = masque(zs + zs2, largeur, hauteur)
                cle = empreinte_rendu(zs + zs2)
                moteur_k4d.preparer(OCR_K4D_DIR / split / f"{stem}_{cle[:12]}.json", cle)
                doc_relu = controler(rendre(rendu1, zs2), m, moteur_k4d, lambda doc: []).doc_ocr
            else:                                # rien d'ajouté : rendu et relecture de la passe 1
                m, doc_relu = m1, r.doc_ocr
            c["masquage"].append(mesurer_masquage(d, doc_ocr, m, SEUIL_X_REF, SEUIL_CONTACT, SEUIL_COUVERTURE))
            mc = mesurer_controle(d, doc_relu, [], m, SEUIL_X_REF, SEUIL_RELU, ALNUM_MIN_RELU)
            diagnostic += [{"variante": nom, **ligne} for ligne in mc.pop("diagnostic")]
            c["controle"].append(mc)

    variantes = []
    for nom, variante, params in VARIANTES_K4D:
        c = cumul[nom]
        a_m = agreger_masquage(c["masquage"], cles=())
        a_c = agreger_controle(c["controle"])
        hors_bruit = [v for mc in c["controle"] for v in mc["valeurs"] if v["id"] not in FORMULAIRES_BRUIT]
        frb = sum(v["fuite_relue"] for v in hors_bruit)
        pages = len(c["controle"])
        variantes.append({
            "nom": nom, "variante": variante, "params": params, "alertes_retenues": c["alertes"],
            "zones_par_page": round(c["zones"] / pages, 2) if pages else None, "pages_modifiees": c["pages_modifiees"],
            "fuite_relue": a_c["fuite_relue"], "fuites_relues": a_c["fuites_relues"],
            "ic95_fuite_relue": a_c["ic95_fuite_relue"],
            "fuite_relue_hors_bruit": round(frb / len(hors_bruit), 4) if hors_bruit else None,
            "fuites_relues_hors_bruit": frb,
            "fuite_couverture": a_c["fuite_couverture"], "fuites_couverture": a_c["fuites_couverture"],
            "sur_masquage": a_m["sur_masquage"], "sur_masquees": sum(mm["non_sensibles_touchees"] for mm in c["masquage"]),
            "non_sensibles": a_m["non_sensibles"], "cles_liees_touchees": a_m["cles_liees_touchees"],
            "autre_texte_touche": a_m["autre_texte_touche"]})
    for v in variantes:
        v["critere"] = _critere(v, variantes[0])

    chemin_csv = Path(str(SECONDE_PASSE_CSV).format(split=split))
    chemin_csv.parent.mkdir(parents=True, exist_ok=True)
    with chemin_csv.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["variante"] + COLONNES_CONTROLE, delimiter=";")
        w.writeheader()
        w.writerows(diagnostic)
    pages = len(cumul[VARIANTES_K4D[0][0]]["controle"])
    n = sum(len(mc["valeurs"]) for mc in cumul[VARIANTES_K4D[0][0]]["controle"])
    n_hors_bruit = sum(1 for mc in cumul[VARIANTES_K4D[0][0]]["controle"] for v in mc["valeurs"]
                       if v["id"] not in FORMULAIRES_BRUIT)
    res = {"date": time.strftime("%Y-%m-%d %H:%M:%S"), "split": split, "pages": pages, "n": n,
           "n_hors_bruit": n_hors_bruit, "limite": args.limite, "formulaires_bruit": FORMULAIRES_BRUIT,
           "reference": {"marge_x": RENDU_MARGE_X, "marge_y": RENDU_MARGE_Y, "seuil_x": SEUIL_X_REF},
           "critere": {"sur_masquage_max": CRITERE_SUR_MASQUAGE_MAX, "cles_liees_max": CRITERE_CLES_LIEES_MAX},
           "relectures": moteur_k3.lus + moteur_k4d.lus, "variantes": variantes}
    RAPPORT_K4D_JSON.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    RAPPORT_K4D_MD.write_text(rapport_seconde_passe_md(res), encoding="utf-8")
    print(f"{split} : {pages} formulaires, {n} valeurs sensibles ; relectures {res['relectures']}, "
          f"GLiNER relu {gliner.inferes} pages ; fuites relues restantes -> {chemin_csv}")
    for v in variantes:
        print(f"  {v['nom']:7} alertes {v['alertes_retenues']:4} ; fuite relue {v['fuite_relue']} "
              f"({v['fuites_relues']}, hors bruit {v['fuites_relues_hors_bruit']}) ; couverture "
              f"{v['fuite_couverture']} ; sur-masquage {v['sur_masquage']} ; clés liées {v['cles_liees_touchees']} ; "
              f"autre texte {v['autre_texte_touche']} ; {v['critere']}")
    print(f"Rapport : {RAPPORT_K4D_MD}")


ETAPES = {"ocr": etape_ocr, "detecter": etape_detecter, "evaluer": etape_evaluer, "controler": etape_controler,
          "rendre": etape_rendre, "seconde_passe": etape_seconde_passe}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--etape", required=True, choices=list(ETAPES))
    parser.add_argument("--splits", nargs="+", default=list(JEUX), choices=list(JEUX))
    parser.add_argument("--limite", type=int, default=None, help="nombre de formulaires par split (essai)")
    parser.add_argument("--forcer", action="store_true", help="recalcule les caches (OCR, GLiNER)")
    parser.add_argument("--val", action="store_true", help="autorise la mesure et le rendu de val (K3d seulement)")
    args = parser.parse_args()
    ETAPES[args.etape](args)


if __name__ == "__main__":
    main()
