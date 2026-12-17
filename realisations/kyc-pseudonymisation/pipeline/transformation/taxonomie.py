"""Chargement de la taxonomie versionnée et normalisation des clés de formulaire."""
import re
import unicodedata
from pathlib import Path

import yaml


def charger_taxonomie(chemin: Path) -> dict:
    tax = yaml.safe_load(Path(chemin).read_text(encoding="utf-8"))
    for champ in ("version", "familles", "codes", "statuts_annotation", "correspondances"):
        if champ not in tax:
            raise ValueError(f"Taxonomie {chemin} : champ « {champ} » manquant")
    for code, desc in tax["codes"].items():
        if desc.get("famille") not in tax["familles"]:
            raise ValueError(f"Taxonomie : code {code} rattaché à une famille inconnue ({desc.get('famille')})")
    for jeu in ("ai4privacy",):
        for etiquette, code in tax["correspondances"].get(jeu, {}).items():
            if code not in tax["codes"]:
                raise ValueError(f"Taxonomie : correspondance {jeu}.{etiquette} -> code inconnu {code}")
    return tax


def famille(tax: dict, code: str | None) -> str | None:
    return tax["codes"][code]["famille"] if code else None


def sans_accents(texte: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texte) if not unicodedata.combining(c))


def normaliser_cle(texte: str) -> str:
    """« Prénom* : » -> « prenom » ; « Nom, prénom: » -> « nom, prenom »."""
    t = sans_accents(texte).lower().replace("’", "'")
    t = re.sub(r"[:*]", " ", t)
    t = re.sub(r"\s+", " ", t).strip(" .")
    return t
