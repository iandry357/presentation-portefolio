"""
Routes FastAPI /agence402/* — POC Agence 402 : fiche entreprise, postes ouverts, sources (publics)
et rapprochement postes × profil (privé). Lecture BigQuery agence402, chargé par le pipeline local
realisations/agence402.
Les fondateurs n'apparaissent jamais dans les réponses : leur bloc est retiré de la fiche et toute
mention nominative (nom complet ou nom de famille, lus dans la fiche) est retirée de toutes les routes.
"""
import json
import logging
import re
import unicodedata
from datetime import date, datetime
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from google.cloud import bigquery
from google.oauth2 import service_account

from app.core.access_control import require_access
from app.core.config import settings
from routers.agence402.schemas import (
    EntrepriseResponse,
    PosteItem, PostesResponse,
    PageSource, ExecutionItem, SourcesResponse,
    RapprochementItem, RapprochementResponse,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/agence402", tags=["Agence 402"])

# ─── Paramètres configurables ────────────────────────────────────────────────
BQ_PROJECT_ID = "gen-lang-client-0989575872"
BQ_DATASET = "agence402"
T_ENTREPRISE = f"`{BQ_PROJECT_ID}.{BQ_DATASET}.entreprise`"
T_POSTES = f"`{BQ_PROJECT_ID}.{BQ_DATASET}.postes`"
T_PAGES = f"`{BQ_PROJECT_ID}.{BQ_DATASET}.pages_brutes`"
T_EXECUTIONS = f"`{BQ_PROJECT_ID}.{BQ_DATASET}.executions`"
T_RAPPROCHEMENT = f"`{BQ_PROJECT_ID}.{BQ_DATASET}.rapprochement`"

STATUTS_POSTE = ["ouvert", "retiré", "tous"]
CLE_FONDATEURS = "fondateurs"                              # identite.fondateurs : retiré de la fiche
ARGUMENTS_RETIRES = {"Au contact des fondateurs"}          # recrutement.arguments[].titre : parcours des fondateurs
LONGUEUR_MIN_NOM_FAMILLE = 4                               # nom de famille seul masqué s'il est assez long


# ─────────────────────────────────────────
# BigQuery client (compte de service SG)
# ─────────────────────────────────────────
def _get_bq_client() -> bigquery.Client:
    if not settings.GCP_SERVICE_ACCOUNT_JSON_SG:
        raise RuntimeError("GCP_SERVICE_ACCOUNT_JSON_SG non configuré")
    sa_info = json.loads(settings.GCP_SERVICE_ACCOUNT_JSON_SG)
    credentials = service_account.Credentials.from_service_account_info(
        sa_info,
        scopes=["https://www.googleapis.com/auth/cloud-platform"],
    )
    return bigquery.Client(project=BQ_PROJECT_ID, credentials=credentials)


def _query(sql: str, params: Optional[list] = None) -> list:
    """Exécute une requête paramétrée et renvoie les lignes."""
    client = _get_bq_client()
    job_config = bigquery.QueryJobConfig(query_parameters=params or [])
    return list(client.query(sql, job_config=job_config).result())


def _ligne(row) -> dict:
    """Ligne BigQuery en dictionnaire, dates et horodatages en ISO 8601."""
    return {k: (v.isoformat() if isinstance(v, (datetime, date)) else v) for k, v in row.items()}


# ─────────────────────────────────────────
# Masquage des fondateurs
# ─────────────────────────────────────────
def _normaliser(texte: str) -> str:
    """Minuscules sans accents, pour comparer les noms."""
    decompose = unicodedata.normalize("NFKD", texte)
    return "".join(c for c in decompose if not unicodedata.combining(c)).casefold()


def _motif_noms(fiche: dict) -> Optional[re.Pattern]:
    """Motif des noms des fondateurs (nom complet et nom de famille), lu dans la fiche ; None si aucun."""
    fondateurs = (fiche.get("identite") or {}).get(CLE_FONDATEURS) or []
    motifs = set()
    for fondateur in fondateurs:
        nom = _normaliser((fondateur or {}).get("nom") or "").strip()
        if not nom:
            continue
        motifs.add(nom)
        nom_famille = nom.split()[-1]
        if len(nom_famille) >= LONGUEUR_MIN_NOM_FAMILLE:
            motifs.add(nom_famille)
    if not motifs:
        return None
    return re.compile(r"\b(" + "|".join(re.escape(m) for m in sorted(motifs, key=len, reverse=True)) + r")\b")


def _contient_nom(valeur: Any, motif: re.Pattern) -> bool:
    if isinstance(valeur, str):
        return bool(motif.search(_normaliser(valeur)))
    if isinstance(valeur, dict):
        return any(_contient_nom(v, motif) for v in valeur.values())
    if isinstance(valeur, list):
        return any(_contient_nom(v, motif) for v in valeur)
    return False


def _masquer(valeur: Any, motif: Optional[re.Pattern]) -> Any:
    """Retire toute mention nominative : élément de liste supprimé, valeur texte mise à None."""
    if motif is None:
        return valeur
    if isinstance(valeur, dict):
        return {
            k: (None if isinstance(v, str) and _contient_nom(v, motif) else _masquer(v, motif))
            for k, v in valeur.items()
        }
    if isinstance(valeur, list):
        return [_masquer(v, motif) for v in valeur if not _contient_nom(v, motif)]
    return valeur


def _retirer_personnes(fiche: dict) -> dict:
    """Retire le bloc des fondateurs et l'argument de recrutement qui décrit leur parcours."""
    (fiche.get("identite") or {}).pop(CLE_FONDATEURS, None)
    recrutement = fiche.get("recrutement") or {}
    if isinstance(recrutement.get("arguments"), list):
        recrutement["arguments"] = [
            a for a in recrutement["arguments"] if (a or {}).get("titre") not in ARGUMENTS_RETIRES
        ]
    return fiche


def _motif_depuis_base() -> Optional[re.Pattern]:
    """Motif des noms tiré de la dernière fiche en base ; None si aucune fiche."""
    rows = _query(f"SELECT fiche_json FROM {T_ENTREPRISE} ORDER BY charge_le DESC LIMIT 1")
    if not rows or not rows[0].fiche_json:
        return None
    return _motif_noms(json.loads(rows[0].fiche_json))


# ─────────────────────────────────────────
# Entreprise
# ─────────────────────────────────────────
@router.get("/entreprise", response_model=EntrepriseResponse)
def get_entreprise():
    """Fiche entreprise (identité, offres, secteurs, cas clients, outils, produits, recrutement), sans les fondateurs."""
    try:
        rows = _query(
            f"""
            SELECT jour, modele, genere_le, charge_le, sources, resume_activite,
                   valeurs_controlees, valeurs_ancrees, fiche_json
            FROM {T_ENTREPRISE}
            ORDER BY charge_le DESC
            LIMIT 1
            """
        )
        if not rows:
            raise HTTPException(status_code=404, detail="Fiche entreprise non encore chargée")
        ligne = _ligne(rows[0])
        fiche = json.loads(ligne.pop("fiche_json") or "{}")
        motif = _motif_noms(fiche)
        reponse = _masquer({**ligne, "fiche": _retirer_personnes(fiche)}, motif)
        return EntrepriseResponse(**reponse)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ /agence402/entreprise error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ─────────────────────────────────────────
# Postes
# ─────────────────────────────────────────
@router.get("/postes", response_model=PostesResponse)
def get_postes(statut: str = Query("ouvert", description="ouvert, retiré ou tous")):
    """Postes publiés sur agence402.com (ouverts par défaut), du plus récent au plus ancien."""
    if statut not in STATUTS_POSTE:
        raise HTTPException(status_code=400, detail=f"Statut inconnu : {statut}")
    try:
        rows = _query(
            f"""
            SELECT id_poste, titre, url, contrat, lieu, experience, demarrage, introduction,
                   missions, profil, atouts, pourquoi, processus,
                   statut, premiere_vue, derniere_vue
            FROM {T_POSTES}
            WHERE @statut = 'tous' OR statut = @statut
            ORDER BY derniere_vue DESC, titre
            """,
            [bigquery.ScalarQueryParameter("statut", "STRING", statut)],
        )
        motif = _motif_depuis_base()
        postes = [PosteItem(**_masquer(_ligne(r), motif)) for r in rows]
        return PostesResponse(total=len(postes), postes=postes)
    except Exception as e:
        logger.error(f"❌ /agence402/postes error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ─────────────────────────────────────────
# Sources
# ─────────────────────────────────────────
@router.get("/sources", response_model=SourcesResponse)
def get_sources(limit_executions: int = Query(30, ge=1, le=200)):
    """Pages collectées (sans leur texte) et dernières exécutions du pipeline."""
    try:
        pages = _query(
            f"""
            SELECT url, type_page, titre, longueur, collecte_le
            FROM {T_PAGES}
            ORDER BY type_page, url
            """
        )
        executions = _query(
            f"""
            SELECT jour, etape, debut, duree_s, statut, nb_elements, modele,
                   nb_appels, llm_s, chargement_modele_s, erreur
            FROM {T_EXECUTIONS}
            ORDER BY debut DESC
            LIMIT @limit
            """,
            [bigquery.ScalarQueryParameter("limit", "INT64", limit_executions)],
        )
        motif = _motif_depuis_base()
        lignes_pages = _masquer([_ligne(r) for r in pages], motif)
        collectes = [p["collecte_le"] for p in lignes_pages if p.get("collecte_le")]
        return SourcesResponse(
            nb_pages=len(lignes_pages),
            derniere_collecte=max(collectes, default=None),
            pages=[PageSource(**p) for p in lignes_pages],
            executions=[ExecutionItem(**e) for e in _masquer([_ligne(r) for r in executions], motif)],
        )
    except Exception as e:
        logger.error(f"❌ /agence402/sources error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ─────────────────────────────────────────
# Rapprochement (privé)
# ─────────────────────────────────────────
@router.get("/rapprochement", response_model=RapprochementResponse, dependencies=[Depends(require_access)])
def get_rapprochement():
    """Rapprochement postes × profil calculé par LLM local, du meilleur score au plus faible. Privé : code d'accès requis."""
    try:
        rows = _query(
            f"""
            SELECT jour, id_poste, titre, score, niveau, modele, version_profil, genere_le, resultat_json
            FROM {T_RAPPROCHEMENT}
            ORDER BY score DESC, titre
            """
        )
        motif = _motif_depuis_base()
        lignes = [_ligne(r) for r in rows]
        postes = [
            RapprochementItem(**_masquer({
                "id_poste": l["id_poste"],
                "titre": l["titre"],
                "score": l["score"],
                "niveau": l["niveau"],
                "resultat": json.loads(l["resultat_json"] or "{}"),
            }, motif))
            for l in lignes
        ]
        premiere = lignes[0] if lignes else {}
        return RapprochementResponse(
            jour=premiere.get("jour"),
            modele=premiere.get("modele"),
            version_profil=premiere.get("version_profil"),
            genere_le=premiere.get("genere_le"),
            postes=postes,
        )
    except Exception as e:
        logger.error(f"❌ /agence402/rapprochement error: {e}")
        raise HTTPException(status_code=500, detail=str(e))