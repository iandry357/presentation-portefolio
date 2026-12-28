"""
Collecteur agence402.com : URL du sitemap (FR seulement), contrôle par le robots.txt du jour,
HTML et texte du <main> (lxml, un bloc par ligne) écrits dans data/pages/<jour>/, index data/pages/<jour>/index.json.
"""
from curses import meta
import hashlib
import json
import logging
import re
import time
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple
from urllib import robotparser
from urllib.parse import urlparse

import requests
import lxml.html
from lxml import etree

from pipeline import config

logger = logging.getLogger(__name__)

HEADERS = {"User-Agent": config.SITE_USER_AGENT}
SITEMAP_NS = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}

# Texte de page : contenu de <main>, un bloc HTML par ligne
BALISES_SUPPRIMEES = ("script", "style", "svg", "noscript", "form", "nav", "button", "img")
BALISES_BLOC = {"div", "section", "aside", "article", "p", "ul", "ol", "li", "dl", "dt", "dd", "tr", "br",
                "h1", "h2", "h3", "h4", "blockquote", "figcaption"}
MARQUEURS = {"h1": "# ", "h2": "## ", "h3": "### ", "h4": "#### ", "li": "- "}
RE_LIGNE_VIDE = re.compile(r"^[#\-\s]*$")          # ligne réduite à un marqueur
RE_SUFFIXE_TITRE = re.compile(r"\s*\|\s*Agence 402\s*$")

def _fetch(url: str) -> Tuple[Optional[bytes], Optional[int]]:
    """Télécharge une URL ; renvoie (octets ou None, code HTTP ou None si erreur réseau)."""
    try:
        resp = requests.get(url, headers=HEADERS, timeout=config.SITE_TIMEOUT)
        if resp.status_code != 200:
            return None, resp.status_code
        return resp.content, 200
    except Exception as e:
        logger.warning(f"⚠️  Téléchargement impossible {url}: {e}")
        return None, None


def _robots() -> robotparser.RobotFileParser:
    """robots.txt du jour ; collecte arrêtée s'il est illisible."""
    contenu, code = _fetch(config.ROBOTS_URL)
    if not contenu:
        raise RuntimeError(f"robots.txt illisible (HTTP {code}) : collecte arrêtée")
    rp = robotparser.RobotFileParser()
    rp.parse(contenu.decode("utf-8", errors="ignore").splitlines())
    return rp


def _urls_sitemap() -> List[str]:
    contenu, code = _fetch(config.SITEMAP_URL)
    if not contenu:
        raise RuntimeError(f"sitemap illisible (HTTP {code}) : collecte arrêtée")
    racine = etree.fromstring(contenu)
    urls = [
        (noeud.findtext("sm:loc", default="", namespaces=SITEMAP_NS) or "").strip()
        for noeud in racine.findall("sm:url", SITEMAP_NS)
    ]
    return [u for u in urls if u]


def _nom_page(url: str) -> str:
    """Nom de fichier de la page ("" pour l'accueil)."""
    return urlparse(url).path.lstrip("/")


def _type_page(nom: str) -> str:
    for type_page, motif in config.TYPES_PAGE:
        if re.search(motif, nom):
            return type_page
    return config.TYPE_PAGE_AUTRE


def _texte_page(page_html: bytes) -> Tuple[str, str]:
    """(titre, texte) : contenu de <main>, un bloc HTML par ligne, titres (#) et éléments de liste (-) marqués."""
    arbre = lxml.html.fromstring(page_html)
    titre = RE_SUFFIXE_TITRE.sub("", (arbre.findtext(".//title") or "").strip())
    racine = arbre.find(".//main")
    if racine is None:
        racine = arbre.find(".//body")
    if racine is None:
        return titre, ""
    for el in list(racine.iter(*BALISES_SUPPRIMEES)):
        el.drop_tree()
    for el in racine.iter():
        if not isinstance(el.tag, str):        # commentaires HTML
            continue
        if el.tag in BALISES_BLOC:
            el.text = "\n" + MARQUEURS.get(el.tag, "") + (el.text or "")
            el.tail = "\n" + (el.tail or "")
        elif el.tag == "span":                 # « PSSI / Protection des données » : spans accolés
            el.tail = " " + (el.tail or "")
    lignes = (" ".join(ligne.split()) for ligne in racine.text_content().splitlines())
    return titre, "\n".join(ligne for ligne in lignes if not RE_LIGNE_VIDE.match(ligne))

def collect() -> List[Dict]:
    """
    Collecte les pages FR du site ; les pages écartées, interdites ou en erreur sont comptées sans arrêter le run.

    Returns:
        Index des pages collectées (une entrée par page), aussi écrit dans data/pages/<jour>/index.json.
    """
    maintenant = datetime.now(timezone.utc)
    dossier = config.PAGES_DIR / maintenant.strftime("%Y-%m-%d")
    dossier.mkdir(parents=True, exist_ok=True)

    rp = _robots()
    time.sleep(config.SITE_REQUEST_DELAY)
    urls = _urls_sitemap()
    time.sleep(config.SITE_REQUEST_DELAY)

    stats = {"sitemap": len(urls), "ecartees": 0, "interdites_robots": 0, "erreurs_http": 0, "courtes": 0, "collectees": 0}
    pages: List[Dict] = []
    for url in urls:
        nom = _nom_page(url)
        if any(urlparse(url).path.startswith(p) for p in config.PREFIXES_EXCLUS) or nom in config.PAGES_EXCLUES:
            stats["ecartees"] += 1
            continue
        if not rp.can_fetch(config.SITE_USER_AGENT, url):
            stats["interdites_robots"] += 1
            logger.warning(f"⛔ Interdite par robots.txt : {url}")
            continue

        page_html, code = _fetch(url)
        time.sleep(config.SITE_REQUEST_DELAY)
        if not page_html:
            stats["erreurs_http"] += 1
            logger.warning(f"⚠️  HTTP {code} : {url}")
            continue

        titre, texte = _texte_page(page_html)
        fichier = (nom or "index.html").removesuffix(".html")
        (dossier / f"{fichier}.html").write_bytes(page_html)
        (dossier / f"{fichier}.txt").write_text(texte, encoding="utf-8")

        if len(texte) < config.LONGUEUR_MIN_TEXTE:
            stats["courtes"] += 1
            logger.warning(f"⚠️  Texte court ({len(texte)} caractères) : {url}")
        pages.append({
            "url": url,
            "fichier": fichier,
            "type_page": _type_page(nom),
            "titre": titre,
            "longueur": len(texte),
            "empreinte": hashlib.sha256(texte.encode("utf-8")).hexdigest()[:16],
            "collecte_le": maintenant.isoformat(timespec="seconds"),
        })
        stats["collectees"] += 1

    (dossier / "index.json").write_text(json.dumps(pages, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info(f"📄 Site agence402.com {json.dumps(stats)}")
    logger.info(f"✅ {len(pages)} pages -> {dossier}")
    return pages