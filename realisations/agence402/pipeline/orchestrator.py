"""
Orchestrateur du pipeline Agence 402.
Étapes : collecte (site -> data/pages/<jour>/), postes (règles -> data/extraction/<jour>/postes.json),
entreprise (LLM local + ancrage -> data/extraction/<jour>/entreprise.json),
rapprochement (postes × profil, LLM local -> data/extraction/<jour>/rapprochement.json), chargement (BigQuery, 5 tables),
tout (collecte -> postes -> entreprise -> rapprochement -> chargement, sur le jour courant).
Les étapes collecte, postes, entreprise et rapprochement laissent une trace (durée, statut, volumes) dans
data/extraction/<jour>/executions.json, chargée dans la table executions par l'étape chargement.
  python pipeline/orchestrator.py --etape collecte|tout                                                (jour courant, UTC)
  python pipeline/orchestrator.py --etape postes|entreprise|rapprochement|chargement [--jour AAAA-MM-JJ]   (défaut : aujourd'hui)
"""
import argparse
import json
import logging
import sys
from datetime import datetime, timezone
from typing import Dict

from matching import rapprochement
from pipeline import config
from pipeline.collectors import site
from pipeline.loaders import bigquery_loader
from pipeline.transformers import extraction, postes

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger(__name__)

ETAPES = ["collecte", "postes", "entreprise", "rapprochement", "chargement", "tout"]
SEQUENCE_TOUT = ["collecte", "postes", "entreprise", "rapprochement", "chargement"]
ETAPES_TRACEES = ("collecte", "postes", "entreprise", "rapprochement")   # chargement : visible dans les logs seulement


def _aujourdhui() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _trace_llm(doc: Dict, nb_elements: int) -> Dict:
    """Champs de trace d'une étape LLM, tirés du document qu'elle a écrit."""
    durees = doc.get("durees", {})
    return {
        "nb_elements": nb_elements,
        "modele": doc.get("modele"),
        "nb_appels": durees.get("nb_appels"),
        "llm_s": durees.get("llm_s"),
        "chargement_modele_s": durees.get("chargement_modele_s"),
    }


def _executer(etape: str, jour: str) -> Dict:
    """Lance l'étape ; renvoie les champs de trace propres à l'étape."""
    if etape == "collecte":
        return {"nb_elements": len(site.collect())}
    if etape == "postes":
        return {"nb_elements": len(postes.extraire(jour))}
    if etape == "entreprise":
        extraction.extraire(jour)
        fiche = json.loads((config.EXTRACTION_DIR / jour / "entreprise.json").read_text(encoding="utf-8"))
        return _trace_llm(fiche, sum(bloc.get("ancrees", 0) for bloc in fiche.get("controle", {}).values()))
    if etape == "rapprochement":
        doc = rapprochement.rapprocher(jour)
        return _trace_llm(doc, len(doc["postes"]))
    if etape == "chargement":
        bigquery_loader.charger(jour)
        return {}
    raise ValueError(f"étape inconnue : {etape}")


def _tracer(jour: str, trace: Dict) -> None:
    """Ajoute la trace de l'étape à data/extraction/<jour>/executions.json."""
    chemin = config.EXTRACTION_DIR / jour / bigquery_loader.FICHIER_EXECUTIONS
    chemin.parent.mkdir(parents=True, exist_ok=True)
    traces = json.loads(chemin.read_text(encoding="utf-8")) if chemin.exists() else []
    traces.append(trace)
    chemin.write_text(json.dumps(traces, ensure_ascii=False, indent=2), encoding="utf-8")


def run(etape: str, jour: str) -> None:
    debut = datetime.now(timezone.utc)
    logger.info("=" * 60)
    logger.info(f"🚀 Pipeline Agence 402 — étape {etape} ({jour})")
    logger.info("=" * 60)

    trace = {"jour": jour, "etape": etape, "debut": debut.isoformat(timespec="seconds"), "statut": "ok", "erreur": None}
    try:
        trace.update(_executer(etape, jour))
    except Exception as e:
        trace.update(statut="erreur", erreur=str(e)[:500])
        raise
    finally:
        trace["duree_s"] = round((datetime.now(timezone.utc) - debut).total_seconds(), 1)
        if etape in ETAPES_TRACEES:
            _tracer(jour, trace)
        logger.info(f"⏱️  Durée : {trace['duree_s']:.1f} s ({trace['statut']})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Pipeline Agence 402")
    parser.add_argument("--etape", choices=ETAPES, required=True)
    parser.add_argument("--jour", default=_aujourdhui(),
                        help="jour de collecte à traiter (AAAA-MM-JJ) ; ignoré par collecte et tout")
    arguments = parser.parse_args()

    if arguments.etape in ("collecte", "tout"):
        jour = _aujourdhui()
        if arguments.jour != jour:
            logger.warning(f"⚠️  --jour {arguments.jour} ignoré : {arguments.etape} porte sur le jour courant ({jour})")
        for etape in (SEQUENCE_TOUT if arguments.etape == "tout" else ["collecte"]):
            run(etape, jour)
    else:
        run(arguments.etape, arguments.jour)
