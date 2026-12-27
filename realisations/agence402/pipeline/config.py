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

# Rapprochement postes × profil (matching/rapprochement.py)
# Score par règle : couvert = 1, partiel = 0,5, absent ou non évalué = 0 ; « couvert » sans preuve ancrée compte « partiel »
VALEURS_STATUT = {"couvert": 1.0, "partiel": 0.5, "absent": 0.0, "non_evalue": 0.0}
POIDS_PROFIL = 3        # critères « Votre profil »
POIDS_ATOUTS = 1        # critères « Les plus »
SEUILS_NIVEAU = [(70, "fort"), (50, "moyen"), (0, "faible")]   # score sur 100, premier seuil atteint
# Critère d'années d'expérience : écarté de l'évaluation et du score (années calculées à part, pour information)
MOTIF_CRITERE_EXPERIENCE = r"ans d.exp[ée]rience"
MOTIF_STAGE = r"stagiaire|\bstage\b"     # expériences exclues du calcul des années
# Expériences de recherche (bloc d'expérience du profil, accents perdus compris : « thse ») ; années calculées à part
MOTIF_RECHERCHE = r"laboratoire|recherche(?! d.emploi)|\bANR\b|IRISA|LIFAT|INRAE|IRSTEA|MNHN|th[eè]?se"
PREFIXE_FAIT_RECHERCHE = "Recherche :"   # faits de CONTEXTE_CANDIDAT comparés au parcours des fondateurs (années communes)
# Étapes de recherche dans le parcours des fondateurs (entreprise.json), pour les années communes calculées par règle
MOTIF_RECHERCHE_FONDATEURS = r"recherche|data science|machine learning"
# Contrôle de pertinence d'une preuve « couvert » : au moins un terme significatif commun avec le critère
# (comparaison sur les LONGUEUR_RACINE premiers caractères, termes d'au moins LONGUEUR_MIN_TERME caractères)
LONGUEUR_MIN_TERME = 4
LONGUEUR_RACINE = 5
# Faits fournis au LLM en plus du profil (les preuves peuvent en être tirées) : un fait court par ligne, à tenir à jour
CONTEXTE_CANDIDAT = [
    "Formation : Master en systèmes d'information pour l'aide à la décision (informatique, orientation data science)",
    "Langues : français courant ; anglais : compétence professionnelle complète",
    "Recherche : stage de recherche au LIFAT sur les systèmes de recommandation pour SAP WebIntelligence, "
    "en appui à une thèse (2017)",
    "Recherche : stage de recherche LIFAT et CESR, comparaison d'exemplaires de livres anciens de la Renaissance "
    "par réseau siamois en deep learning (2018)",
    "Recherche : Data Engineer avec IRSTEA (INRAE) et le MNHN sur le projet ANR VGI4BIO, biodiversité et pratiques "
    "agricoles (2018-2019)",
    "Recherche : Data Scientist avec le laboratoire IRISA et le MNHN sur le projet HEADWORK, machine learning pour "
    "la validation des photos d'insectes pollinisateurs du programme SPIPOLL (2020-2021)",
    "PyTorch : mission ML Engineer SIBELIANTHE (2026) et entraînement local des modèles de la plateforme portfolio "
    "(QLoRA, YOLO, CamemBERT, ViT)",
    "Pseudonymisation de formulaires KYC scannés (POC) : OCR local RapidOCR, détection des données personnelles "
    "par NER zero-shot GLiNER et par règles, pseudonymes cohérents dans l'image",
    "Mesure de la fuite de données personnelles après pseudonymisation (POC KYC) : contrôle par re-OCR, fuite relue 3,4 %",
    "Service FastAPI CPU de pseudonymisation déployé sur un serveur OVH, réveillé à la demande",
    "Détection de zones de documents d'assurance par YOLO (mAP50 0,51)",
    "NER CamemBERT sur des documents d'assurance (F1 0,84)",
    "Affinage QLoRA de Qwen2.5-1.5B, évalué par win-rate (29 %)",
    "Graph RAG sur Neo4j pour une veille R&D pharmaceutique",
    "Mistral 7B affiné par QLoRA (win-rate 46,7 %), servi par llama-server sur un serveur dédié",
    "Agent ReAct et RAG juridique sur le Code général des impôts, avec citation obligatoire des sources",
    "Qwen2.5-3B servi en local par llama-server",
    "Classement quotidien d'offres d'emploi par LLM local gemma4 (Ollama, GPU local), rappel 91,4 % au seuil 60",
    "Pipelines de données vers BigQuery et transformations dbt",
    "Plateforme portfolio : FastAPI, Next.js, PostgreSQL pgvector, Docker, CI/CD GitHub Actions",
    "Infrastructure as code Terraform sur GCP et Scaleway",
    "Contrôle d'accès par jeton httpOnly et protection anti brute-force sur la plateforme portfolio",
]