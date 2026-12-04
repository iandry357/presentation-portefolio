"""Clés de formulaire (K3c) : normalisation (identique à pipeline/transformation/taxonomie.py, contrôlée par un test),
lexique versionné (scripts/construire_lexique.py), reconnaissance d'un intitulé de clé."""
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

import yaml

from ml.config import LEXIQUE_CLES_FICHIER, MISE_EN_PAGE_CONTIENT_MOTS_MAX

Reconnaissance = tuple[str, str | None, str]     # statut, code, origine (« cle », « egal », « contient »)


def sans_accents(texte: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texte) if not unicodedata.combining(c))


def normaliser_cle(texte: str) -> str:
    """« Prénom* : » -> « prenom » ; « Nom, prénom: » -> « nom, prenom »."""
    t = sans_accents(texte).lower().replace("’", "'")
    t = re.sub(r"[:*]", " ", t)
    t = re.sub(r"\s+", " ", t).strip(" .")
    return t


@lru_cache(maxsize=4)
def charger_lexique(chemin: Path = LEXIQUE_CLES_FICHIER) -> dict:
    lexique = yaml.safe_load(Path(chemin).read_text(encoding="utf-8"))
    for champ in ("version", "generiques", "cles"):
        if champ not in lexique:
            raise ValueError(f"Lexique {chemin} : champ « {champ} » manquant (relancer scripts/construire_lexique.py)")
    return lexique


def reconnaitre(intitule: str, lexique: dict) -> Reconnaissance | None:
    """Clé connue (intitulé exact vu dans train), puis règle générique « egal », puis règle « contient » (intitulé
    d'au plus MISE_EN_PAGE_CONTIENT_MOTS_MAX mots) ; None si l'intitulé n'est pas une clé reconnue."""
    cle = normaliser_cle(intitule)
    if not cle:
        return None
    if cle in lexique["cles"]:
        d = lexique["cles"][cle]
        return d["statut"], d.get("code"), "cle"
    for g in lexique["generiques"]:
        if g["type"] == "egal" and cle == g["motif"]:
            return g["statut"], g.get("code"), "egal"
    if len(cle.split()) <= MISE_EN_PAGE_CONTIENT_MOTS_MAX:
        for g in lexique["generiques"]:
            if g["type"] == "contient" and re.search(rf"(^|[\s,/(]){re.escape(g['motif'])}($|[\s,/).])", cle):
                return g["statut"], g.get("code"), "contient"
    return None
