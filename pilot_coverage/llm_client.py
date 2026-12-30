"""Client LLM du pilote (X4) : Ollama (copie de realisations/top-offres/agents/llm_client.py, generer_json) ou serveur
compatible OpenAI (LM Studio par défaut, llama-server), au choix par agent (common.FOURNISSEUR_*).
Écarts avec l'original de Top Offres : URL de common.OLLAMA_URL (pilote lancé sous Windows, hors Docker) ;
generer_json_stats renvoie en plus les tokens envoyés et générés (Ollama tronque sans le dire un texte qui dépasse
num_ctx) ; fournisseur « openai ». Toute évolution de l'original est à reporter ici à la main.
Fournisseur « openai » : sortie contrainte par response_format json_schema (strict) ; contexte fixé au chargement du
modèle (num_ctx ignoré), lu une fois par modèle après le premier appel (llama-server : /props ; LM Studio :
/api/v1/models) pour contexte_sature ; prompt plus long que le contexte : comportement du serveur non documenté.
  libelle(fournisseur, modele)            libellé enregistré avec les résultats (Ollama : le nom du modèle seul)
  suffixe_fichier(fournisseur, modele)    libellé utilisable dans un nom de fichier
  lister_modeles(fournisseur)             modèles présents sur le serveur
  verifier_modeles(paires)                arrêt (SystemExit) si un fournisseur est inconnu ou un modèle absent
  generer_json(modele, systeme, utilisateur, schema, thinking, num_ctx, fournisseur)        JSON décodé
  generer_json_stats(modele, systeme, utilisateur, schema, thinking, num_ctx, fournisseur)  (JSON décodé, statistiques)
Chargement des modèles (comparer_modeles.py) :
  lmstudio_charger(modele, contexte, options)   décharge toutes les instances LM Studio, charge le modèle
                                                (/api/v1/models/load), renvoie la réponse (load_config compris)
  lmstudio_decharger_tout()                     instances LM Studio déchargées (liste), [] si LM Studio injoignable
  ollama_decharger_tout()                       modèles Ollama déchargés (keep_alive 0), [] si Ollama injoignable
PARAMETRES_REQUETE_OPENAI : paramètres ajoutés tels quels à chaque appel « openai » (ex. reasoning_effort), posés par
comparer_modeles.py pour chaque configuration.
"""
import json
import logging
import re
import time

import requests
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_fixed

import common

logger = logging.getLogger(__name__)

# --- Paramètres configurables ---
TIMEOUT_LLM_SECONDS = 600
TIMEOUT_INFOS_SECONDS = 10  # liste des modèles, contexte chargé
TIMEOUT_CHARGEMENT_SECONDS = 900  # chargement d'un modèle dans LM Studio (MoE de 20 Go et plus)
TEMPERATURE = 0
NB_TENTATIVES = 3
PAUSE_ENTRE_TENTATIVES_SECONDS = 5
SEUIL_CONTEXTE_SATURE = 0.95  # tokens envoyés >= 95 % du contexte : texte probablement tronqué
NOM_SCHEMA_OPENAI = "reponse"
PARAMETRES_REQUETE_OPENAI = {}

_BLOC_THINK = re.compile(r"<think>.*?</think>", re.S)
_contextes = {}  # (OPENAI_URL, modèle) -> contexte chargé, ou None si introuvable (avertissement affiché une fois)


class LLMError(Exception):
    """Erreur d'appel au serveur LLM ou réponse non exploitable."""


class LLMJsonInvalide(LLMError):
    """Réponse reçue mais non décodable en JSON."""


def _racine_openai():
    return re.sub(r"/v1/?$", "", common.OPENAI_URL)


def lmstudio_decharger_tout():
    """Décharge toutes les instances chargées dans LM Studio ; liste des instances déchargées."""
    try:
        r = requests.get(f"{_racine_openai()}/api/v1/models", timeout=TIMEOUT_INFOS_SECONDS)
        r.raise_for_status()
        modeles = _liste(r.json(), "models", "data")
    except (requests.RequestException, ValueError):
        return []
    dechargees = []
    for m in modeles:
        for instance in m.get("loaded_instances") or []:
            reponse = requests.post(f"{_racine_openai()}/api/v1/models/unload",
                                    json={"instance_id": instance["id"]}, timeout=TIMEOUT_CHARGEMENT_SECONDS)
            if not reponse.ok:
                raise LLMError(f"LM Studio : déchargement de {instance['id']} refusé (HTTP {reponse.status_code}) : "
                               f"{reponse.text[:300]}")
            dechargees.append(instance["id"])
    _contextes.clear()
    return dechargees


def lmstudio_charger(modele, contexte=None, options=None):
    """Décharge toutes les instances LM Studio, puis charge le modèle avec le contexte et les options demandés
    (flash_attention, num_experts, offload_kv_cache_to_gpu, eval_batch_size : options de /api/v1/models/load).
    Renvoie la réponse de LM Studio (instance_id, load_time_seconds, load_config)."""
    lmstudio_decharger_tout()
    corps = {"model": modele, "echo_load_config": True, **(options or {})}
    if contexte:
        corps["context_length"] = contexte
    reponse = requests.post(f"{_racine_openai()}/api/v1/models/load", json=corps, timeout=TIMEOUT_CHARGEMENT_SECONDS)
    if not reponse.ok:
        raise LLMError(f"LM Studio : chargement de {modele} refusé (HTTP {reponse.status_code}) : {reponse.text[:300]}")
    _contextes.clear()
    return reponse.json()


def ollama_decharger_tout():
    """Décharge les modèles Ollama en mémoire (GET /api/ps, puis keep_alive 0) : VRAM libérée pour LM Studio."""
    try:
        r = requests.get(f"{common.OLLAMA_URL}/api/ps", timeout=TIMEOUT_INFOS_SECONDS)
        r.raise_for_status()
        noms = [m["name"] for m in r.json().get("models", [])]
    except (requests.RequestException, ValueError):
        return []
    for nom in noms:
        requests.post(f"{common.OLLAMA_URL}/api/generate", json={"model": nom, "keep_alive": 0},
                      timeout=TIMEOUT_INFOS_SECONDS * 6)
    return noms


def libelle(fournisseur, modele):
    return modele if fournisseur == "ollama" else f"{fournisseur}:{modele}"


def suffixe_fichier(fournisseur, modele):
    return re.sub(r"[^A-Za-z0-9.-]+", "-", libelle(fournisseur, modele)).strip("-")


def _url(fournisseur):
    return common.OLLAMA_URL if fournisseur == "ollama" else common.OPENAI_URL


def lister_modeles(fournisseur="ollama") -> list[str]:
    if fournisseur == "ollama":
        resp = requests.get(f"{common.OLLAMA_URL}/api/tags", timeout=TIMEOUT_INFOS_SECONDS)
        resp.raise_for_status()
        return [m["name"] for m in resp.json().get("models", [])]
    resp = requests.get(f"{common.OPENAI_URL}/models", timeout=TIMEOUT_INFOS_SECONDS)
    resp.raise_for_status()
    return [m["id"] for m in resp.json().get("data", [])]


def verifier_modeles(paires):
    """paires : [(fournisseur, modèle), ...]. Arrêt si un fournisseur est inconnu, un serveur injoignable ou un modèle
    absent (modèles présents affichés)."""
    inconnus = sorted({f for f, _ in paires if f not in common.FOURNISSEURS})
    if inconnus:
        raise SystemExit(f"Fournisseur(s) inconnu(s) : {', '.join(inconnus)} (attendu : {', '.join(common.FOURNISSEURS)})")
    for fournisseur in sorted({f for f, _ in paires}):
        try:
            presents = lister_modeles(fournisseur)
        except requests.RequestException as e:
            raise SystemExit(f"Serveur {fournisseur} injoignable ({_url(fournisseur)}) : {e}") from None
        manquants = sorted({m for f, m in paires if f == fournisseur and m not in presents})
        if manquants:
            raise SystemExit(f"Modèle(s) absent(s) de {fournisseur} ({_url(fournisseur)}) : {', '.join(manquants)}\n"
                             f"Présents : {', '.join(presents) or 'aucun'}")


@retry(
    retry=retry_if_exception_type(requests.ConnectionError),
    stop=stop_after_attempt(NB_TENTATIVES),
    wait=wait_fixed(PAUSE_ENTRE_TENTATIVES_SECONDS),
    reraise=True,
)
def _poster(url: str, payload: dict) -> requests.Response:
    return requests.post(url, json=payload, timeout=TIMEOUT_LLM_SECONDS)


def _ollama(modele, systeme, utilisateur, schema, thinking, num_ctx):
    """(contenu texte, statistiques) d'un appel Ollama /api/chat."""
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
    url = f"{common.OLLAMA_URL}/api/chat"
    debut = time.perf_counter()
    resp = _poster(url, payload)
    if resp.status_code == 400 and "thinking" in resp.text:
        # Modèle sans mode raisonnement : on retire le paramètre
        payload.pop("think")
        resp = _poster(url, payload)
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
    return corps.get("message", {}).get("content", ""), stats


def _liste(corps, *cles):
    if isinstance(corps, list):
        return corps
    for cle in cles:
        if isinstance(corps.get(cle), list):
            return corps[cle]
    return []


def _contexte_charge(modele):
    """Contexte chargé sur le serveur compatible OpenAI, lu une fois par modèle : llama-server (/props), sinon
    LM Studio (/api/v1/models, instance chargée du modèle). None si introuvable."""
    cle = (common.OPENAI_URL, modele)
    if cle in _contextes:
        return _contextes[cle]
    racine = re.sub(r"/v1/?$", "", common.OPENAI_URL)
    contexte = None
    try:
        r = requests.get(f"{racine}/props", timeout=TIMEOUT_INFOS_SECONDS)
        if r.ok:
            contexte = (r.json().get("default_generation_settings") or {}).get("n_ctx")
    except (requests.RequestException, ValueError, AttributeError):
        pass
    if not contexte:
        try:
            r = requests.get(f"{racine}/api/v1/models", timeout=TIMEOUT_INFOS_SECONDS)
            if r.ok:
                for m in _liste(r.json(), "models", "data"):
                    instances = m.get("loaded_instances") or []
                    noms = {m.get("key"), m.get("id"), m.get("model_key")} | {i.get("id") for i in instances}
                    if modele in noms and instances:
                        contexte = (instances[0].get("config") or {}).get("context_length")
                        break
        except (requests.RequestException, ValueError, AttributeError):
            pass
    if not contexte:
        print(f"[llm] contexte chargé introuvable pour {modele} ({racine}) : contexte_sature non calculé")
    _contextes[cle] = contexte or None
    return _contextes[cle]


def _openai(modele, systeme, utilisateur, schema, thinking):
    """(contenu texte, statistiques) d'un appel /chat/completions compatible OpenAI (LM Studio, llama-server)."""
    payload = {
        "model": modele,
        "messages": [
            {"role": "system", "content": systeme},
            {"role": "user", "content": utilisateur},
        ],
        "stream": False,
        "temperature": TEMPERATURE,
        "response_format": {"type": "json_schema",
                            "json_schema": {"name": NOM_SCHEMA_OPENAI, "strict": True, "schema": schema}},
        "chat_template_kwargs": {"enable_thinking": thinking},  # llama-server ; sans effet attendu sur LM Studio
        **PARAMETRES_REQUETE_OPENAI,
    }
    url = f"{common.OPENAI_URL}/chat/completions"
    debut = time.perf_counter()
    resp = _poster(url, payload)
    if resp.status_code == 400 and "chat_template_kwargs" in resp.text:
        payload.pop("chat_template_kwargs")
        resp = _poster(url, payload)
    if resp.status_code != 200:
        raise LLMError(f"Serveur OpenAI ({common.OPENAI_URL}) HTTP {resp.status_code} : {resp.text[:300]}")
    duree = time.perf_counter() - debut
    logger.info("OpenAI %s : %.1f s", modele, duree)

    corps = resp.json()
    usage = corps.get("usage") or {}
    tokens_entree = usage.get("prompt_tokens")
    contexte = _contexte_charge(modele)
    choix = (corps.get("choices") or [{}])[0]
    stats = {
        "tokens_entree": tokens_entree,
        "tokens_sortie": usage.get("completion_tokens"),
        "contexte_sature": bool(contexte and tokens_entree and tokens_entree >= SEUIL_CONTEXTE_SATURE * contexte),
        "duree_s": round(duree, 1),
        "modele_servi": corps.get("model"),  # llama-server sert son seul modèle, quel que soit le nom demandé
        "contexte": contexte,
        "fin": choix.get("finish_reason"),  # "length" : réponse coupée par la limite de tokens
    }
    contenu = (choix.get("message") or {}).get("content") or ""
    return _BLOC_THINK.sub("", contenu).strip(), stats


def generer_json_stats(
    modele: str, systeme: str, utilisateur: str, schema: dict, thinking: bool = False, num_ctx: int | None = None,
    fournisseur: str = "ollama",
) -> tuple[dict, dict]:
    """Appel avec sortie contrainte par un schéma JSON ; retourne (JSON décodé, statistiques) :
    tokens_entree, tokens_sortie, contexte_sature, duree_s (+ modele_servi, contexte, fin pour « openai »).
    num_ctx : Ollama seulement (« openai » : contexte fixé au chargement du modèle)."""
    if fournisseur == "ollama":
        contenu, stats = _ollama(modele, systeme, utilisateur, schema, thinking, num_ctx)
    elif fournisseur == "openai":
        contenu, stats = _openai(modele, systeme, utilisateur, schema, thinking)
    else:
        raise LLMError(f"Fournisseur inconnu : {fournisseur}")
    try:
        return json.loads(contenu), stats
    except json.JSONDecodeError as e:
        raise LLMJsonInvalide(f"Réponse non JSON : {contenu[:200]}") from e


def generer_json(
    modele: str, systeme: str, utilisateur: str, schema: dict, thinking: bool = False, num_ctx: int | None = None,
    fournisseur: str = "ollama",
) -> dict:
    """Appel avec sortie contrainte par un schéma JSON ; retourne le JSON décodé."""
    return generer_json_stats(modele, systeme, utilisateur, schema, thinking, num_ctx, fournisseur)[0]
