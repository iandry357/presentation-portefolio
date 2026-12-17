"""Chargement de la taxonomie versionnée.
Copie volontaire de la partie chargement de pipeline/transformation/taxonomie.py : l'image ml/ ne dépend pas du pipeline."""
from functools import lru_cache
from pathlib import Path

import yaml

from ml.config import TAXONOMIE_FICHIER


@lru_cache(maxsize=4)
def charger_taxonomie(chemin: Path = TAXONOMIE_FICHIER) -> dict:
    tax = yaml.safe_load(Path(chemin).read_text(encoding="utf-8"))
    for champ in ("version", "familles", "codes", "statuts_annotation", "correspondances"):
        if champ not in tax:
            raise ValueError(f"Taxonomie {chemin} : champ « {champ} » manquant")
    for code, desc in tax["codes"].items():
        if desc.get("famille") not in tax["familles"]:
            raise ValueError(f"Taxonomie : code {code} rattaché à une famille inconnue ({desc.get('famille')})")
    return tax


def famille(tax: dict, code: str) -> str:
    return tax["codes"][code]["famille"]