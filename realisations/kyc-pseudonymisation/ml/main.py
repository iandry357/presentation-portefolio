"""
Service ML KYC pseudonymisation — FastAPI, port 8010 (CPU).
Formulaire scanné (PNG / JPEG) -> image pseudonymisée (aplats « [NOM_1] »), entités, rapport de contrôle ;
pseudonymes cohérents dans un dossier, table de correspondance chiffrée (AES-256-GCM) stockée à part.
Aucune valeur en clair dans les réponses ni les journaux ; aucun document conservé (seule la table chiffrée est écrite).

Routes :
    GET  /health
    POST /pseudonymiser   multipart : fichier (image), dossier (optionnel, créé sinon), controle (true / false)

Variables d'environnement : KYC_CLE_TABLE (obligatoire), KYC_TABLES_DIR, HF_HOME, HF_HUB_OFFLINE, TRANSFORMERS_OFFLINE.
"""
import base64
import io
import logging
import threading
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from PIL import Image, UnidentifiedImageError

from ml.chaine import Chaine
from ml.config import (CONTROLE_ACTIF, GLINER_MODELE, GLINER_SEUIL, SERVICE_FORMATS, SERVICE_IMAGE_OCTETS_MAX,
                       SERVICE_IMAGE_PIXELS_MAX, SERVICE_PORT, TAXONOMIE_VERSION)
from ml.pseudonymisation import (ErreurTable, charger_registre, cle_depuis_env, nouvel_identifiant, sauver_registre,
                                 verifier_identifiant)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("kyc-ml")

etat: dict = {}
verrou = threading.Lock()       # une page à la fois : CPU partagé, RAM bornée, table d'un dossier jamais écrite en double


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("[kyc-ml] Démarrage")
    etat["cle"] = cle_depuis_env()                       # arrêt immédiat si la clé manque ou est invalide
    t = time.perf_counter()
    etat["chaine"] = Chaine()
    logger.info(f"[kyc-ml] Modèles chargés en {time.perf_counter() - t:.1f} s (GLiNER {GLINER_MODELE}, "
                f"seuil {GLINER_SEUIL}) — prêt, port {SERVICE_PORT}")
    yield
    logger.info("[kyc-ml] Arrêt")


app = FastAPI(title="ML Service KYC pseudonymisation", version="1.0.0", lifespan=lifespan)


@app.get("/health")
def health():
    return {"status": "ok", "service": "kyc-pseudonymisation-ml", "gliner": GLINER_MODELE,
            "taxonomie": TAXONOMIE_VERSION, "pret": "chaine" in etat}


def _lire_image(fichier: UploadFile) -> Image.Image:
    donnees = fichier.file.read(SERVICE_IMAGE_OCTETS_MAX + 1)
    if len(donnees) > SERVICE_IMAGE_OCTETS_MAX:
        raise HTTPException(status_code=413, detail=f"image > {SERVICE_IMAGE_OCTETS_MAX // (1024 * 1024)} Mo")
    try:
        image = Image.open(io.BytesIO(donnees))          # lecture de l'en-tête seulement
    except (UnidentifiedImageError, OSError):
        raise HTTPException(status_code=415, detail="image illisible") from None
    if image.format not in SERVICE_FORMATS:
        raise HTTPException(status_code=415, detail=f"format accepté : {sorted(SERVICE_FORMATS)}")
    if image.width * image.height > SERVICE_IMAGE_PIXELS_MAX:
        raise HTTPException(status_code=413, detail=f"image > {SERVICE_IMAGE_PIXELS_MAX} pixels")
    try:
        image.load()
    except (OSError, Image.DecompressionBombError):
        raise HTTPException(status_code=415, detail="image illisible") from None
    return image


@app.post("/pseudonymiser")
def pseudonymiser(fichier: UploadFile = File(...), dossier: str | None = Form(None),
                  controle: bool = Form(CONTROLE_ACTIF)):
    image = _lire_image(fichier)
    try:
        dossier = verifier_identifiant(dossier) if dossier else nouvel_identifiant()
    except ErreurTable as e:
        raise HTTPException(status_code=400, detail=str(e)) from None

    with verrou:
        try:
            registre = charger_registre(dossier, etat["cle"])
        except (ErreurTable, ValueError) as e:            # table illisible, ou d'une autre version / taxonomie
            raise HTTPException(status_code=409, detail=str(e)) from None
        resultat = etat["chaine"].traiter(image, registre, controle=controle)
        sauver_registre(registre, dossier, etat["cle"])

    sortie = io.BytesIO()
    resultat.image.save(sortie, format="PNG")
    entites, rapport = resultat.entites(), resultat.controle()
    logger.info(f"[kyc-ml] dossier={dossier} {image.width}x{image.height} entites={len(entites)} "
                f"alertes={rapport['alertes'] if rapport else '-'} temps={resultat.temps}")
    return {
        "dossier": dossier,
        "largeur": image.width,
        "hauteur": image.height,
        "image_png_base64": base64.b64encode(sortie.getvalue()).decode("ascii"),
        "entites": entites,
        "controle": rapport,
        "temps": resultat.temps,
        "versions": {"gliner": GLINER_MODELE, "seuil": GLINER_SEUIL, "taxonomie": TAXONOMIE_VERSION},
    }
