"""
Qwen Finetuned Client — Appel llama-server OVH (remplace Vertex AI Endpoint)
API compatible OpenAI sur port 8005.
llama-server en conteneur llama-sg, wake-on-demand via l'orchestrateur (groupe « llama », 2 actifs au plus) :
réveil si endormi, heartbeat sinon ; refus de l'orchestrateur -> LlamaIndisponible avec le motif.
"""

import logging
import os
import time

import httpx

logger = logging.getLogger(__name__)

LLAMA_SERVER_URL = "http://172.17.0.1:8005/v1/chat/completions"
LLAMA_HEALTH_URL = "http://172.17.0.1:8005/health"
LLAMA_SERVICE_KEY = "llama-sg"                      # clé du registry de l'orchestrateur
ORCHESTRATOR_URL = os.getenv("OVH_ORCHESTRATOR_URL", "http://172.17.0.1:8080")
WAKE_TIMEOUT = 60                                   # secondes max pour attendre le /health du llama
WAKE_POLL_INTERVAL = 2
DEFAULT_MAX_TOKENS = 200
TIMEOUT = 120.0


class LlamaIndisponible(Exception):
    """llama-server non réveillable (groupe plein, RAM insuffisante) ou pas prêt à temps ; message = motif."""


def _llama_en_ligne() -> bool:
    try:
        return httpx.get(LLAMA_HEALTH_URL, timeout=5).status_code == 200
    except httpx.HTTPError:
        return False


def _heartbeat_llama() -> None:
    try:
        httpx.post(f"{ORCHESTRATOR_URL}/heartbeat/{LLAMA_SERVICE_KEY}", timeout=3)
    except httpx.HTTPError as exc:
        logger.debug(f"[qwen-finetuned] Heartbeat {LLAMA_SERVICE_KEY} échoué : {exc}")


def _assurer_llama_reveille() -> None:
    if _llama_en_ligne():
        _heartbeat_llama()
        return

    logger.info(f"[qwen-finetuned] {LLAMA_SERVICE_KEY} non disponible, envoi du signal wake...")
    try:
        resp = httpx.post(f"{ORCHESTRATOR_URL}/wake/{LLAMA_SERVICE_KEY}", timeout=60)
    except httpx.HTTPError as exc:
        raise LlamaIndisponible(f"orchestrateur injoignable ({exc})") from exc

    if resp.status_code >= 400:
        try:
            motif = resp.json().get("detail") or resp.text
        except ValueError:
            motif = resp.text
        logger.warning(f"[qwen-finetuned] Réveil de {LLAMA_SERVICE_KEY} refusé ({resp.status_code}) : {motif}")
        raise LlamaIndisponible(motif)

    deadline = time.time() + WAKE_TIMEOUT
    while time.time() < deadline:
        if _llama_en_ligne():
            logger.info(f"[qwen-finetuned] {LLAMA_SERVICE_KEY} health OK")
            return
        time.sleep(WAKE_POLL_INTERVAL)
    raise LlamaIndisponible(f"{LLAMA_SERVICE_KEY} pas prêt après {WAKE_TIMEOUT}s, réessayez dans quelques instants")


def predict(prompt: str, max_new_tokens: int = DEFAULT_MAX_TOKENS) -> dict:
    _assurer_llama_reveille()

    payload = {
        "model":      "qwen",
        "messages":   [{"role": "user", "content": prompt}],
        "max_tokens": max_new_tokens,
    }

    logger.info("[qwen-finetuned] Appel llama-server OVH:8005...")
    response = httpx.post(LLAMA_SERVER_URL, json=payload, timeout=TIMEOUT)
    response.raise_for_status()

    data    = response.json()
    content = data["choices"][0]["message"]["content"]

    return {
        "generated_text": content,
        "model_type":     "finetuned",
    }
