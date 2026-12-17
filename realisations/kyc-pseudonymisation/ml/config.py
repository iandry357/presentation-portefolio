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
    # K3c [2] : règles tolérantes aux erreurs d'OCR (sous les règles à validateur strict)
    "EMAIL_ESPACE": 0.9,
    "CHIFFRES_ESPACES": 0.75,
    "DATE_OCR": 0.8,
}
REGLES_OCR_ACTIVES = True              # K3c [2] : téléphone collé à un mot, email espacé, chiffres lus un à un,
                                       # date dont un séparateur est lu « 1 »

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

# OCR (K0 : RapidOCR, ONNX Runtime, CPU ; détection PP-OCRv5 mobile + reconnaissance PP-OCRv6 small)
OCR_DET_VERSION = "PP-OCRv5"
OCR_DET_TAILLE = "mobile"
OCR_REC_VERSION = "PP-OCRv6"
OCR_REC_TAILLE = "small"
OCR_LANGUE = "ch"                      # combinaison du catalogue RapidOCR (modèles v6 multilingues), comme en K0
OCR_DET_PARAMS = {"box_thresh": 0.3, "thresh": 0.2}
OCR_COTE_MAX = 2000
OCR_MODELES_DIR = ROOT / "data" / "modeles" / "rapidocr"   # modèles téléchargés une fois et gardés (hors image, hors Git)
OCR_SCORE_MIN = 0.0                    # toutes les lignes gardées, quel que soit leur score (le rappel prime)
# Position horizontale des mots dans une ligne : « rapidocr » (positions issues de la reconnaissance, K3b levier B ;
# repli au prorata si le découpage diffère) ou « prorata » (largeur de caractère uniforme, K3a)
OCR_BOITES_MOTS = "rapidocr"
# Ordre de lecture : une ligne rejoint une rangée si son centre vertical est à moins de
# OCR_TOLERANCE_RANGEE × la plus petite des deux hauteurs du centre de la première ligne de la rangée
OCR_TOLERANCE_RANGEE = 0.5

# Alignement et rendu (K3)
RENDU_MARGE_X = 24                      # px ajoutés de chaque côté d'une zone (balayés sur train en K3b)
RENDU_MARGE_Y = 0
RENDU_COMBLER_ECARTS = True            # K3b levier C : zones voisines d'une même ligne (aucun mot non masqué entre
                                       # elles) réunies, l'écart entre les deux est masqué
RENDU_COULEUR = (0, 0, 0)              # aplat
RENDU_COULEUR_ETIQUETTE = (255, 255, 255)
RENDU_ETIQUETTE = True                 # « [CODE] » écrit dans l'aplat s'il tient ; « [NOM_1] » si le pseudonyme
                                       # est fourni à rendre() (K4a)
RENDU_ETIQUETTE_HAUTEUR = 0.7          # taille de police = part de la hauteur de la zone

# Pseudonymisation (K4a, étape [5]) : même (famille, valeur normalisée) -> même pseudonyme dans le dossier ;
# étiquette = code de la première occurrence + compteur par code, attribué dans l'ordre de lecture
PSEUDO_FORMAT = "{code}_{n}"
PSEUDO_TABLE_VERSION = 1               # version du format de la table exportée (chiffrée en K4b)

# Table de correspondance chiffrée (K4b) : AES-256-GCM, identifiant du dossier en donnée authentifiée ;
# fichier = TABLE_PREFIXE + nonce (12 octets) + chiffré ; un fichier par dossier, à part des documents
TABLE_CLE_ENV = "KYC_CLE_TABLE"        # variable d'environnement : clé de 32 octets en base64 (jamais dans le code)
TABLES_DIR_ENV = "KYC_TABLES_DIR"      # variable d'environnement : dossier des tables (volume séparé en Docker)
TABLES_DIR_DEFAUT = ROOT / "data" / "tables"   # local, hors Git
TABLE_PREFIXE = b"KYC1"                # version du format chiffré
TABLE_EXTENSION = ".table"
DOSSIER_ID_MOTIF = r"[a-z0-9][a-z0-9-]{0,63}"  # identifiant de dossier (UUID compris) : ni « / », ni « .. »

# Règles de mise en page (K3c) : clé reconnue en début de ligne OCR -> valeur voisine
LEXIQUE_CLES_FICHIER = ROOT / "ml" / "detection" / f"lexique_cles_v{TAXONOMIE_VERSION}.yaml"  # scripts/construire_lexique.py
MISE_EN_PAGE_ACTIVE = True             # K3c-1 : valeur d'une clé sensible détectée au code de la clé
MISE_EN_PAGE_SCORE = 0.7               # sous les règles à validateur : à la fusion, une détection typée l'emporte
MISE_EN_PAGE_CLE_CARACTERES_MAX = 80   # une clé commence la ligne et tient dans ses 80 premiers caractères
MISE_EN_PAGE_CONTIENT_MOTS_MAX = 8     # règle générique « contient » : intitulé d'au plus 8 mots
MISE_EN_PAGE_VALEUR_MOTS_MAX = 12      # valeur plus longue ignorée (phrases de consentement, textes d'aide)
MISE_EN_PAGE_SEPARATEURS = " \t:;.,_-–—|…•·*"   # retirés entre la clé et la valeur, et en fin de valeur
MISE_EN_PAGE_RETRAIT_ACTIF = True      # K3c [3] : valeur d'une clé non sensible -> détections GLiNER seules retirées
MISE_EN_PAGE_RETRAIT_SCORE_MAX = 1.0   # seules les détections GLiNER de score <= ce plafond sont retirées (E2)
MISE_EN_PAGE_RETRAIT_RECOUVREMENT = 0.5  # part minimale de la détection comprise dans la valeur non sensible
# K3c E1 (règle [3] seulement) : valeur d'une clé non sensible étendue aux lignes placées dessous (textes d'aide,
# listes d'options), dans la colonne de la clé, jusqu'à une autre clé reconnue, un écart vertical ou le plafond de lignes
MISE_EN_PAGE_EXTENSION_ACTIVE = True
MISE_EN_PAGE_EXTENSION_ECART_MAX = 1.5      # arrêt si écart vertical > 1,5 × la hauteur de la ligne de la clé
MISE_EN_PAGE_EXTENSION_TOLERANCE_X = 1.0    # début de ligne accepté de x0 de la clé − 1 × hauteur jusqu'à la fin de la clé
MISE_EN_PAGE_EXTENSION_LIGNES_MAX = 10      # lignes ajoutées au plus sous une clé
MISE_EN_PAGE_EXTENSION_RANGEES_CONTIGUES = True  # arrêt sur une rangée sans ligne dans la colonne de la clé (formulaires
                                                 # en grille : sinon l'extension atteint la ligne de grille suivante)
# K3c option A (clés touchées)
# C1 : règle [1], clé d'origine « contient » sans « : » avant la valeur -> la valeur ne compte que si l'écart horizontal
# entre le dernier mot de la clé et le premier mot de la valeur atteint ECART_MIN × hauteur du mot (une espace de
# phrase ≈ 0,3) et si elle ne commence pas par « ( » (qualificatif d'intitulé) ; None = C1 désactivée
MISE_EN_PAGE_CONTIENT_ECART_MIN = 0.6
# C2 : détections GLiNER comprises à au moins RECOUVREMENT dans le span d'une clé reconnue (tout statut) retirées
MISE_EN_PAGE_RETRAIT_CLES_ACTIF = False
MISE_EN_PAGE_RETRAIT_CLES_RECOUVREMENT = 0.8     # plus strict que pour les valeurs : « Prénom Marie » détecté d'un bloc reste

# Contrôle (K3d, étape [7]) : re-OCR de l'image rendue ; un mot relu couvert à au moins ce seuil par le masque des
# aplats est écarté (étiquette « [CODE] », reste d'aplat) ; un fragment qui dépasse d'un aplat est gardé
CONTROLE_SEUIL_APLAT = 0.5
CONTROLE_ACTIF = True                  # K4c : contrôle par re-OCR fait par défaut par le service (≈ +2 s par page)

# Seconde passe (K4d) : alertes du contrôle masquées à leur tour (ml/controle/seconde_passe.py) ; mesurée sur train
# seulement (val non remesuré). K4d-1 : ÉCARTÉE, aucune variante ne tient le critère (clés liées touchées > +1 pt
# partout ; toutes les alertes : 25 -> 18 fuites relues pour +4,3 pts de sur-masquage et +6,6 pts de clés liées) ;
# code gardé désactivé pour la mesure, non branché dans le service
SECONDE_PASSE_ACTIVE = False
SECONDE_PASSE_VARIANTE = "adjacentes"  # aucune, toutes, adjacentes, regles, score
SECONDE_PASSE_ECART_MAX = 1.0          # adjacentes : écart horizontal à un aplat de la passe 1, × hauteur de l'alerte
SECONDE_PASSE_RECOUVREMENT_Y = 0.5     # adjacentes : part de la hauteur de l'alerte recouverte par l'aplat (même rangée)
SECONDE_PASSE_SCORE_MIN = 0.5          # score : score minimal d'une alerte retenue

# Service (K4c) : FastAPI, CPU ; images seules (PDF en backlog) ; aucune valeur en clair dans les réponses ni les journaux
SERVICE_PORT = 8010                    # port OVH pressenti (backlog 14)
SERVICE_FORMATS = {"PNG", "JPEG"}
SERVICE_IMAGE_OCTETS_MAX = 10 * 1024 * 1024
SERVICE_IMAGE_PIXELS_MAX = 40_000_000  # refus avant décodage (images piégées) ; XFUND ≈ 2,5 Mpx
# Image renvoyée (K5c) : JPEG réduit pour l'affichage web (PNG pleine résolution ≈ 2,9 Mo par page) ; les boîtes des
# entités restent dans le repère de l'image d'origine (largeur, hauteur de la réponse)
SERVICE_RENDU_LARGEUR_MAX = 1240       # px (A4 à 150 dpi) ; une image plus étroite n'est pas agrandie
SERVICE_RENDU_QUALITE_JPEG = 80

# Exposition OVH (K5a) : Docker publie le port 8010 hors ufw -> jeton partagé backend <-> service, exigé partout
# sauf sur /health ; service arrêté au démarrage si le jeton manque ou est trop court
JETON_ENV = "KYC_JETON_SERVICE"        # variable d'environnement (jamais dans le code)
JETON_ENTETE = "X-Kyc-Jeton"           # en-tête HTTP attendu
JETON_LONGUEUR_MIN = 32                # caractères

# Purge des tables de correspondance au démarrage (K5a) : tables non modifiées depuis plus de N jours supprimées
TABLES_DUREE_VIE_ENV = "KYC_TABLES_DUREE_VIE_JOURS"
TABLES_DUREE_VIE_JOURS_DEFAUT = 183

# Exemples de la démo publique (K5a) : formulaires XFUND val, préparés par scripts/preparer_exemples.py ;
# jamais de table de correspondance écrite pour un exemple
EXEMPLES_DIR = ROOT / "data" / "exemples"
EXEMPLES_MANIFESTE = "manifeste.json"  # [{"id", "fichier", "ecriture"}]
EXEMPLE_ID_MOTIF = r"[a-z0-9_]{1,64}"
# ======================================================