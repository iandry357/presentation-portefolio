"""
Contrôle d'ancrage : chaque valeur texte extraite par le LLM doit se retrouver dans le texte source, après normalisation
(casse, espaces, apostrophes et guillemets, marqueurs de titre et de liste). Valeur absente : retirée (chaîne vidée
dans un objet, élément supprimé d'une liste) ; un objet sans plus aucun texte est supprimé de sa liste.
"""
import re
import unicodedata
from typing import Any, Dict, Tuple

EQUIVALENCES = str.maketrans({
    "’": "'", "‘": "'", "‛": "'",
    "«": '"', "»": '"', "“": '"', "”": '"',
    "\u00a0": " ", "\u202f": " ",
    "–": "-", "—": "-",
})
RE_MARQUEUR = re.compile(r"^\s*(#+|-)\s+", re.M)
RE_ESPACES = re.compile(r"\s+")
PONCTUATION_BORDS = " .;:,"


def normaliser(texte: str) -> str:
    texte = unicodedata.normalize("NFC", texte or "").translate(EQUIVALENCES)
    texte = RE_MARQUEUR.sub("", texte)
    return RE_ESPACES.sub(" ", texte).strip(PONCTUATION_BORDS).lower()


def _a_du_texte(noeud: Any) -> bool:
    if isinstance(noeud, str):
        return bool(noeud.strip())
    if isinstance(noeud, dict):
        return any(_a_du_texte(v) for v in noeud.values())
    if isinstance(noeud, list):
        return any(_a_du_texte(v) for v in noeud)
    return False


def controler(donnees: Any, source: str) -> Tuple[Any, Dict]:
    """
    Returns:
        (données nettoyées, statistiques {valeurs, ancrees, retirees: [valeurs retirées]}).
    """
    source_norm = normaliser(source)
    stats = {"valeurs": 0, "ancrees": 0, "retirees": []}

    def ancree(valeur: str) -> bool:
        stats["valeurs"] += 1
        if normaliser(valeur) in source_norm:
            stats["ancrees"] += 1
            return True
        stats["retirees"].append(valeur)
        return False

    def nettoyer(noeud: Any) -> Any:
        if isinstance(noeud, dict):
            propre = {}
            for cle, valeur in noeud.items():
                if isinstance(valeur, str):
                    propre[cle] = valeur if (not valeur.strip() or ancree(valeur)) else ""
                else:
                    propre[cle] = nettoyer(valeur)
            return propre
        if isinstance(noeud, list):
            resultat = []
            for element in noeud:
                if isinstance(element, str):
                    if element.strip() and ancree(element):
                        resultat.append(element)
                else:
                    element = nettoyer(element)
                    if _a_du_texte(element):
                        resultat.append(element)
            return resultat
        return noeud

    return nettoyer(donnees), stats