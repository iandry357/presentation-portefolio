"""
Client du service ML KYC pseudonymisation (OVH, port 8010).
Toutes les routes du service sauf /health exigent l'en-tête X-Kyc-Jeton (valeur partagée KYC_JETON_SERVICE).
Le backend n'envoie jamais de `dossier` : aucune table de correspondance écrite depuis la démo publique (V1).
"""
import logging
import os

import httpx
from fastapi import HTTPException

from app.services.orchestrator_client import OVH_ML_HOST

logger = logging.getLogger(__name__)

# ===================== Paramètres =====================
OVH_ML_PORT_KYC = os.getenv("OVH_ML_PORT_KYC", "8010")
ML_BASE_URL = f"http://{OVH_ML_HOST}:{OVH_ML_PORT_KYC}"
JETON_ENTETE = "X-Kyc-Jeton"
JETON = os.getenv("KYC_JETON_SERVICE", "")
TIMEOUT_TRAITEMENT = 120.0     # une page ≈ 6 à 10 s avec contrôle ; marge pour la file du verrou du service
TIMEOUT_STATUT = 3.0
CONTROLE = "true"              # contrôle par re-OCR toujours fait côté public (alertes affichées)
# ======================================================


def _motif(resp: httpx.Response) -> str:
    try:
        return resp.json().get("detail") or resp.text
    except ValueError:
        return resp.text


async def _post(path: str, data: dict, files: dict | None = None) -> dict:
    if not JETON:
        logger.error("[kyc] KYC_JETON_SERVICE absent de la configuration du backend")
        raise HTTPException(status_code=503, detail="Service KYC non configuré")
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_TRAITEMENT) as client:
            resp = await client.post(f"{ML_BASE_URL}{path}", data=data, files=files,
                                     headers={JETON_ENTETE: JETON})
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="Service KYC : délai dépassé") from None
    except httpx.RequestError as e:
        logger.error(f"[kyc] service injoignable : {e}")
        raise HTTPException(status_code=503, detail="Service KYC injoignable") from None

    if resp.status_code == 401:                       # jeton refusé : configuration, pas une erreur du visiteur
        logger.error("[kyc] jeton refusé par le service (KYC_JETON_SERVICE différent du .env du MVP ?)")
        raise HTTPException(status_code=502, detail="Service KYC : erreur de configuration")
    if resp.status_code >= 400:                       # 404 exemple, 413 / 415 image, 409… : motif transmis
        motif = _motif(resp)
        logger.warning(f"[kyc] {path} -> {resp.status_code} : {motif}")
        raise HTTPException(status_code=resp.status_code, detail=motif)
    return resp.json()


async def statut() -> dict:
    """/health du service, sans réveil : « pret » si le conteneur répond, « veille » sinon."""
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_STATUT) as client:
            resp = await client.get(f"{ML_BASE_URL}/health")
        if resp.status_code == 200 and resp.json().get("pret"):
            return {"etat": "pret"}
    except (httpx.HTTPError, ValueError):
        pass
    return {"etat": "veille"}


async def pseudonymiser_exemple(ident: str) -> dict:
    return await _post(f"/exemples/{ident}/pseudonymiser", data={"controle": CONTROLE})


async def pseudonymiser(contenu: bytes, nom: str, type_mime: str) -> dict:
    return await _post("/pseudonymiser", data={"controle": CONTROLE},
                       files={"fichier": (nom, contenu, type_mime)})
