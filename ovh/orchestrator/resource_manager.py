import logging
from docker_client import (
    load_registry,
    load_groupes,
    is_running,
    start_service,
    stop_service,
    get_ram_available_mb
)

logger = logging.getLogger(__name__)


def get_running_on_demand_services() -> list[str]:
    """Retourne la liste des services on-demand actuellement en cours d'exécution."""
    registry = load_registry()
    return [
        key for key, svc in registry.items()
        if svc["priority"] == "on-demand" and is_running(key)
    ]


def _membres_actifs(groupe: str, registry: dict, sauf: str) -> list[str]:
    """Services du groupe en cours d'exécution, hors service demandé."""
    return [
        key for key, svc in registry.items()
        if svc.get("groupe") == groupe and key != sauf and is_running(key)
    ]


def _refus(service_key: str, motif: str) -> tuple[bool, str]:
    logger.warning(f"[ALERTE] Réveil de {service_key} refusé : {motif}")
    return False, motif


def ensure_service_running(service_key: str) -> tuple[bool, str | None]:
    """
    Point d'entrée principal.
    S'assure qu'un service est démarré, en libérant de la RAM si nécessaire.
    Retourne (True, None) si le service est opérationnel, (False, motif) sinon.

    Service d'un groupe (ex. llama) : refus si le groupe a déjà max_actifs services actifs,
    ou si la RAM reste insuffisante après libération (jamais de démarrage en saturation).
    Services hors groupe : comportement inchangé (démarrage même si la libération ne suffit pas).
    """
    registry = load_registry()

    if service_key not in registry:
        logger.error(f"Service inconnu : {service_key}")
        return False, f"Service inconnu : {service_key}"

    service = registry[service_key]

    # Déjà en cours — rien à faire
    if is_running(service_key):
        logger.info(f"{service_key} déjà actif")
        return True, None

    # Limite du groupe
    groupe = service.get("groupe")
    if groupe:
        max_actifs = load_groupes().get(groupe, {}).get("max_actifs")
        if max_actifs is not None:
            actifs = _membres_actifs(groupe, registry, service_key)
            if len(actifs) >= max_actifs:
                return _refus(service_key, f"{len(actifs)} services du groupe {groupe} déjà actifs "
                                           f"({', '.join(actifs)}), maximum {max_actifs}")

    # Vérification RAM disponible
    ram_needed = service["ram_mb"]
    ram_available = get_ram_available_mb()

    if ram_available < ram_needed:
        logger.info(f"RAM insuffisante ({ram_available}Mo dispo, {ram_needed}Mo requis) — libération en cours")
        _free_ram(service_key, ram_needed - ram_available, registry)
        if groupe:
            ram_available = get_ram_available_mb()
            if ram_available < ram_needed:
                return _refus(service_key, f"RAM insuffisante : {ram_available} Mo disponibles, "
                                           f"{ram_needed} Mo requis")

    # Démarrage
    logger.info(f"Démarrage de {service_key}")
    success = start_service(service_key)

    if success:
        logger.info(f"{service_key} démarré avec succès")
        return True, None

    logger.error(f"Échec du démarrage de {service_key}")
    return False, f"Impossible de démarrer {service_key}"


def _free_ram(requesting_key: str, ram_to_free: int, registry: dict) -> None:
    """
    Arrête des services on-demand pour libérer suffisamment de RAM.
    Priorité : services d'un MVP différent de celui demandé.
    Jamais arrêtés : les membres d'un groupe (ex. llama).
    Si le demandeur est membre d'un groupe : jamais les services de son propre MVP (ils l'appellent).
    """
    requesting_mvp = registry[requesting_key]["mvp"]
    demandeur_en_groupe = bool(registry[requesting_key].get("groupe"))
    running = [
        k for k in get_running_on_demand_services()
        if not registry[k].get("groupe")
    ]

    # D'abord les services d'un autre MVP
    other_mvp = [
        k for k in running
        if registry[k]["mvp"] != requesting_mvp
    ]
    # Ensuite les services du même MVP si nécessaire (sauf pour un membre de groupe)
    same_mvp = [] if demandeur_en_groupe else [
        k for k in running
        if registry[k]["mvp"] == requesting_mvp and k != requesting_key
    ]

    freed = 0
    for key in other_mvp + same_mvp:
        if freed >= ram_to_free:
            break
        logger.info(f"Arrêt de {key} pour libérer {registry[key]['ram_mb']}Mo")
        stop_service(key)
        freed += registry[key]["ram_mb"]