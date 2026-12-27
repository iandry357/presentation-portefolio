"""
Configuration du pipeline Agence 402 — activité, offres et postes ouverts (agence402.com), rapprochement par LLM local.
robots.txt du 2026-12-27 (exploration/robots_2026-12-27.txt) : /intranet/, /interne/, /propositions/, /api/ interdits.
Seules les URL du sitemap sont lues, chacune contrôlée par le robots.txt du jour.
"""
import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

# GCP / BigQuery (compte de service SG, comme Wavestone)
GCP_PROJECT_ID = os.environ.get("GCP_PROJECT_ID", "gen-lang-client-0989575872")
GCP_SA_KEY_PATH = BASE_DIR / os.environ.get("GCP_SA_KEY_PATH", "gcp_sa_sg.json")
BQ_DATASET = os.environ.get("BQ_DATASET", "agence402")

# LLM local (Ollama sur la machine hôte)
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://host.docker.internal:11434")
MODELE_EXTRACTION = os.environ.get("MODELE_EXTRACTION", "gemma4:e4b")
MODELE_RAPPROCHEMENT = os.environ.get("MODELE_RAPPROCHEMENT", "gemma4:e4b")
NUM_CTX = int(os.environ.get("NUM_CTX", "8192"))   # pages courtes ; résumé ≈ fiche JSON complète

# Site
SITE_BASE_URL = "https://agence402.com"
SITEMAP_URL = f"{SITE_BASE_URL}/sitemap.xml"
ROBOTS_URL = f"{SITE_BASE_URL}/robots.txt"
SITE_USER_AGENT = "portfolio-cv-bot/1.0"
SITE_REQUEST_DELAY = 1.0      # secondes entre deux requêtes (pas de Crawl-delay déclaré)
SITE_TIMEOUT = 15
LONGUEUR_MIN_TEXTE = 200      # en dessous : page signalée (extraction probablement ratée)
PREFIXES_EXCLUS = ["/en/"]    # miroir anglais écarté
PAGES_EXCLUES = ["contact.html", "candidature-spontanee.html"]   # formulaires, sans contenu utile
# Type de page déduit du nom de fichier (premier motif qui correspond) ; relevé sur le sitemap du 2026-12-27
TYPES_PAGE = [
    ("poste", r"^emploi-"),
    ("recrutement", r"^nous-rejoindre\.html$"),
    ("offre", r"^(gouvernance-ia|solutions-ia|serveurs-ia|formations)\.html$"),
    ("secteurs", r"^domaines\.html$"),
    ("equipe", r"^equipe\.html$"),
    ("outils", r"^outils\.html$"),
    ("accueil", r"^$"),
]
TYPE_PAGE_AUTRE = "autre"

# Chemins (racine = /app dans le conteneur)
DATA_DIR = BASE_DIR / "data"
PAGES_DIR = DATA_DIR / "pages"
EXTRACTION_DIR = DATA_DIR / "extraction"
FICHIER_PROFIL = DATA_DIR / "profil.json"