"""
Contrôle d'ancrage : chaque valeur texte extraite par le LLM doit se retrouver dans le texte source, après normalisation
(casse, espaces, apostrophes et guillemets, marqueurs de titre et de liste). Valeur absente : retirée (chaîne vidée
dans un objet, élément supprimé d'une liste) ; un objet sans plus aucun texte est supprimé de sa liste.
Mode ascii_seul (rapprochement) : tout caractère non ASCII est retiré des deux côtés avant comparaison, pour un
texte source qui a perdu ses accents (« dchets » pour « déchets ») ; désactivé par défaut (fiche entreprise stricte).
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


def normaliser(texte: str, ascii_seul: bool = False) -> str:
    texte = unicodedata.normalize("NFC", texte or "").translate(EQUIVALENCES)
    texte = RE_MARQUEUR.sub("", texte)
    if ascii_seul:
        texte = texte.encode("ascii", errors="ignore").decode("ascii")
    return RE_ESPACES.sub(" ", texte).strip(PONCTUATION_BORDS).lower()


def contient(source_norm: str, valeur: str, ascii_seul: bool = False) -> bool:
    """La valeur figure-t-elle dans la source déjà normalisée (avec le même ascii_seul) ?"""
    valeur_norm = normaliser(valeur, ascii_seul)
    return bool(valeur_norm) and valeur_norm in source_norm


def _a_du_texte(noeud: Any) -> bool:
    if isinstance(noeud, str):
        return bool(noeud.strip())
    if isinstance(noeud, dict):
        return any(_a_du_texte(v) for v in noeud.values())
    if isinstance(noeud, list):
        return any(_a_du_texte(v) for v in noeud)
    return False


def controler(donnees: Any, source: str, ascii_seul: bool = False) -> Tuple[Any, Dict]:
    """
    Returns:
        (données nettoyées, statistiques {valeurs, ancrees, retirees: [valeurs retirées]}).
    """
    source_norm = normaliser(source, ascii_seul)
    stats = {"valeurs": 0, "ancrees": 0, "retirees": []}

    def ancree(valeur: str) -> bool:
        stats["valeurs"] += 1
        if contient(source_norm, valeur, ascii_seul):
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
