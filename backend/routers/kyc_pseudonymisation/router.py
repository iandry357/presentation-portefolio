"""
Routes /kyc/* (POC KYC pseudonymisation, démo publique).

    GET  /kyc/statut                          état du service (pret / veille), sans réveil ni limite
    POST /kyc/exemples/{ident}/pseudonymiser  traitement en direct d'un exemple XFUND
    POST /kyc/pseudonymiser                   téléversement : fichier (PNG / JPEG) + consentement=true

Les deux POST : contrôles locaux d'abord (identifiant, consentement, taille, type), puis limite par IP,
puis seulement réveil du service via l'orchestrateur (start/stop à la demande comme les autres MVPs) et heartbeat.
Aucun dossier transmis : rien n'est conservé (ni image ni table de correspondance).
Compteurs de débit en mémoire, donc par instance du backend (2 au maximum).
"""
import logging
import re
import time
from collections import deque

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile

from app.services.orchestrator_client import heartbeat, wake
from routers.kyc_pseudonymisation import ml
from routers.kyc_pseudonymisation.schemas import KycResultat, KycStatut

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/kyc", tags=["KYC pseudonymisation"])

# ===================== Paramètres =====================
ML_SERVICE_KEY = "kyc-ml"
FENETRE_SEC = 15 * 60
LIMITE_APPELS = 5                          # appels de traitement par IP et par fenêtre (exemples + téléversements)
IMAGE_OCTETS_MAX = 10 * 1024 * 1024        # = SERVICE_IMAGE_OCTETS_MAX du service
SIGNATURES = {b"\x89PNG\r\n\x1a\n": "image/png", b"\xff\xd8\xff": "image/jpeg"}
EXEMPLE_ID_MOTIF = re.compile(r"[a-z0-9_]{1,64}")   # = EXEMPLE_ID_MOTIF du service
# ======================================================

_appels: dict[str, deque] = {}


def _ip(request: Request) -> str:
    transmis = request.headers.get("x-forwarded-for", "")
    if transmis:
        return transmis.split(",")[0].strip()
    return request.client.host if request.client else "inconnue"


def _verifier_debit(ip: str) -> None:
    maintenant = time.monotonic()
    appels = _appels.setdefault(ip, deque())
    while appels and maintenant - appels[0] > FENETRE_SEC:
        appels.popleft()
    if len(appels) >= LIMITE_APPELS:
        attente = int(FENETRE_SEC - (maintenant - appels[0])) + 1
        minutes = max(1, round(attente / 60))
        raise HTTPException(status_code=429, headers={"Retry-After": str(attente)},
                            detail=f"Limite de {LIMITE_APPELS} traitements par 15 minutes atteinte, "
                                   f"réessayez dans {minutes} min")
    appels.append(maintenant)


async def _reveiller() -> None:
    try:
        await wake(ML_SERVICE_KEY)
    except TimeoutError:
        logger.error("[kyc] réveil du service : délai dépassé")
        raise HTTPException(status_code=503, detail="Service KYC en cours de démarrage, réessayez dans un instant")
    await heartbeat(ML_SERVICE_KEY)


@router.get("/statut", response_model=KycStatut)
async def statut():
    return await ml.statut()


@router.post("/exemples/{ident}/pseudonymiser", response_model=KycResultat)
async def pseudonymiser_exemple(ident: str, request: Request):
    if not EXEMPLE_ID_MOTIF.fullmatch(ident):
        raise HTTPException(status_code=404, detail="exemple inconnu")
    _verifier_debit(_ip(request))
    await _reveiller()
    try:
        return await ml.pseudonymiser_exemple(ident)
    finally:
        await heartbeat(ML_SERVICE_KEY)


@router.post("/pseudonymiser", response_model=KycResultat)
async def pseudonymiser(request: Request, fichier: UploadFile = File(...), consentement: bool = Form(False)):
    if not consentement:
        raise HTTPException(status_code=400, detail="Consentement requis : cochez la case avant d'envoyer le fichier")
    contenu = await fichier.read(IMAGE_OCTETS_MAX + 1)
    if len(contenu) > IMAGE_OCTETS_MAX:
        raise HTTPException(status_code=413, detail=f"Image > {IMAGE_OCTETS_MAX // (1024 * 1024)} Mo")
    type_mime = next((t for sig, t in SIGNATURES.items() if contenu.startswith(sig)), None)
    if type_mime is None:
        raise HTTPException(status_code=415, detail="Formats acceptés : PNG, JPEG")
    _verifier_debit(_ip(request))
    await _reveiller()
    try:
        return await ml.pseudonymiser(contenu, "formulaire", type_mime)
    finally:
        await heartbeat(ML_SERVICE_KEY)
