"""
Service ML KYC pseudonymisation — FastAPI, port 8010 (CPU).
Formulaire scanné (PNG / JPEG) -> image pseudonymisée (aplats « [NOM_1] »), entités, rapport de contrôle ;
pseudonymes cohérents dans un dossier, table de correspondance chiffrée (AES-256-GCM) stockée à part.
Aucune valeur en clair dans les réponses ni les journaux ; aucun document conservé (seule la table chiffrée est écrite).
Image renvoyée en JPEG réduit (image_jpeg_base64, K5c) ; largeur et hauteur = image d'origine, repère des boîtes.

Routes (toutes sauf /health exigent l'en-tête X-Kyc-Jeton, K5a) :
    GET  /health
    POST /pseudonymiser                 multipart : fichier (image), dossier (optionnel), controle (true / false) ;
                                        table de correspondance écrite seulement si un dossier est fourni
    GET  /exemples                      exemples de la démo publique (identifiant, écriture)
    POST /exemples/{id}/pseudonymiser   formulaire : controle ; jamais de table

Variables d'environnement : KYC_CLE_TABLE et KYC_JETON_SERVICE (obligatoires), KYC_TABLES_DIR,
KYC_TABLES_DUREE_VIE_JOURS (purge au démarrage), HF_HOME, HF_HUB_OFFLINE, TRANSFORMERS_OFFLINE.
"""
import base64
import io
import logging
import threading
import time
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from PIL import Image, UnidentifiedImageError

from ml.acces import jeton_depuis_env, jeton_valide
from ml.chaine import Chaine
from ml.config import (CONTROLE_ACTIF, GLINER_MODELE, GLINER_SEUIL, JETON_ENTETE, SERVICE_FORMATS,
                       SERVICE_IMAGE_OCTETS_MAX, SERVICE_IMAGE_PIXELS_MAX, SERVICE_PORT, TAXONOMIE_VERSION)
from ml.exemples import charger_exemples
from ml.pseudonymisation import (ErreurTable, Registre, charger_registre, cle_depuis_env, duree_vie_depuis_env,
                                 purger_tables, sauver_registre, verifier_identifiant)
from ml.rendu import encoder_jpeg

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("kyc-ml")

etat: dict = {}
verrou = threading.Lock()       # une page à la fois : CPU partagé, RAM bornée, table d'un dossier jamais écrite en double


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("[kyc-ml] Démarrage")
    etat["cle"] = cle_depuis_env()                       # arrêt immédiat si la clé manque ou est invalide
    etat["jeton"] = jeton_depuis_env()                   # idem pour le jeton partagé (port public, K5a)
    duree = duree_vie_depuis_env()
    logger.info(f"[kyc-ml] Purge : {purger_tables(duree)} table(s) de plus de {duree} jours supprimée(s)")
    etat["exemples"] = charger_exemples()                # arrêt si le manifeste est incohérent
    logger.info(f"[kyc-ml] Exemples : {len(etat['exemples'])}")
    t = time.perf_counter()
    etat["chaine"] = Chaine()
    logger.info(f"[kyc-ml] Modèles chargés en {time.perf_counter() - t:.1f} s (GLiNER {GLINER_MODELE}, "
                f"seuil {GLINER_SEUIL}) — prêt, port {SERVICE_PORT}")
    yield
    logger.info("[kyc-ml] Arrêt")


app = FastAPI(title="ML Service KYC pseudonymisation", version="1.0.0", lifespan=lifespan)


def verifier_jeton(jeton: str | None = Header(None, alias=JETON_ENTETE)):
    if not jeton_valide(jeton, etat["jeton"]):
        raise HTTPException(status_code=401, detail="jeton absent ou invalide")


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


def _traiter(image: Image.Image, dossier: str | None, controle: bool) -> dict:
    """Chaîne complète ; sans dossier, registre neuf et aucune table écrite (démo publique : rien n'est conservé)."""
    with verrou:
        if dossier:
            try:
                registre = charger_registre(dossier, etat["cle"])
            except (ErreurTable, ValueError) as e:        # table illisible, ou d'une autre version / taxonomie
                raise HTTPException(status_code=409, detail=str(e)) from None
        else:
            registre = Registre()
        resultat = etat["chaine"].traiter(image, registre, controle=controle)
        if dossier:
            sauver_registre(registre, dossier, etat["cle"])

    jpeg = encoder_jpeg(resultat.image)
    entites, rapport = resultat.entites(), resultat.controle()
    logger.info(f"[kyc-ml] dossier={dossier or '-'} {image.width}x{image.height} entites={len(entites)} "
                f"alertes={rapport['alertes'] if rapport else '-'} jpeg={len(jpeg) // 1024} Ko temps={resultat.temps}")
    return {
        "dossier": dossier,
        "largeur": image.width,
        "hauteur": image.height,
        "image_jpeg_base64": base64.b64encode(jpeg).decode("ascii"),
        "entites": entites,
        "controle": rapport,
        "temps": resultat.temps,
        "versions": {"gliner": GLINER_MODELE, "seuil": GLINER_SEUIL, "taxonomie": TAXONOMIE_VERSION},
    }


@app.post("/pseudonymiser", dependencies=[Depends(verifier_jeton)])
def pseudonymiser(fichier: UploadFile = File(...), dossier: str | None = Form(None),
                  controle: bool = Form(CONTROLE_ACTIF)):
    image = _lire_image(fichier)
    try:
        dossier = verifier_identifiant(dossier) if dossier else None
    except ErreurTable as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
    return _traiter(image, dossier, controle)


@app.get("/exemples", dependencies=[Depends(verifier_jeton)])
def exemples():
    return {"exemples": [e.publique() for e in etat["exemples"].values()]}


@app.post("/exemples/{ident}/pseudonymiser", dependencies=[Depends(verifier_jeton)])
def pseudonymiser_exemple(ident: str, controle: bool = Form(CONTROLE_ACTIF)):
    exemple = etat["exemples"].get(ident)
    if exemple is None:
        raise HTTPException(status_code=404, detail="exemple inconnu")
    with Image.open(exemple.fichier) as source:
        image = source.convert("RGB")
    return {"exemple": ident, **_traiter(image, None, controle)}
