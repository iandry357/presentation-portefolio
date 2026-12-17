"""Collecte de l'échantillon français d'ai4privacy (graine fixe). Réutilise le fichier de K0 s'il existe."""
import json

from tqdm import tqdm

from pipeline.config import AI4P_BUFFER, AI4P_FICHIER, AI4P_LANGUE, AI4P_N, AI4P_REPO, SEED


def collecter() -> dict:
    if AI4P_FICHIER.exists():
        print(f"ai4privacy : échantillon déjà présent ({AI4P_FICHIER.name})")
        return {"exemples": sum(1 for _ in lire()), "source": "fichier existant"}

    from datasets import load_dataset
    flux = load_dataset(AI4P_REPO, split="train", streaming=True)
    flux = flux.filter(lambda ex: str(ex["language"]).lower().startswith(AI4P_LANGUE))
    flux = flux.shuffle(seed=SEED, buffer_size=AI4P_BUFFER)

    AI4P_FICHIER.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with AI4P_FICHIER.open("w", encoding="utf-8") as f:
        for ex in tqdm(flux.take(AI4P_N), total=AI4P_N, desc="ai4privacy-fr"):
            spans = ex["privacy_mask"]
            if isinstance(spans, str):
                spans = json.loads(spans)
            spans = [{"start": s.get("start"), "end": s.get("end"),
                      "label": s.get("label"), "value": s.get("value")} for s in spans]
            f.write(json.dumps({"texte": ex["source_text"], "spans": spans}, ensure_ascii=False) + "\n")
            n += 1
    return {"exemples": n, "source": AI4P_REPO}


def lire():
    with AI4P_FICHIER.open(encoding="utf-8") as f:
        for ligne in f:
            if ligne.strip():
                yield json.loads(ligne)
