"""
Configuration du service ml/ (détection en K2 ; OCR, rendu et contrôle aux étapes suivantes).
Chemins relatifs à la racine du MVP (realisations/kyc-pseudonymisation, /app dans le conteneur).
"""
from pathlib import Path

# ===================== Paramètres =====================
ROOT = Path(__file__).resolve().parents[1]

# Taxonomie versionnée (source unique, partagée avec pipeline/)
TAXONOMIE_VERSION = "1"
TAXONOMIE_FICHIER = ROOT / "ml" / "taxonomie" / f"taxonomie_v{TAXONOMIE_VERSION}.yaml"

# Règles : nombre de caractères lus avant une valeur pour y chercher un mot-clé de contexte
CONTEXTE_AVANT = 40

# Mots-clés de contexte (minuscules, sans accents), cherchés dans les CONTEXTE_AVANT caractères avant la valeur
MOTS_CONTEXTE = {
    "NIR": ["securite sociale", "secu", "nir", "insee", "assure social", "ss"],
    "NUM_FISCAL": ["fiscal", "fiscale", "nif", "tin", "spi", "impot", "impots", "contribuable"],
    "NUM_PIECE_ID": ["cni", "identite", "identity", "carte nationale", "passeport", "passport", "piece",
                     "titre de sejour", "permis"],
    "CODE_POSTAL": ["code postal", "postal", "cp", "c.p"],
}

# Scores des règles (départagent les chevauchements à la fusion)
SCORES_REGLES = {
    "EMAIL": 1.0,
    "IBAN": 1.0,
    "NIR": 1.0,
    "NIR_SANS_CLE": 0.85,
    "TELEPHONE": 0.95,
    "DATE_NAISSANCE": 0.9,
    "NUM_FISCAL": 0.9,
    "CODE_POSTAL": 0.85,
    "NUM_PIECE_ID": 0.85,
}

# Validateurs
IBAN_LONGUEURS = {"FR": 27, "MC": 27, "BE": 16, "LU": 20, "CH": 21, "DE": 22, "ES": 24, "IT": 27}
IBAN_LONGUEUR_MIN = 15                 # pays hors liste : bornes ISO 13616 + mod 97
IBAN_LONGUEUR_MAX = 34
ANNEE_NAISSANCE_MIN = 1900
TELEPHONE_CHIFFRES_MIN = 8             # numéros internationaux hors +33 (E.164)
TELEPHONE_CHIFFRES_MAX = 15


# GLiNER (modèle désigné par configuration : identifiant HF ou chemin local, pour un futur modèle fine-tuné)
GLINER_MODELES = {
    "gliner_multi_pii": "urchade/gliner_multi_pii-v1",
    "gliner2_pii": "fastino/gliner2-privacy-filter-PII-multi",
}
GLINER_MODELE = "gliner2_pii"          # modèle de service (confirmé en K2c)
GLINER_SEUIL = 0.05                     # seuil de service (fixé en K2c)
GLINER_FENETRE_MOTS = 256              # fenêtres glissantes (max_len de gliner_multi_pii-v1 : 384)
GLINER_RECOUVREMENT_MOTS = 64
GLINER_DEVICE = "auto"                 # auto (cuda si disponible), cuda, cpu

# Garde-fou de format sur les identifiants proposés par GLiNER (les règles ont leurs propres validateurs)
GLINER_ALNUM_MIN = {"NIR": 8, "IBAN": 8, "NUM_FISCAL": 8, "NUM_PIECE_ID": 6}   # caractères alphanumériques
GLINER_CHIFFRES_MIN = {}               # filtre CODE_POSTAL retiré (K2c : -2,3 pts d'adresse sur ai4privacy)
GLINER_GARDE_FOU = False               # K2c : écarté (−0,6 pt d'adresse pour −0,5 pt de sur-masquage) ; gardé pour mesure
# ======================================================