"""Client Ollama du pilote (X4) : copie de realisations/top-offres/agents/llm_client.py (generer_json), gardée isolée.
Écarts : l'URL vient de common.OLLAMA_URL (pilote lancé sous Windows, hors Docker) ; generer_json_stats renvoie en
plus les tokens envoyés et générés (Ollama tronque sans le dire un texte qui dépasse num_ctx). Toute évolution de
l'original est à reporter ici à la main.
  lister_modeles()                                                        modèles présents dans Ollama
  generer_json(modele, systeme, utilisateur, schema, thinking, num_ctx)        JSON décodé (comme Top Offres)
  generer_json_stats(modele, systeme, utilisateur, schema, thinking, num_ctx)  (JSON décodé, statistiques)
"""
import json
import logging
import time

import requests
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_fixed

import common

logger = logging.getLogger(__name__)

# --- Paramètres configurables ---
TIMEOUT_LLM_SECONDS = 600
TEMPERATURE = 0
NB_TENTATIVES = 3
PAUSE_ENTRE_TENTATIVES_SECONDS = 5
SEUIL_CONTEXTE_SATURE = 0.95  # tokens envoyés >= 95 % de num_ctx : texte probablement tronqué par Ollama


class LLMError(Exception):
    """Erreur d'appel à Ollama ou réponse non exploitable."""


class LLMJsonInvalide(LLMError):
    """Réponse reçue mais non décodable en JSON."""


def lister_modeles() -> list[str]:
    resp = requests.get(f"{common.OLLAMA_URL}/api/tags", timeout=10)
    resp.raise_for_status()
    return [m["name"] for m in resp.json().get("models", [])]


@retry(
    retry=retry_if_exception_type(requests.ConnectionError),
    stop=stop_after_attempt(NB_TENTATIVES),
    wait=wait_fixed(PAUSE_ENTRE_TENTATIVES_SECONDS),
    reraise=True,
)
def _appeler_chat(payload: dict) -> requests.Response:
    return requests.post(f"{common.OLLAMA_URL}/api/chat", json=payload, timeout=TIMEOUT_LLM_SECONDS)


def generer_json_stats(
    modele: str, systeme: str, utilisateur: str, schema: dict, thinking: bool = False, num_ctx: int | None = None
) -> tuple[dict, dict]:
    """Appel Ollama avec sortie contrainte par un schéma JSON ; retourne (JSON décodé, statistiques) :
    tokens_entree (prompt_eval_count), tokens_sortie (eval_count), contexte_sature, duree_s."""
    payload = {
        "model": modele,
        "messages": [
            {"role": "system", "content": systeme},
            {"role": "user", "content": utilisateur},
        ],
        "stream": False,
        "format": schema,
        "think": thinking,
        "options": {"temperature": TEMPERATURE},
    }
    if num_ctx:
        payload["options"]["num_ctx"] = num_ctx
    debut = time.perf_counter()
    resp = _appeler_chat(payload)
    if resp.status_code == 400 and "thinking" in resp.text:
        # Modèle sans mode raisonnement : on retire le paramètre
        payload.pop("think")
        resp = _appeler_chat(payload)
    if resp.status_code != 200:
        raise LLMError(f"Ollama HTTP {resp.status_code} : {resp.text[:300]}")
    duree = time.perf_counter() - debut
    logger.info("Ollama %s : %.1f s", modele, duree)

    corps = resp.json()
    tokens_entree = corps.get("prompt_eval_count")
    stats = {
        "tokens_entree": tokens_entree,
        "tokens_sortie": corps.get("eval_count"),
        "contexte_sature": bool(num_ctx and tokens_entree and tokens_entree >= SEUIL_CONTEXTE_SATURE * num_ctx),
        "duree_s": round(duree, 1),
    }
    contenu = corps.get("message", {}).get("content", "")
    try:
        return json.loads(contenu), stats
    except json.JSONDecodeError as e:
        raise LLMJsonInvalide(f"Réponse non JSON : {contenu[:200]}") from e


def generer_json(
    modele: str, systeme: str, utilisateur: str, schema: dict, thinking: bool = False, num_ctx: int | None = None
) -> dict:
    """Appel Ollama avec sortie contrainte par un schéma JSON ; retourne le JSON décodé."""
    return generer_json_stats(modele, systeme, utilisateur, schema, thinking, num_ctx)[0]
