"""Règles d'extraction par site (X2) : description ancrée sur le titre de section de l'offre, motifs « offre expirée ».
Une règle s'applique quand l'hôte de la page est sa clé ou un sous-domaine de celle-ci. Les règles s'enrichissent au
fil des captures. Les motifs « offre expirée » sont dans regles/motifs_expiree.json (édition manuelle, puis LLM).
  regle_pour(url)                         règle de description du site, ou None
  description_site(soup, texte_page, r)   (description, méthode) ou ("", "")
  charger_motifs()                        motifs du fichier, contrôlés (ValueError si le fichier est mal formé)
  motif_expiree(texte_page, url)          premier motif actif du site trouvé dans la page, ou ""
"""
import json
import re
import unicodedata
from pathlib import Path
from urllib.parse import urlparse

# --- Paramètres configurables ---
LONGUEUR_MIN_REGLE = 200  # en dessous, la règle est jugée en échec et l'extraction générique prend le relais
BALISES_TITRE = ["h1", "h2", "h3"]
CHEMIN_MOTIFS = Path(__file__).resolve().parent / "regles" / "motifs_expiree.json"
CHAMPS_MOTIF = ("site", "motif", "origine", "ajoute_le", "actif")

REGLES_SITES = {
    "linkedin.com": {
        # Méthode 1 : premier bloc portant cet attribut après le titre de section.
        "titres_section": ["À propos de l’offre d’emploi", "About the job"],
        "bloc_apres_titre": {"data-testid": "expandable-text-box"},
        # Méthode 2 (repli) : texte de la page entre le titre de section et le premier marqueur de fin.
        "fins_section": ["Activer une alerte emploi", "Set alert for similar jobs",
                         "Infos sur les candidats", "À propos de l’entreprise", "About the company"],
    },
}


def _norm(texte):
    """Minuscules, sans accents, apostrophes typographiques unifiées, espaces réduits."""
    texte = unicodedata.normalize("NFKD", texte.replace("’", "'"))
    texte = "".join(c for c in texte if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", texte).strip().lower()


def _hote(url):
    return urlparse(url or "").netloc.lower()


def _du_site(hote, site):
    return hote == site or hote.endswith("." + site)


def regle_pour(url):
    hote = _hote(url)
    for site, regle in REGLES_SITES.items():
        if _du_site(hote, site):
            return regle
    return None


def _par_titre(soup, regle):
    if not regle.get("bloc_apres_titre"):
        return ""
    titres = {_norm(t) for t in regle["titres_section"]}
    for balise in soup.find_all(BALISES_TITRE):
        if _norm(balise.get_text(" ", strip=True)) in titres:
            bloc = balise.find_next(attrs=regle["bloc_apres_titre"])
            if bloc:
                return re.sub(r"\s+", " ", bloc.get_text(" ", strip=True)).strip()
    return ""


def _par_bornes(texte_page, regle):
    """Repli : texte de la page entre le titre de section et le premier marqueur de fin qui le suit. Recherche sans
    casse, apostrophes unifiées (remplacement caractère pour caractère : les positions restent celles de l'original)."""
    bas = texte_page.replace("’", "'").lower()
    for titre in regle["titres_section"]:
        debut = bas.find(titre.replace("’", "'").lower())
        if debut < 0:
            continue
        debut += len(titre)
        fins = [i for i in (bas.find(f.replace("’", "'").lower(), debut) for f in regle["fins_section"]) if i >= 0]
        fin = min(fins) if fins else len(texte_page)
        return texte_page[debut:fin].strip()
    return ""


def description_site(soup, texte_page, regle):
    """Description par la règle du site : (texte, 'titre' | 'bornes'), ou ('', '') si la règle échoue."""
    texte = _par_titre(soup, regle)
    if len(texte) >= LONGUEUR_MIN_REGLE:
        return texte, "titre"
    texte = _par_bornes(texte_page, regle)
    if len(texte) >= LONGUEUR_MIN_REGLE:
        return texte, "bornes"
    return "", ""


def charger_motifs(chemin=CHEMIN_MOTIFS):
    """Motifs du fichier, lus à chaque appel (une modification à la main est prise en compte sans relance).
    ValueError avec fichier, ligne et colonne si le JSON est mal formé, ou motif n° si une entrée est invalide."""
    try:
        texte = chemin.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise ValueError(f"{chemin} introuvable") from None
    try:
        donnees = json.loads(texte)
    except json.JSONDecodeError as e:
        raise ValueError(f"{chemin} mal formé, ligne {e.lineno}, colonne {e.colno} : {e.msg}") from None
    motifs = donnees.get("motifs") if isinstance(donnees, dict) else None
    if not isinstance(motifs, list):
        raise ValueError(f"{chemin} : liste 'motifs' absente")
    for i, m in enumerate(motifs, 1):
        if not isinstance(m, dict):
            raise ValueError(f"{chemin} : motif n° {i} n'est pas un objet {{...}}")
        manquants = [c for c in CHAMPS_MOTIF if c not in m]
        if manquants:
            raise ValueError(f"{chemin} : motif n° {i}, champ(s) manquant(s) : {', '.join(manquants)}")
        site = str(m["site"]).strip().lower()
        if not site or "*" in site:
            raise ValueError(f"{chemin} : motif n° {i}, site vide ou générique ('*' refusé)")
        if not str(m["motif"]).strip():
            raise ValueError(f"{chemin} : motif n° {i}, motif vide")
        if not isinstance(m["actif"], bool):
            raise ValueError(f"{chemin} : motif n° {i}, actif doit valoir true ou false (sans guillemets)")
    return motifs


def motif_expiree(texte_page, url):
    """Premier motif actif du site de la page trouvé dans son texte, ou ''."""
    hote = _hote(url)
    actifs = [m["motif"] for m in charger_motifs()
              if m["actif"] and _du_site(hote, str(m["site"]).strip().lower())]
    if not actifs:
        return ""
    bas = _norm(texte_page)
    for motif in actifs:
        if _norm(motif) in bas:
            return motif
    return ""
