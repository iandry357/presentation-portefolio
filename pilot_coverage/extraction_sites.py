"""Règles d'extraction par site (X2) : description ancrée sur le titre de section de l'offre, motifs « offre expirée ».
Une règle s'applique quand l'hôte de la page est sa clé ou un sous-domaine de celle-ci. Les règles s'enrichissent au
fil des captures. Les motifs « offre expirée » sont dans regles/motifs_expiree.json (édition manuelle, puis LLM).
  regle_pour(url)                         règle de description du site, ou None
  description_site(soup, texte_page, r)   (description, méthode) ou ("", "")
  charger_motifs()                        motifs du fichier, contrôlés (ValueError si le fichier est mal formé)
  motif_expiree(texte_page, url)          premier motif actif du site trouvé dans la page, ou ""
  charger_coupures()                      (règles de coupure de regles/coupures/*.json, avertissements)
  couper_page(texte_page, url)            (texte sans les segments retirés, segments retirés) avant l'envoi au LLM
"""
import json
import re
import unicodedata
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlparse

import common

# --- Paramètres configurables ---
LONGUEUR_MIN_REGLE = 200  # en dessous, la règle est jugée en échec et l'extraction générique prend le relais
BALISES_TITRE = ["h1", "h2", "h3"]
CHEMIN_MOTIFS = Path(__file__).resolve().parent / "regles" / "motifs_expiree.json"
CHAMPS_MOTIF = ("site", "motif", "origine", "ajoute_le", "actif")
DOSSIER_COUPURES = Path(__file__).resolve().parent / "regles" / "coupures"
CHAMPS_COUPURE = ("site", "debut", "fins", "ajoute_le", "actif")

REGLES_SITES = {
    "linkedin.com": {
        # Méthode 1 : premier bloc portant cet attribut après le titre de section.
        "titres_section": ["À propos de l’offre d’emploi", "About the job"],
        "bloc_apres_titre": {"data-testid": "expandable-text-box"},
        # Méthode 2 (repli) : texte de la page entre le titre de section et le premier marqueur de fin.
        "fins_section": ["Activer une alerte emploi", "Set alert for similar jobs",
                         "Infos sur les candidats", "À propos de l’entreprise", "About the company"],
    },
    "francetravail.fr": {
        # Méthode 0 : bloc désigné directement (pas de titre de section avant la description). Le détail de l'offre
        # est dans un shadow DOM, gardé par fetch.analyser_html. V1 : descriptif seul (« Critères de l'offre » et
        # « Profil souhaité », dont le salaire, non repris).
        "bloc": {"data-cy": "descriptif"},
        # Descriptions des offres partenaires : « \n » écrits en toutes lettres, convertis en retours à la ligne.
        "barre_n_litterale": True,
    },
}


def _norm(texte):
    """Minuscules, sans accents, apostrophes typographiques unifiées, espaces (et séparateurs de blocs) réduits."""
    texte = unicodedata.normalize("NFKD", texte.replace(common.SEPARATEUR_BLOC, " ").replace("’", "'"))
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


def _par_bloc(soup, regle):
    """Texte du premier élément portant les attributs de regle['bloc'] (retours à la ligne par bloc HTML)."""
    if not regle.get("bloc"):
        return ""
    bloc = soup.find(attrs=regle["bloc"])
    if not bloc:
        return ""
    texte = common.texte_en_lignes(bloc.get_text(" ", strip=True))
    if regle.get("barre_n_litterale"):
        texte = re.sub(r"[ \t]*\\n[ \t]*", "\n", texte)
        texte = re.sub(r"\n{3,}", "\n\n", texte).strip()
    return texte


def _par_titre(soup, regle):
    if not regle.get("bloc_apres_titre"):
        return ""
    titres = {_norm(t) for t in regle["titres_section"]}
    for balise in soup.find_all(BALISES_TITRE):
        if _norm(balise.get_text(" ", strip=True)) in titres:
            bloc = balise.find_next(attrs=regle["bloc_apres_titre"])
            if bloc:
                return common.texte_en_lignes(bloc.get_text(" ", strip=True))  # retours à la ligne par bloc
    return ""


def _par_bornes(texte_page, regle):
    """Repli : texte de la page entre le titre de section et le premier marqueur de fin qui le suit. Recherche sans
    casse, apostrophes unifiées, \\n lu comme une espace (remplacements caractère pour caractère : les positions
    restent celles de l'original)."""
    bas = _bas(texte_page)
    for titre in regle.get("titres_section", []):
        debut = bas.find(titre.replace("’", "'").lower())
        if debut < 0:
            continue
        debut += len(titre)
        fins = [i for i in (bas.find(f.replace("’", "'").lower(), debut) for f in regle.get("fins_section", []))
                if i >= 0]
        fin = min(fins) if fins else len(texte_page)
        return texte_page[debut:fin].strip()
    return ""


def description_site(soup, texte_page, regle):
    """Description par la règle du site : (texte, 'bloc' | 'titre' | 'bornes'), ou ('', '') si la règle échoue."""
    texte = _par_bloc(soup, regle)
    if len(texte) >= LONGUEUR_MIN_REGLE:
        return texte, "bloc"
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


def _bas(texte):
    """Sans casse, apostrophes unifiées, \\n lu comme une espace, caractère pour caractère : les positions restent
    celles de l'original (règles de coupure et bornes écrites sur le texte à plat)."""
    return texte.replace("’", "'").replace("\n", " ").lower()


def _lire_fichier_coupures(chemin):
    try:
        donnees = json.loads(chemin.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ValueError(f"{chemin} mal formé, ligne {e.lineno}, colonne {e.colno} : {e.msg}") from None
    coupures = donnees.get("coupures") if isinstance(donnees, dict) else None
    if not isinstance(coupures, list):
        raise ValueError(f"{chemin} : liste 'coupures' absente")
    for i, c in enumerate(coupures, 1):
        if not isinstance(c, dict):
            raise ValueError(f"{chemin} : règle n° {i} n'est pas un objet {{...}}")
        manquants = [k for k in CHAMPS_COUPURE if k not in c]
        if manquants:
            raise ValueError(f"{chemin} : règle n° {i}, champ(s) manquant(s) : {', '.join(manquants)}")
        site = str(c["site"]).strip().lower()
        if not site or "*" in site:
            raise ValueError(f"{chemin} : règle n° {i}, site vide ou générique ('*' refusé)")
        if not str(c["debut"]).strip():
            raise ValueError(f"{chemin} : règle n° {i}, debut vide")
        if not isinstance(c["fins"], list) or not all(isinstance(f, str) and f.strip() for f in c["fins"]):
            raise ValueError(f"{chemin} : règle n° {i}, fins doit être une liste de textes non vides (ou [])")
        if not isinstance(c["actif"], bool):
            raise ValueError(f"{chemin} : règle n° {i}, actif doit valoir true ou false (sans guillemets)")
        try:
            date.fromisoformat(str(c["ajoute_le"]))
        except ValueError:
            raise ValueError(f"{chemin} : règle n° {i}, ajoute_le doit être au format AAAA-MM-JJ") from None
    return coupures


def charger_coupures(dossier=DOSSIER_COUPURES):
    """Règles de tous les fichiers <AAAA-MM-JJ>.json du dossier, lues à chaque appel, et avertissements.
    Fichiers lus par date croissante : pour un même site et un même debut, la règle la plus récente l'emporte.
    ValueError si un fichier est mal nommé ou mal formé. Dossier absent ou vide : aucune règle."""
    regles, avertissements = {}, []
    if not dossier.is_dir():
        return [], []
    for chemin in sorted(dossier.glob("*.json")):
        try:
            debut_periode = date.fromisoformat(chemin.stem)
        except ValueError:
            raise ValueError(f"{chemin} : nom attendu AAAA-MM-JJ.json (date de début de la période)") from None
        fin_periode = debut_periode + timedelta(days=common.DUREE_PERIODE_COUPURES_JOURS)
        for c in _lire_fichier_coupures(chemin):
            ajoute = date.fromisoformat(str(c["ajoute_le"]))
            if not debut_periode <= ajoute < fin_periode:
                avertissements.append(f"{chemin.name} : règle {c['site']} « {c['debut']} » ajoutée le {ajoute}, "
                                      f"hors période ({debut_periode} → {fin_periode - timedelta(days=1)})")
            cle = (str(c["site"]).strip().lower(), _bas(str(c["debut"]).strip()))
            if cle in regles:
                avertissements.append(f"{chemin.name} : règle {cle[0]} « {c['debut']} » déjà présente dans "
                                      f"{regles[cle]['_fichier']}, remplacée")
            regles[cle] = {**c, "_fichier": chemin.name}
    return list(regles.values()), avertissements


def couper_page(texte_page, url, coupures=None):
    """Retire du texte de page les segments des règles actives du site (debut compris, fin exclue ; sans fin trouvée :
    jusqu'au bout). Première occurrence de debut seulement. Retourne (texte, [(debut, nb_caracteres_retires), ...])."""
    if coupures is None:
        coupures, _ = charger_coupures()
    hote = _hote(url)
    retires = []
    for c in coupures:
        if not c["actif"] or not _du_site(hote, str(c["site"]).strip().lower()):
            continue
        bas = _bas(texte_page)
        debut = bas.find(_bas(c["debut"]))
        if debut < 0:
            continue
        apres = debut + len(c["debut"])
        fins = [i for i in (bas.find(_bas(f), apres) for f in c["fins"]) if i >= 0]
        fin = min(fins) if fins else len(texte_page)
        retires.append((c["debut"], fin - debut))
        texte_page = texte_page[:debut].rstrip() + "\n" + texte_page[fin:].lstrip()
    return texte_page, retires
