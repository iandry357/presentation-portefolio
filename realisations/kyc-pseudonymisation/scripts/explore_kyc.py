"""
K0 — Exploration du POC KYC pseudonymisation.

Étapes (indépendantes, relançables) :
  xfund       téléchargement XFUND-fr, inventaire, statistiques des formulaires, clés fréquentes, licence
  ai4privacy  échantillon français (graine fixe), distribution des étiquettes, licence
  ocr         essai docTR / Tesseract / PaddleOCR sur quelques formulaires XFUND (temps, RAM, rappel des mots)
  gliner      essai à blanc des modèles GLiNER sur l'échantillon ai4privacy (temps, RAM, rappel indicatif)
  tout        les quatre dans l'ordre

Usage (venv-kyc actif, depuis realisations\\kyc-pseudonymisation) :
  python scripts\\explore_kyc.py --etape xfund

Sorties : data/raw/... et data/reports/k0_exploration.json + .md (une section par étape, réécrite à chaque relance)
"""
import argparse
import gc
import json
import os
import random
import re
import sys
import time
import zipfile
from collections import Counter
from pathlib import Path

import psutil
from tqdm import tqdm

# ===================== Paramètres =====================
ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
REPORTS_DIR = DATA_DIR / "reports"
REPORT_JSON = REPORTS_DIR / "k0_exploration.json"
REPORT_MD = REPORTS_DIR / "k0_exploration.md"

SEED = 42

XFUND_REPO = "FrancophonIA/XFUND"
XFUND_LANGUE = "fr"
XFUND_SPLITS = ["train", "val"]
XFUND_IMAGES_URL = "https://github.com/doc-analysis/XFUND/releases/download/v1.0/{langue}.{split}.zip"  # images absentes du dépôt HF
XFUND_LICENCE = "CC BY-NC-SA 4.0 (README du dépôt)"
XFUND_DIR = RAW_DIR / "xfund"
NB_CLES_FREQUENTES = 60

AI4P_REPO = "ai4privacy/open-pii-masking-500k-ai4privacy"
AI4P_LANGUE = "fr"
AI4P_N = 1500
AI4P_BUFFER = 10_000
AI4P_FICHIER = RAW_DIR / "ai4privacy" / "ai4privacy_fr_echantillon.jsonl"

OCR_MOTEURS = ["doctr", "tesseract"]  # paddle : voir l'étape paddle_bench
OCR_N = 3
OCR_SPLIT = "val"
OCR_GPU = True  # docTR seulement ; PaddleOCR installé en CPU, Tesseract CPU
OCR_VISUELS_N = 10  # formulaires annotés (vert = valeurs XFUND, bleu = boîtes lues, rouge = texte lu)
OCR_NON_COUVERTS_MAX = 60  # valeurs non couvertes listées dans le rapport, par configuration
OCR_COUVERTURE_MIN = 0.5  # part minimale de la boîte d'un mot-valeur XFUND couverte par une boîte lue
TESSERACT_CMD = r"C:\Program Files\Tesseract-OCR\tesseract.exe" if sys.platform == "win32" else "tesseract"
TESSERACT_LANG = "fra"

PADDLE_DEFAUT = {"nom": "medium_plein"}  # configuration utilisée par l'étape ocr si « paddle » y est remis
PADDLE_THREADS = 8  # PaddleOCR seulement ; sans effet mesuré (80,6 -> 78,9 s/page)
PADDLE_BENCH_N = 10
PADDLE_BENCH_ETIQUETTE = "diag_10"  # nomme la section du rapport et le dossier des images (bancs précédents conservés)
_MOBILE_V5 = {"det": "PP-OCRv5_mobile_det", "rec": "latin_PP-OCRv5_mobile_rec"}  # secours retenu : limite 1600
_RAPID_V6 = {"moteur": "rapidocr", "version": "PP-OCRv6", "langue": "ch"}  # combinaison du config.yaml par défaut ; catalogue v6 = modèles multi_ uniquement
_SMALL = {**_RAPID_V6, "taille": "small"}
_SEUILS = {"box_thresh": 0.3, "thresh": 0.2}  # meilleur réglage du banc seuils_10 (+1 pt de couverture)
PADDLE_BENCH_CONFIGS = [
    {"nom": "small_bt03_t02", **_SMALL, "det_params": _SEUILS},
    {"nom": "hyb_det_v5mobile", **_SMALL, "det_version": "PP-OCRv5", "det_taille": "mobile"},
    {"nom": "hyb_det_v5mobile_seuils", **_SMALL, "det_version": "PP-OCRv5", "det_taille": "mobile", "det_params": _SEUILS},
    {"nom": "hyb_det_v5server", **_SMALL, "det_version": "PP-OCRv5", "det_taille": "server"},
    # banc seuils_10 : seuils et unclip sans effet notable (couverture 0,928 -> 0,940, 73 boîtes partout) ;
    # banc retenus_10 : paddle mobile v5 1600 (secours) couverture 0,979, valeurs 0,685, 13,3 s/page
]

GLINER_MODELES = [
    "urchade/gliner_multi_pii-v1",
    "fastino/gliner2-privacy-filter-PII-multi",
]
GLINER_N = 20
GLINER_SEUIL = 0.3
GLINER_ETIQUETTES = [
    "first name", "last name", "date of birth", "place of birth",
    "street address", "postal code", "city", "phone number", "email address",
    "iban", "social security number", "identity document number",
]
GLINER_LIMITE_MOTS = 384  # ordre de grandeur de la fenêtre GLiNER, pour repérer les formulaires à découper
NB_EXEMPLES_RAPPORT = 3
# ======================================================


# ---------- Rapport ----------
def charger_rapport():
    if REPORT_JSON.exists():
        return json.loads(REPORT_JSON.read_text(encoding="utf-8"))
    return {}


def _cellule(valeur):
    if isinstance(valeur, (dict, list)):
        valeur = json.dumps(valeur, ensure_ascii=False)
    return str(valeur).replace("|", "/").replace("\n", " ")


def _md_valeur(cle, valeur):
    if isinstance(valeur, list) and valeur and all(isinstance(v, dict) for v in valeur):
        colonnes = list(dict.fromkeys(k for v in valeur for k in v))
        lignes = [f"**{cle}**", "", "| " + " | ".join(colonnes) + " |", "|" + "---|" * len(colonnes)]
        lignes += ["| " + " | ".join(_cellule(v.get(c, "")) for c in colonnes) + " |" for v in valeur]
        return lignes + [""]
    if isinstance(valeur, dict) and valeur and all(not isinstance(v, (dict, list)) for v in valeur.values()):
        lignes = [f"**{cle}**", "", "| clé | valeur |", "|---|---|"]
        lignes += [f"| {_cellule(k)} | {_cellule(v)} |" for k, v in valeur.items()]
        return lignes + [""]
    return [f"- **{cle}** : {_cellule(valeur)}"]


def rapport_markdown(rapport):
    lignes = ["# K0 — Exploration KYC pseudonymisation", ""]
    for etape, resultat in rapport.items():
        lignes += [f"## {etape}", ""]
        for cle, valeur in resultat.items():
            lignes += _md_valeur(cle, valeur)
        lignes.append("")
    return "\n".join(lignes)


def sauver_rapport(etape, resultat):
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    rapport = charger_rapport()
    rapport[etape] = {"date": time.strftime("%Y-%m-%d %H:%M:%S"), **resultat}
    REPORT_JSON.write_text(json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8")
    REPORT_MD.write_text(rapport_markdown(rapport), encoding="utf-8")
    print(f"Rapport mis à jour : {REPORT_MD}")


# ---------- Utilitaires ----------
def licence_hf(repo):
    from huggingface_hub import HfApi
    try:
        info = HfApi().dataset_info(repo)
        carte = info.card_data.to_dict() if info.card_data else {}
        return {"licence": carte.get("license"), "acces_restreint": info.gated}
    except Exception as e:
        return {"licence": None, "erreur_licence": str(e)}


def ram_mo():
    return round(psutil.Process().memory_info().rss / 1e6)


def device_torch():
    """« cuda » si un GPU est visible (masquable par CUDA_VISIBLE_DEVICES=), sinon « cpu »."""
    try:
        import torch
        return "cuda" if torch.cuda.is_available() else "cpu"
    except Exception:
        return "cpu"


def normaliser(mot):
    return re.sub(r"[^\w]", "", mot.lower())


def rappel_mots(verite, lus):
    attendus = Counter(n for n in map(normaliser, verite) if n)
    obtenus = Counter(n for n in map(normaliser, lus) if n)
    total = sum(attendus.values())
    return round(sum((attendus & obtenus).values()) / total, 3) if total else None


# ---------- XFUND ----------
def xfund_documents():
    """{split: [documents]} depuis les JSON au format XFUND d'origine (clé « documents »)."""
    docs = {}
    for chemin in XFUND_DIR.rglob("*.json"):
        if ".cache" in chemin.parts or not chemin.name.startswith(f"{XFUND_LANGUE}."):
            continue
        try:
            contenu = json.loads(chemin.read_text(encoding="utf-8"))
        except Exception:
            continue
        if isinstance(contenu, dict) and "documents" in contenu:
            nom = chemin.stem.lower()
            split = "val" if "val" in nom else "train" if "train" in nom else nom
            docs.setdefault(split, []).extend(contenu["documents"])
    return docs


def index_images():
    return {p.name: p for p in XFUND_DIR.rglob("*")
            if p.suffix.lower() in {".jpg", ".jpeg", ".png"} and ".cache" not in p.parts}


def fname(doc):
    return (doc.get("img") or {}).get("fname")


def etape_xfund():
    from huggingface_hub import snapshot_download
    XFUND_DIR.mkdir(parents=True, exist_ok=True)
    print(f"Téléchargement {XFUND_REPO} -> {XFUND_DIR}")
    snapshot_download(repo_id=XFUND_REPO, repo_type="dataset", local_dir=XFUND_DIR,
                      allow_patterns=[f"data/{XFUND_LANGUE}.*.json", "README.md"])

    import urllib.request
    for split in XFUND_SPLITS:
        archive = XFUND_DIR / "images" / f"{XFUND_LANGUE}.{split}.zip"
        if not archive.exists():
            archive.parent.mkdir(parents=True, exist_ok=True)
            url = XFUND_IMAGES_URL.format(langue=XFUND_LANGUE, split=split)
            print(f"Téléchargement {url}")
            urllib.request.urlretrieve(url, archive)

    for archive in XFUND_DIR.rglob("*.zip"):
        cible = archive.with_suffix("")
        if ".cache" not in archive.parts and not cible.exists():
            print(f"Extraction {archive.name}")
            with zipfile.ZipFile(archive) as z:
                z.extractall(cible)

    fichiers = [p for p in XFUND_DIR.rglob("*") if p.is_file() and ".cache" not in p.parts]
    resultat = {
        **licence_hf(XFUND_REPO), "licence": XFUND_LICENCE,
        "fichiers": len(fichiers),
        "extensions": dict(Counter(p.suffix.lower() for p in fichiers).most_common()),
        "dossiers": sorted({str(p.parent.relative_to(XFUND_DIR)) for p in fichiers})[:30],
    }

    docs = xfund_documents()
    if not docs:
        resultat["format"] = "JSON XFUND d'origine non trouvé : structure à examiner (dossiers, extensions)"
        sauver_rapport("xfund", resultat)
        return

    images = index_images()
    stats, cles = [], Counter()
    for split, liste in sorted(docs.items()):
        nb_mots = [sum(len(e.get("words", [])) for e in d.get("document", [])) for d in liste]
        labels = Counter(e.get("label") for d in liste for e in d.get("document", []))
        stats.append({
            "split": split,
            "formulaires": len(liste),
            "images_trouvees": sum(1 for d in liste if fname(d) in images),
            "mots_moyen": round(sum(nb_mots) / len(nb_mots)) if nb_mots else 0,
            "mots_max": max(nb_mots, default=0),
            f"formulaires_plus_de_{GLINER_LIMITE_MOTS}_mots": sum(n > GLINER_LIMITE_MOTS for n in nb_mots),
            **{f"label_{k}": v for k, v in labels.items()},
        })
        for d in liste:
            for e in d.get("document", []):
                if e.get("label") == "question" and e.get("text", "").strip():
                    cles[e["text"].strip().lower()] += 1

    resultat["format"] = "JSON XFUND d'origine"
    resultat["stats"] = stats
    resultat["cles_frequentes"] = [{"cle": k, "occurrences": v} for k, v in cles.most_common(NB_CLES_FREQUENTES)]
    sauver_rapport("xfund", resultat)


# ---------- ai4privacy ----------
def etape_ai4privacy():
    from datasets import load_dataset
    resultat = licence_hf(AI4P_REPO)
    flux = load_dataset(AI4P_REPO, split="train", streaming=True)
    premier = next(iter(flux))
    resultat["colonnes"] = list(premier.keys())

    col_langue = next((c for c in ("language", "lang", "locale") if c in premier), None)
    col_texte = next((c for c in ("source_text", "text") if c in premier), None)
    col_spans = next((c for c in ("privacy_mask", "spans") if c in premier), None)
    if not (col_langue and col_texte and col_spans):
        resultat["erreur"] = "colonnes langue / texte / spans non reconnues : voir « colonnes »"
        sauver_rapport("ai4privacy", resultat)
        return

    flux = flux.filter(lambda ex: str(ex[col_langue]).lower().startswith(AI4P_LANGUE))
    flux = flux.shuffle(seed=SEED, buffer_size=AI4P_BUFFER)

    AI4P_FICHIER.parent.mkdir(parents=True, exist_ok=True)
    etiquettes, longueurs, n = Counter(), [], 0
    with AI4P_FICHIER.open("w", encoding="utf-8") as f:
        for ex in tqdm(flux.take(AI4P_N), total=AI4P_N, desc="ai4privacy-fr"):
            spans = ex[col_spans]
            if isinstance(spans, str):
                spans = json.loads(spans)
            spans = [{"start": s.get("start"), "end": s.get("end"),
                      "label": s.get("label"), "value": s.get("value")} for s in spans]
            etiquettes.update(s["label"] for s in spans)
            longueurs.append(len(ex[col_texte]))
            f.write(json.dumps({"texte": ex[col_texte], "spans": spans}, ensure_ascii=False) + "\n")
            n += 1

    resultat.update({
        "colonne_langue": col_langue,
        "exemples": n,
        "longueur_moyenne_caracteres": round(sum(longueurs) / n) if n else 0,
        "longueur_max_caracteres": max(longueurs, default=0),
        "fichier": str(AI4P_FICHIER.relative_to(ROOT)),
        "etiquettes": dict(etiquettes.most_common()),
    })
    sauver_rapport("ai4privacy", resultat)


# ---------- OCR ----------
def boite_xfund(b):
    """Boîte XFUND (4 ou 8 coordonnées) -> [x0, y0, x1, y1]."""
    return [min(b[0::2]), min(b[1::2]), max(b[2::2]), max(b[3::2])]


def couvert(v, boites, seuil=OCR_COUVERTURE_MIN):
    """Vrai si la boîte de vérité v est couverte à au moins `seuil` de sa surface par une même boîte lue."""
    aire = max(1e-6, (v[2] - v[0]) * (v[3] - v[1]))
    meilleure = max((max(0.0, min(v[2], b[2]) - max(v[0], b[0])) * max(0.0, min(v[3], b[3]) - max(v[1], b[1]))
                     for b in boites), default=0.0)
    return meilleure / aire >= seuil


def couverture(verites, boites, seuil=OCR_COUVERTURE_MIN):
    """Part des boîtes de vérité couvertes (voir couvert)."""
    if not verites:
        return None
    return round(sum(couvert(v, boites, seuil) for v in verites) / len(verites), 3)


def charger_paddle(config):
    """PaddleOCR selon une configuration ; renvoie (lire, infos), infos["cles_resultat"] = clés d'un résultat brut."""
    from paddleocr import PaddleOCR
    options = dict(use_doc_orientation_classify=False, use_doc_unwarping=False,
                   use_textline_orientation=False, enable_mkldnn=config.get("onednn", False))
    if config.get("det"):
        options["text_detection_model_name"] = config["det"]
    if config.get("rec"):
        options["text_recognition_model_name"] = config["rec"]
    else:
        options["lang"] = "fr"
    if config.get("limite"):
        options["text_det_limit_side_len"] = config["limite"]
        options["text_det_limit_type"] = "max"
    if PADDLE_THREADS:
        options["cpu_threads"] = PADDLE_THREADS
    moteur = PaddleOCR(**options)
    infos = {}

    def lire(chemin):
        lus = []
        for r in moteur.predict(str(chemin)):
            infos["cles_resultat"] = sorted(r.keys()) if hasattr(r, "keys") else str(type(r))
            for texte, poly in zip(r["rec_texts"], r["rec_polys"]):
                xs, ys = [float(p[0]) for p in poly], [float(p[1]) for p in poly]
                lus.append((texte, [min(xs), min(ys), max(xs), max(ys)]))
        return lus
    return lire, infos


def charger_rapidocr(config):
    """RapidOCR (ONNX Runtime par défaut) ; mêmes conventions que charger_paddle."""
    from rapidocr import EngineType, LangDet, LangRec, ModelType, OCRVersion, RapidOCR
    moteur_inference = EngineType(config.get("engine", "onnxruntime"))
    params = {
        "Global.use_cls": False,
        "Global.log_level": "warning",
        "Det.engine_type": moteur_inference,
        "Det.lang_type": LangDet(config.get("det_langue", config["langue"])),
        "Det.model_type": ModelType(config.get("det_taille", config["taille"])),
        "Det.ocr_version": OCRVersion(config.get("det_version", config["version"])),
        "Rec.engine_type": moteur_inference,
        "Rec.lang_type": LangRec(config.get("langue_rec", config["langue"])),
        "Rec.model_type": ModelType(config["taille"]),
        "Rec.ocr_version": OCRVersion(config["version"]),
    }
    if config.get("cote_max"):
        params["Global.max_side_len"] = config["cote_max"]
    if config.get("mots"):
        params["Global.return_word_box"] = True
    for cle, valeur in config.get("det_params", {}).items():
        params[f"Det.{cle}"] = valeur
    moteur = RapidOCR(params=params)
    infos = {}

    def boite(poly):
        xs, ys = [float(p[0]) for p in poly], [float(p[1]) for p in poly]
        return [min(xs), min(ys), max(xs), max(ys)]

    def lire(chemin):
        r = moteur(str(chemin))
        infos["cles_resultat"] = sorted(k for k in vars(r) if not k.startswith("_")) if hasattr(r, "__dict__") else str(type(r))
        if getattr(r, "boxes", None) is None or getattr(r, "txts", None) is None:
            return []
        if config.get("mots"):
            mots = getattr(r, "word_results", None)
            infos.setdefault("format_mots", repr(mots[0])[:200] if mots else None)
            try:
                lus = [(texte, boite(poly)) for ligne in mots for texte, _score, poly in ligne]
                infos["boites"] = "mot"
                return lus
            except Exception as e:
                infos["boites"] = f"ligne (word_results illisible : {type(e).__name__})"
        return [(texte, boite(poly)) for texte, poly in zip(r.txts, r.boxes)]
    return lire, infos


def charger_moteur(nom):
    """Renvoie (fonction chemin_image -> [(texte, [x0, y0, x1, y1])], granularité des boîtes)."""
    if nom == "doctr":
        import torch
        from doctr.io import DocumentFile
        from doctr.models import ocr_predictor
        modele = ocr_predictor(pretrained=True)
        if OCR_GPU and torch.cuda.is_available():
            modele = modele.cuda()

        def lire(chemin):
            page = modele(DocumentFile.from_images([str(chemin)])).pages[0]
            h, w = page.dimensions
            return [(m.value, [m.geometry[0][0] * w, m.geometry[0][1] * h, m.geometry[1][0] * w, m.geometry[1][1] * h])
                    for b in page.blocks for l in b.lines for m in l.words]
        return lire, "mot"

    if nom == "tesseract":
        import pytesseract
        from PIL import Image
        pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD

        def lire(chemin):
            d = pytesseract.image_to_data(Image.open(chemin), lang=TESSERACT_LANG,
                                          output_type=pytesseract.Output.DICT)
            return [(t, [d["left"][i], d["top"][i], d["left"][i] + d["width"][i], d["top"][i] + d["height"][i]])
                    for i, t in enumerate(d["text"]) if t.strip()]
        return lire, "mot"

    if nom == "paddle":
        lire, _ = charger_paddle(PADDLE_DEFAUT)
        return lire, "ligne"

    raise ValueError(f"moteur inconnu : {nom}")


def dessiner_ocr(chemin_image, lus, doc, sortie):
    from PIL import Image, ImageDraw, ImageFont
    img = Image.open(chemin_image).convert("RGB")
    dessin = ImageDraw.Draw(img)
    try:
        police = ImageFont.load_default(size=28)
    except TypeError:  # Pillow < 10.1
        police = ImageFont.load_default()
    for e in doc.get("document", []):
        if e.get("label") == "answer":
            for w in e.get("words", []):
                dessin.rectangle(boite_xfund(w["box"]), outline=(0, 170, 0), width=5)
    for texte, b in lus:
        b = [float(v) for v in b]
        dessin.rectangle(b, outline=(0, 90, 255), width=2)
        dessin.text((b[0], max(0.0, b[1] - 30)), texte, fill=(220, 0, 0), font=police)
    sortie.parent.mkdir(parents=True, exist_ok=True)
    img.save(sortie, quality=85)


def formulaires_ocr(n):
    images = index_images()
    docs = [d for d in xfund_documents().get(OCR_SPLIT, []) if fname(d) in images]
    random.Random(SEED).shuffle(docs)
    return docs[:n], images


def mesurer_lecture(lire, docs, images, dossier_visuels, libelle):
    temps, r_tous, r_valeurs, c_valeurs, nb_boites, non_couverts = [], [], [], [], [], []
    for i, d in enumerate(tqdm(docs, desc=libelle)):
        entites = d.get("document", [])
        valeurs = [w for e in entites if e.get("label") == "answer" for w in e.get("words", [])]
        verite = [w["text"] for e in entites for w in e.get("words", [])]
        t = time.perf_counter()
        lus = lire(images[fname(d)])
        temps.append(time.perf_counter() - t)
        mots = [m for texte, _ in lus for m in texte.split()]
        boites_lues = [[float(v) for v in b] for _, b in lus]
        r_tous.append(rappel_mots(verite, mots))
        r_valeurs.append(rappel_mots([w["text"] for w in valeurs], mots))
        c_valeurs.append(couverture([boite_xfund(w["box"]) for w in valeurs], boites_lues))
        non_couverts += [f"{fname(d)}:{w['text']}" for w in valeurs if not couvert(boite_xfund(w["box"]), boites_lues)]
        nb_boites.append(len(lus))
        if i < OCR_VISUELS_N:
            dessiner_ocr(images[fname(d)], lus, d, dossier_visuels / fname(d))
    moyenne = lambda xs: round(sum(x for x in xs if x is not None) / max(1, sum(x is not None for x in xs)), 3)
    return {
        "formulaires": len(docs), "temps_moyen_s": round(sum(temps) / len(temps), 2),
        "boites_moyen": round(sum(nb_boites) / len(nb_boites)),
        "rappel_mots": moyenne(r_tous), "rappel_mots_valeurs": moyenne(r_valeurs),
        "couverture_valeurs": moyenne(c_valeurs),
        "non_couverts_nb": len(non_couverts),
        "non_couverts": " ; ".join(non_couverts[:OCR_NON_COUVERTS_MAX]),
    }


def etape_ocr():
    docs, images = formulaires_ocr(OCR_N)
    if not docs:
        print(f"Aucun formulaire XFUND « {OCR_SPLIT} » avec image : lancer d'abord --etape xfund")
        return
    device = device_torch() if OCR_GPU else "cpu"
    dossier_visuels = REPORTS_DIR / "ocr_visuels" / device

    resultats = []
    for nom in OCR_MOTEURS:
        print(f"OCR : {nom}")
        try:
            ram0, t0 = ram_mo(), time.perf_counter()
            lire, granularite = charger_moteur(nom)
            chargement = round(time.perf_counter() - t0, 1)
            mesures = mesurer_lecture(lire, docs, images, dossier_visuels / nom, nom)
            resultats.append({"moteur": nom, "boites": granularite, "chargement_s": chargement,
                              "ram_ajoutee_mo": ram_mo() - ram0, **mesures})
        except Exception as e:
            resultats.append({"moteur": nom, "erreur": f"{type(e).__name__}: {e}"})

    sauver_rapport(f"ocr ({device})", {
        "split": OCR_SPLIT, "graine": SEED,
        "note": "rappel = mots de la vérité XFUND retrouvés (multiensemble, texte normalisé) ; "
                "« valeurs » = mots des champs remplis (label answer), là où sont les données personnelles ; "
                "ram_ajoutee_mo fiable pour le premier moteur seulement (même processus)",
        "visuels": str(dossier_visuels.relative_to(ROOT)),
        "moteurs": resultats,
    })


def etape_paddle_bench():
    docs, images = formulaires_ocr(PADDLE_BENCH_N)
    if not docs:
        print(f"Aucun formulaire XFUND « {OCR_SPLIT} » avec image : lancer d'abord --etape xfund")
        return
    dossier_visuels = REPORTS_DIR / "paddle_bench" / PADDLE_BENCH_ETIQUETTE

    resultats, cles = [], None
    for config in PADDLE_BENCH_CONFIGS:
        print(f"PaddleOCR : {config['nom']}")
        lire = None
        try:
            t0 = time.perf_counter()
            charger = charger_rapidocr if config.get("moteur") == "rapidocr" else charger_paddle
            lire, infos = charger(config)
            chargement = round(time.perf_counter() - t0, 1)
            mesures = mesurer_lecture(lire, docs, images, dossier_visuels / config["nom"], config["nom"])
            cles = cles or infos.get("cles_resultat")
            resultats.append({**config, "chargement_s": chargement,
                              **{k: v for k, v in infos.items() if k != "cles_resultat"}, **mesures})
        except Exception as e:
            resultats.append({**config, "erreur": f"{type(e).__name__}: {e}"[:300]})
        finally:
            del lire
            gc.collect()

    sauver_rapport(f"paddle_bench (cpu, {PADDLE_BENCH_ETIQUETTE})", {
        "split": OCR_SPLIT, "graine": SEED, "cpu_disponibles": os.cpu_count(),
        "threads": PADDLE_THREADS or "défaut PaddleOCR",
        "cles_resultat_paddle": cles,
        "visuels": str(dossier_visuels.relative_to(ROOT)),
        "configs": resultats,
    })


# ---------- GLiNER ----------
def charger_gliner(modele_id, device):
    if "gliner2" in modele_id:
        from gliner2 import GLiNER2
        modele = GLiNER2.from_pretrained(modele_id)

        def predire(texte):
            sortie = modele.extract_entities(texte, GLINER_ETIQUETTES)
            return [{"texte": v if isinstance(v, str) else v.get("text", ""), "etiquette": k}
                    for k, vs in sortie.get("entities", {}).items() for v in vs]
        return predire

    from gliner import GLiNER
    modele = GLiNER.from_pretrained(modele_id).to(device)

    def predire(texte):
        return [{"texte": e["text"], "etiquette": e["label"], "score": round(e["score"], 3)}
                for e in modele.predict_entities(texte, GLINER_ETIQUETTES, threshold=GLINER_SEUIL)]
    return predire


def valeur_retrouvee(valeur, predits):
    v = (valeur or "").lower().strip()
    return bool(v) and any(len(p) >= 2 and (v in p or p in v) for p in predits)


def etape_gliner():
    if not AI4P_FICHIER.exists():
        print("Échantillon ai4privacy absent : lancer d'abord --etape ai4privacy")
        return
    device = device_torch()
    lignes = AI4P_FICHIER.read_text(encoding="utf-8").splitlines()
    exemples = [json.loads(l) for l in lignes[:GLINER_N]]

    resultats = []
    for modele_id in GLINER_MODELES:
        print(f"GLiNER : {modele_id}")
        try:
            ram0, t0 = ram_mo(), time.perf_counter()
            predire = charger_gliner(modele_id, device)
            chargement = round(time.perf_counter() - t0, 1)
            temps, trouves, total, nb_entites, apercus = [], 0, 0, 0, []
            for i, ex in enumerate(tqdm(exemples, desc=modele_id.split("/")[-1])):
                t = time.perf_counter()
                entites = predire(ex["texte"])
                temps.append(time.perf_counter() - t)
                nb_entites += len(entites)
                predits = [e["texte"].lower().strip() for e in entites]
                for s in ex["spans"]:
                    total += 1
                    trouves += valeur_retrouvee(s["value"], predits)
                if i < NB_EXEMPLES_RAPPORT:
                    apercus.append({"texte": ex["texte"][:200], "predictions": entites})
            resultats.append({
                "modele": modele_id, "device": device if "gliner2" not in modele_id else "défaut bibliothèque",
                "chargement_s": chargement, "temps_moyen_ms": round(1000 * sum(temps) / len(temps)),
                "ram_ajoutee_mo": ram_mo() - ram0, "entites_predites": nb_entites,
                "rappel_indicatif": round(trouves / total, 3) if total else None,
            })
            resultats.append({"modele": f"{modele_id} (aperçus)", "apercus": apercus})
        except Exception as e:
            resultats.append({"modele": modele_id, "erreur": f"{type(e).__name__}: {e}"})

    sauver_rapport(f"gliner ({device})", {
        "exemples": len(exemples), "seuil": GLINER_SEUIL, "etiquettes": ", ".join(GLINER_ETIQUETTES),
        "note": "rappel indicatif : valeur ai4privacy contenue dans une prédiction (ou l'inverse), toutes étiquettes, "
                "sans correspondance de taxonomie ; la vraie mesure est en K2",
        "modeles": resultats,
    })


# ---------- Main ----------
ETAPES = {"xfund": etape_xfund, "ai4privacy": etape_ai4privacy, "ocr": etape_ocr, "gliner": etape_gliner,
          "paddle_bench": etape_paddle_bench}
ETAPES_TOUT = ["xfund", "ai4privacy", "ocr", "gliner"]  # paddle_bench lancé à part (long)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="K0 — exploration KYC pseudonymisation")
    parser.add_argument("--etape", required=True, choices=[*ETAPES, "tout"])
    args = parser.parse_args()
    for nom in (ETAPES_TOUT if args.etape == "tout" else [args.etape]):
        print(f"\n=== [{nom}] ===")
        ETAPES[nom]()


if __name__ == "__main__":
    main()
