"""Collecte XFUND-fr : JSON (Hugging Face) + images (release GitHub). Idempotent : rien n'est retéléchargé."""
import json
import urllib.request
import zipfile

from pipeline.config import XFUND_DIR, XFUND_IMAGES_URL, XFUND_LANGUE, XFUND_REPO, XFUND_SPLITS


def _jsons():
    return [p for p in XFUND_DIR.rglob(f"{XFUND_LANGUE}.*.json") if ".cache" not in p.parts]


def telecharger() -> dict:
    XFUND_DIR.mkdir(parents=True, exist_ok=True)
    if len(_jsons()) < len(XFUND_SPLITS):
        from huggingface_hub import snapshot_download
        print(f"Téléchargement {XFUND_REPO} -> {XFUND_DIR}")
        snapshot_download(repo_id=XFUND_REPO, repo_type="dataset", local_dir=XFUND_DIR,
                          allow_patterns=[f"data/{XFUND_LANGUE}.*.json", "README.md"])
    else:
        print("XFUND : JSON déjà présents")

    for split in XFUND_SPLITS:
        archive = XFUND_DIR / "images" / f"{XFUND_LANGUE}.{split}.zip"
        if not archive.exists():
            archive.parent.mkdir(parents=True, exist_ok=True)
            url = XFUND_IMAGES_URL.format(langue=XFUND_LANGUE, split=split)
            print(f"Téléchargement {url}")
            urllib.request.urlretrieve(url, archive)
        cible = archive.with_suffix("")
        if not cible.exists():
            print(f"Extraction {archive.name}")
            with zipfile.ZipFile(archive) as z:
                z.extractall(cible)

    docs = documents()
    images = index_images()
    return {split: {"formulaires": len(liste), "images_trouvees": sum(fname(d) in images for d in liste)}
            for split, liste in docs.items()}


def documents() -> dict:
    """{split: [documents XFUND]} (format d'origine, clé « documents »)."""
    docs = {}
    for chemin in _jsons():
        contenu = json.loads(chemin.read_text(encoding="utf-8"))
        nom = chemin.stem.lower()
        split = "val" if "val" in nom else "train" if "train" in nom else nom
        docs.setdefault(split, []).extend(contenu.get("documents", []))
    return docs


def index_images() -> dict:
    return {p.name: p for p in XFUND_DIR.rglob("*")
            if p.suffix.lower() in {".jpg", ".jpeg", ".png"} and ".cache" not in p.parts}


def fname(doc: dict) -> str | None:
    return (doc.get("img") or {}).get("fname")


def boite(b: list) -> list:
    """Boîte XFUND (4 ou 8 coordonnées) -> [x0, y0, x1, y1]."""
    return [min(b[0::2]), min(b[1::2]), max(b[2::2]), max(b[3::2])]


def cle_par_valeur(doc: dict) -> dict:
    """{id de la valeur (answer): id de sa clé (question)} d'après les liens XFUND."""
    entites = {e["id"]: e for e in doc.get("document", [])}
    liens = {}
    for e in entites.values():
        for a, b in e.get("linking", []):
            ea, eb = entites.get(a), entites.get(b)
            if ea and eb and ea.get("label") == "question" and eb.get("label") == "answer":
                liens.setdefault(b, a)
    return liens
