"""
Orchestrateur du pipeline Agence 402.
Étapes : collecte (site -> data/pages/<jour>/), postes (règles -> data/extraction/<jour>/postes.json),
entreprise (LLM local + ancrage -> data/extraction/<jour>/entreprise.json) ; chargement BigQuery à venir.
  python pipeline/orchestrator.py --etape collecte
  python pipeline/orchestrator.py --etape postes|entreprise [--jour AAAA-MM-JJ]   (défaut : aujourd'hui, UTC)
"""
import argparse
import logging
import sys
from datetime import datetime, timezone

from pipeline.collectors import site
from pipeline.transformers import extraction, postes

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger(__name__)

ETAPES = ["collecte", "postes", "entreprise"]


def run(etape: str, jour: str) -> None:
    debut = datetime.utcnow()
    logger.info("=" * 60)
    logger.info(f"🚀 Pipeline Agence 402 — étape {etape} ({jour})")
    logger.info("=" * 60)

    if etape == "collecte":
        site.collect()
    elif etape == "postes":
        postes.extraire(jour)
    elif etape == "entreprise":
        extraction.extraire(jour)

    logger.info(f"⏱️  Durée : {(datetime.utcnow() - debut).total_seconds():.1f} s")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Pipeline Agence 402")
    parser.add_argument("--etape", choices=ETAPES, required=True)
    parser.add_argument("--jour", default=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
                        help="jour de collecte à traiter (AAAA-MM-JJ)")
    arguments = parser.parse_args()
    run(arguments.etape, arguments.jour)