"""
Configuration du pipeline de préparation des jeux d'évaluation (K1).
Chemins relatifs à la racine du MVP (realisations/kyc-pseudonymisation, /app dans le conteneur).
"""
from pathlib import Path

# ===================== Paramètres =====================
ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
SORTIES_DIR = DATA_DIR / "annotations"          # JSONL au format unique (non versionnés)
REPORTS_DIR = DATA_DIR / "reports"
RAPPORT_JSON = REPORTS_DIR / "k1_preparation.json"
RAPPORT_MD = REPORTS_DIR / "k1_preparation.md"
AIDE_DIR = DATA_DIR / "annotation_aide"         # planches de contrôle visuel (non versionnées)

SEED = 42

# Taxonomie versionnée (source unique, partagée avec ml/)
TAXONOMIE_VERSION = "1"
TAXONOMIE_FICHIER = ROOT / "ml" / "taxonomie" / f"taxonomie_v{TAXONOMIE_VERSION}.yaml"

# XFUND-fr (JSON sur Hugging Face, images sur la release GitHub)
XFUND_REPO = "FrancophonIA/XFUND"
XFUND_LANGUE = "fr"
XFUND_SPLITS = ["train", "val"]
XFUND_IMAGES_URL = "https://github.com/doc-analysis/XFUND/releases/download/v1.0/{langue}.{split}.zip"
XFUND_LICENCE = "CC BY-NC-SA 4.0"
XFUND_DIR = RAW_DIR / "xfund"
XFUND_SPLIT_CONTROLE = "val"                    # split annoté finement (écriture, valeurs isolées, contrôle visuel)

# ai4privacy, partie française (échantillon fixe, identique à K0)
AI4P_REPO = "ai4privacy/open-pii-masking-500k-ai4privacy"
AI4P_LANGUE = "fr"
AI4P_N = 1500
AI4P_BUFFER = 10_000
AI4P_FICHIER = RAW_DIR / "ai4privacy" / "ai4privacy_fr_echantillon.jsonl"
AI4P_LICENCE = "CC BY 4.0 selon les métadonnées Hugging Face (« other » via l'API) ; usage : évaluation interne, sans redistribution"
AI4P_SEPARATEUR_FUSION = r"^[\s,]*$"            # texte toléré entre deux spans ADRESSE contigus (STREET + BUILDINGNUM)

# Annotations manuelles versionnées (identifiants et statuts seulement, jamais le texte des valeurs)
ANNOTATIONS_DIR = ROOT / "pipeline" / "annotations"
CLES_CSV = ANNOTATIONS_DIR / f"cles_xfund_v{TAXONOMIE_VERSION}.csv"
ECRITURE_FORMULAIRES_CSV = ANNOTATIONS_DIR / f"ecriture_formulaires_v{TAXONOMIE_VERSION}.csv"
ECRITURE_CHAMPS_CSV = ANNOTATIONS_DIR / f"ecriture_champs_v{TAXONOMIE_VERSION}.csv"
VALEURS_ISOLEES_CSV = ANNOTATIONS_DIR / f"valeurs_isolees_v{TAXONOMIE_VERSION}.csv"
REVUE_CLES_CSV = ANNOTATIONS_DIR / f"revue_cles_v{TAXONOMIE_VERSION}.csv"  # décisions manuelles, prioritaires sur règle et LLM
CSV_SEPARATEUR = ";"                            # Excel FR
CSV_ENCODAGE = "utf-8-sig"

ECRITURES = ["manuscrit", "imprime", "mixte"]

# Valeurs exclues de l'annotation sensible : cases à cocher et ponctuation seules (aucun caractère de mot)
MOTIF_NON_TEXTE = r"^[\W_]*$"

# Convention F1 (K3c, 2026-12-03, décidée avant toute mesure sur val) : une valeur sans donnée personnelle passe en
# « neutre » (ni fuite ni sur-masquage), quel que soit le statut hérité de sa clé. Liste fermée, écrite à l'avance,
# appliquée à tous les splits ; motifs testés dans l'ordre (voir pipeline/transformation/xfund.py, vide_de_sens) :
VIDES_CASES = "□☐☑☒■▢"                         # libellé d'option pré-imprimé (case à cocher dans la valeur)
VIDES_ALNUM_MIN = 2                             # moins de 2 caractères alphanumériques (« e », « 1. », « N° »)
VIDES_ENUMERATION = r"^\s*\d{1,2}\s*[.)]\s*$"   # numéro d'énumération seul (« 12. », « 3) »)
VIDES_MOTS = {"rien", "neant", "non", "oui", "aucun", "aucune", "sans", "sans objet", "n a", "na", "nc", "idem"}
# + gabarit de date : lettres j, m, a seules, sans chiffre (« jj/mm/aaaa », « j j m m a a a a »)

# Aide à l'annotation
AIDE_LARGEUR_PLANCHE = 1400                     # px, planches des formulaires de contrôle
AIDE_MARGE_DECOUPE = 40                         # px autour d'une valeur isolée
ERREURS_MAX_RAPPORT = 50
# ======================================================
