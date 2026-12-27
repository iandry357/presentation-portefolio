"""
Chargement BigQuery — Agence 402 (dataset agence402), pour un jour de collecte.
  pages_brutes  : une ligne par page collectée, table remplacée.
  postes        : une ligne par poste, MERGE sur id_poste (premiere_vue, derniere_vue, statut ouvert / retiré).
  entreprise    : une ligne, fiche complète en JSON sérialisé (fiche_json), table remplacée.
  rapprochement : une ligne par poste, résultat complet en JSON sérialisé (resultat_json), table remplacée ;
                  donnée privée (servie derrière l'accès privé du backend).
  executions    : une ligne par étape exécutée (traces locales executions.json), ajout sans doublon (etape, debut).
Entrée : data/pages/<jour>/ (index.json + .txt) et data/extraction/<jour>/ (postes.json, entreprise.json,
rapprochement.json, executions.json).
Un jour plus ancien que les pages déjà en base est refusé (il retirerait des postes encore ouverts).
Chaque table est rechargeable sans effet de bord : relancer l'étape après un échec partiel suffit.
"""
import json
import logging
from datetime import date, datetime, timezone
from typing import Dict, List

from google.api_core.exceptions import NotFound
from google.cloud import bigquery
from google.oauth2 import service_account

from pipeline import config

logger = logging.getLogger(__name__)

TABLE_PAGES = "pages_brutes"
TABLE_POSTES = "postes"
TABLE_POSTES_JOUR = "_postes_jour"      # table de passage du MERGE, supprimée après usage
TABLE_ENTREPRISE = "entreprise"
TABLE_RAPPROCHEMENT = "rapprochement"
TABLE_EXECUTIONS = "executions"
FICHIER_EXECUTIONS = "executions.json"  # traces écrites par l'orchestrateur dans data/extraction/<jour>/
FICHIER_RAPPROCHEMENT = "rapprochement.json"
STATUT_OUVERT = "ouvert"
STATUT_RETIRE = "retiré"

SCHEMA_PAGES = [
    bigquery.SchemaField("url", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("fichier", "STRING"),
    bigquery.SchemaField("type_page", "STRING"),
    bigquery.SchemaField("titre", "STRING"),
    bigquery.SchemaField("longueur", "INT64"),
    bigquery.SchemaField("empreinte", "STRING"),
    bigquery.SchemaField("collecte_le", "TIMESTAMP"),
    bigquery.SchemaField("texte", "STRING"),
    bigquery.SchemaField("charge_le", "TIMESTAMP", mode="REQUIRED"),
]

LISTES_POSTE = ("missions", "profil", "atouts", "pourquoi", "processus")
SCHEMA_POSTES_JOUR = [
    bigquery.SchemaField("id_poste", "STRING", mode="REQUIRED"),
    *[bigquery.SchemaField(c, "STRING")
      for c in ("titre", "url", "contrat", "lieu", "experience", "demarrage", "introduction")],
    *[bigquery.SchemaField(c, "STRING", mode="REPEATED") for c in LISTES_POSTE],
    bigquery.SchemaField("empreinte", "STRING"),
    bigquery.SchemaField("collecte_le", "TIMESTAMP"),
]
CHAMPS_POSTE = [champ.name for champ in SCHEMA_POSTES_JOUR]
SCHEMA_POSTES = SCHEMA_POSTES_JOUR + [
    bigquery.SchemaField("premiere_vue", "TIMESTAMP"),
    bigquery.SchemaField("derniere_vue", "TIMESTAMP"),
    bigquery.SchemaField("statut", "STRING"),
    bigquery.SchemaField("charge_le", "TIMESTAMP"),
]

SCHEMA_ENTREPRISE = [
    bigquery.SchemaField("jour", "DATE", mode="REQUIRED"),
    bigquery.SchemaField("modele", "STRING"),
    bigquery.SchemaField("genere_le", "TIMESTAMP"),
    bigquery.SchemaField("sources", "STRING", mode="REPEATED"),
    bigquery.SchemaField("resume_activite", "STRING"),
    bigquery.SchemaField("valeurs_controlees", "INT64"),
    bigquery.SchemaField("valeurs_ancrees", "INT64"),
    bigquery.SchemaField("fiche_json", "STRING"),      # entreprise.json complet, lu tel quel par le backend
    bigquery.SchemaField("charge_le", "TIMESTAMP", mode="REQUIRED"),
]

SCHEMA_RAPPROCHEMENT = [
    bigquery.SchemaField("jour", "DATE", mode="REQUIRED"),
    bigquery.SchemaField("id_poste", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("titre", "STRING"),
    bigquery.SchemaField("empreinte", "STRING"),
    bigquery.SchemaField("version_profil", "STRING"),
    bigquery.SchemaField("version_consignes", "STRING"),
    bigquery.SchemaField("modele", "STRING"),
    bigquery.SchemaField("score", "INT64"),
    bigquery.SchemaField("niveau", "STRING"),
    bigquery.SchemaField("score_profil", "FLOAT64"),
    bigquery.SchemaField("score_atouts", "FLOAT64"),
    bigquery.SchemaField("annees_experience", "FLOAT64"),
    bigquery.SchemaField("depuis_cache", "BOOL"),
    bigquery.SchemaField("resultat_json", "STRING"),   # entrée complète du poste dans rapprochement.json
    bigquery.SchemaField("genere_le", "TIMESTAMP"),
    bigquery.SchemaField("charge_le", "TIMESTAMP", mode="REQUIRED"),
]

SCHEMA_EXECUTIONS = [
    bigquery.SchemaField("jour", "DATE", mode="REQUIRED"),
    bigquery.SchemaField("etape", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("debut", "TIMESTAMP", mode="REQUIRED"),
    bigquery.SchemaField("duree_s", "FLOAT64"),
    bigquery.SchemaField("statut", "STRING"),
    bigquery.SchemaField("nb_elements", "INT64"),          # pages, postes, ou valeurs ancrées selon l'étape
    bigquery.SchemaField("modele", "STRING"),
    bigquery.SchemaField("nb_appels", "INT64"),
    bigquery.SchemaField("llm_s", "FLOAT64"),
    bigquery.SchemaField("chargement_modele_s", "FLOAT64"),
    bigquery.SchemaField("erreur", "STRING"),
    bigquery.SchemaField("charge_le", "TIMESTAMP", mode="REQUIRED"),
]


def _client() -> bigquery.Client:
    credentials = service_account.Credentials.from_service_account_file(
        str(config.GCP_SA_KEY_PATH),
        scopes=["https://www.googleapis.com/auth/cloud-platform"],
    )
    return bigquery.Client(project=config.GCP_PROJECT_ID, credentials=credentials)


def _ref(table: str) -> str:
    return f"{config.GCP_PROJECT_ID}.{config.BQ_DATASET}.{table}"


def _lire_json(chemin):
    return json.loads(chemin.read_text(encoding="utf-8"))


def _ecrire(client: bigquery.Client, table: str, schema: List, lignes: List[Dict], mode: str) -> int:
    job_config = bigquery.LoadJobConfig(schema=schema, write_disposition=mode)
    client.load_table_from_json(lignes, _ref(table), job_config=job_config).result()
    return len(lignes)


def _controler_jour(client: bigquery.Client, jour: str) -> None:
    """Refuse un jour plus ancien que les pages déjà en base."""
    try:
        client.get_table(_ref(TABLE_PAGES))
    except NotFound:
        return
    requete = f"SELECT MAX(DATE(collecte_le)) AS dernier FROM `{_ref(TABLE_PAGES)}`"
    dernier = next(iter(client.query(requete).result())).dernier
    if dernier and date.fromisoformat(jour) < dernier:
        raise RuntimeError(f"jour {jour} plus ancien que les données en base ({dernier}) : chargement refusé")


def _charger_pages(client: bigquery.Client, jour: str, maintenant: datetime) -> int:
    dossier = config.PAGES_DIR / jour
    pages = _lire_json(dossier / "index.json")
    if not pages:
        logger.warning("⚠️  Aucune page : table pages_brutes inchangée")
        return 0
    colonnes = ("url", "fichier", "type_page", "titre", "longueur", "empreinte", "collecte_le")
    lignes = [
        {
            **{c: page.get(c) for c in colonnes},
            "texte": (dossier / f"{page['fichier']}.txt").read_text(encoding="utf-8"),
            "charge_le": maintenant.isoformat(),
        }
        for page in pages
    ]
    nb = _ecrire(client, TABLE_PAGES, SCHEMA_PAGES, lignes, bigquery.WriteDisposition.WRITE_TRUNCATE)
    logger.info(f"✅ {nb} pages -> {_ref(TABLE_PAGES)} (table remplacée)")
    return nb


def _charger_postes(client: bigquery.Client, jour: str, maintenant: datetime) -> int:
    postes = _lire_json(config.EXTRACTION_DIR / jour / "postes.json")
    if not postes:
        logger.warning("⚠️  Aucun poste : table postes inchangée (aucun poste retiré)")
        return 0

    client.create_table(bigquery.Table(_ref(TABLE_POSTES), schema=SCHEMA_POSTES), exists_ok=True)
    lignes = [{c: poste.get(c) for c in CHAMPS_POSTE} for poste in postes]
    _ecrire(client, TABLE_POSTES_JOUR, SCHEMA_POSTES_JOUR, lignes, bigquery.WriteDisposition.WRITE_TRUNCATE)

    maj = ", ".join(f"{c} = S.{c}" for c in CHAMPS_POSTE if c != "id_poste")
    colonnes = ", ".join(CHAMPS_POSTE)
    valeurs = ", ".join(f"S.{c}" for c in CHAMPS_POSTE)
    requete = f"""
        MERGE `{_ref(TABLE_POSTES)}` T
        USING `{_ref(TABLE_POSTES_JOUR)}` S
        ON T.id_poste = S.id_poste
        WHEN MATCHED THEN
          UPDATE SET {maj}, derniere_vue = S.collecte_le, statut = @ouvert, charge_le = @maintenant
        WHEN NOT MATCHED BY TARGET THEN
          INSERT ({colonnes}, premiere_vue, derniere_vue, statut, charge_le)
          VALUES ({valeurs}, S.collecte_le, S.collecte_le, @ouvert, @maintenant)
        WHEN NOT MATCHED BY SOURCE AND T.statut = @ouvert THEN
          UPDATE SET statut = @retire, charge_le = @maintenant
    """
    parametres = bigquery.QueryJobConfig(query_parameters=[
        bigquery.ScalarQueryParameter("ouvert", "STRING", STATUT_OUVERT),
        bigquery.ScalarQueryParameter("retire", "STRING", STATUT_RETIRE),
        bigquery.ScalarQueryParameter("maintenant", "TIMESTAMP", maintenant),
    ])
    try:
        job = client.query(requete, job_config=parametres)
        job.result()
    finally:
        client.delete_table(_ref(TABLE_POSTES_JOUR), not_found_ok=True)

    comptes = {
        ligne.statut: ligne.nb
        for ligne in client.query(
            f"SELECT statut, COUNT(*) AS nb FROM `{_ref(TABLE_POSTES)}` GROUP BY statut"
        ).result()
    }
    logger.info(f"✅ {len(lignes)} postes du jour -> {_ref(TABLE_POSTES)} (MERGE, "
                f"{job.num_dml_affected_rows} lignes touchées ; en base : {json.dumps(comptes, ensure_ascii=False)})")
    return len(lignes)


def _charger_entreprise(client: bigquery.Client, jour: str, maintenant: datetime) -> int:
    fiche = _lire_json(config.EXTRACTION_DIR / jour / "entreprise.json")
    controle = fiche.get("controle", {})
    ligne = {
        "jour": fiche["jour"],
        "modele": fiche.get("modele"),
        "genere_le": fiche.get("genere_le"),
        "sources": fiche.get("sources", []),
        "resume_activite": fiche.get("resume_activite"),
        "valeurs_controlees": sum(bloc.get("valeurs", 0) for bloc in controle.values()),
        "valeurs_ancrees": sum(bloc.get("ancrees", 0) for bloc in controle.values()),
        "fiche_json": json.dumps(fiche, ensure_ascii=False),
        "charge_le": maintenant.isoformat(),
    }
    _ecrire(client, TABLE_ENTREPRISE, SCHEMA_ENTREPRISE, [ligne], bigquery.WriteDisposition.WRITE_TRUNCATE)
    logger.info(f"✅ Fiche entreprise du {fiche['jour']} -> {_ref(TABLE_ENTREPRISE)} (table remplacée, "
                f"{ligne['valeurs_ancrees']}/{ligne['valeurs_controlees']} valeurs ancrées)")
    return 1


def _charger_rapprochement(client: bigquery.Client, jour: str, maintenant: datetime) -> int:
    chemin = config.EXTRACTION_DIR / jour / FICHIER_RAPPROCHEMENT
    if not chemin.exists():
        logger.warning(f"⚠️  Pas de rapprochement ({chemin}) : table rapprochement inchangée")
        return 0
    doc = _lire_json(chemin)
    if not doc.get("postes"):
        logger.warning("⚠️  Rapprochement sans poste : table rapprochement inchangée")
        return 0
    lignes = [
        {
            "jour": doc["jour"],
            "id_poste": p["id_poste"],
            "titre": p.get("titre"),
            "empreinte": p.get("empreinte"),
            "version_profil": doc.get("version_profil"),
            "version_consignes": doc.get("version_consignes"),
            "modele": doc.get("modele"),
            "score": p.get("score"),
            "niveau": p.get("niveau"),
            "score_profil": p.get("score_profil"),
            "score_atouts": p.get("score_atouts"),
            "annees_experience": (p.get("experience") or {}).get("annees_hors_stages"),
            "depuis_cache": p.get("depuis_cache"),
            "resultat_json": json.dumps(p, ensure_ascii=False),
            "genere_le": doc.get("genere_le"),
            "charge_le": maintenant.isoformat(),
        }
        for p in doc["postes"]
    ]
    nb = _ecrire(client, TABLE_RAPPROCHEMENT, SCHEMA_RAPPROCHEMENT, lignes, bigquery.WriteDisposition.WRITE_TRUNCATE)
    logger.info(f"✅ {nb} rapprochements -> {_ref(TABLE_RAPPROCHEMENT)} (table remplacée)")
    return nb


def _charger_executions(client: bigquery.Client, jour: str, maintenant: datetime) -> int:
    chemin = config.EXTRACTION_DIR / jour / FICHIER_EXECUTIONS
    if not chemin.exists():
        logger.warning(f"⚠️  Pas de traces d'exécution ({chemin}) : table executions inchangée")
        return 0
    traces = _lire_json(chemin)

    client.create_table(bigquery.Table(_ref(TABLE_EXECUTIONS), schema=SCHEMA_EXECUTIONS), exists_ok=True)
    requete = f"SELECT etape, debut FROM `{_ref(TABLE_EXECUTIONS)}` WHERE jour = @jour"
    parametres = bigquery.QueryJobConfig(query_parameters=[
        bigquery.ScalarQueryParameter("jour", "DATE", jour),
    ])
    deja = {(ligne.etape, ligne.debut) for ligne in client.query(requete, job_config=parametres).result()}

    nouvelles = [t for t in traces if (t["etape"], datetime.fromisoformat(t["debut"])) not in deja]
    if not nouvelles:
        logger.info(f"⏭️  {len(traces)} traces d'exécution déjà en base")
        return 0
    colonnes = [champ.name for champ in SCHEMA_EXECUTIONS if champ.name != "charge_le"]
    lignes = [{**{c: t.get(c) for c in colonnes}, "charge_le": maintenant.isoformat()} for t in nouvelles]
    nb = _ecrire(client, TABLE_EXECUTIONS, SCHEMA_EXECUTIONS, lignes, bigquery.WriteDisposition.WRITE_APPEND)
    logger.info(f"✅ {nb} traces d'exécution -> {_ref(TABLE_EXECUTIONS)} (ajout, {len(traces) - nb} déjà en base)")
    return nb


def charger(jour: str) -> Dict[str, int]:
    """Charge les données locales du <jour> dans les 5 tables ; renvoie le nombre de lignes par table."""
    client = _client()
    _controler_jour(client, jour)
    maintenant = datetime.now(timezone.utc)
    bilan = {
        TABLE_PAGES: _charger_pages(client, jour, maintenant),
        TABLE_POSTES: _charger_postes(client, jour, maintenant),
        TABLE_ENTREPRISE: _charger_entreprise(client, jour, maintenant),
        TABLE_RAPPROCHEMENT: _charger_rapprochement(client, jour, maintenant),
        TABLE_EXECUTIONS: _charger_executions(client, jour, maintenant),
    }
    logger.info(f"📦 BigQuery {config.BQ_DATASET} {json.dumps(bilan)}")
    return bilan
