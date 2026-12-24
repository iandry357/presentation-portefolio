"""Profil figé de l'Analyste (X4) -> input/profil.json (local, hors Git). À relancer quand le profil ou les cibles
changent ; l'empreinte `version_profil` rend les bancs comparables d'un lancement à l'autre.
Sources, en lecture seule :
  - PostgreSQL de production, table experiences (utilisateur lecture seule de Top Offres : PG_HOST, PG_PORT, PG_DB,
    PG_USER, PG_PASSWORD dans pilot_coverage/.env) ; texte construit comme construire_texte_profil de
    realisations/top-offres/pipeline/collectors/profil_collector.py (copie, l'entreprise est exclue) ;
  - BigQuery top_offres.cibles : cibles de la version validée la plus récente (comme lire_cibles_validees du
    loader de Top Offres).
  python exporter_profil.py
"""
import hashlib
import json
import time
from datetime import datetime

import psycopg2
from google.cloud import bigquery

import common

# --- Paramètres configurables ---
VARIABLES_PG = ("PG_HOST", "PG_PORT", "PG_DB", "PG_USER", "PG_PASSWORD")
CARACTERES_PAR_TOKEN = 3.5  # estimation grossière, pour prévenir d'un profil trop long pour num_ctx


def lire_experiences():
    manquantes = [v for v in VARIABLES_PG if not common.cle_api(v)]
    if manquantes:
        raise SystemExit(f"Variables absentes de pilot_coverage/.env : {', '.join(manquantes)}")
    conn = psycopg2.connect(host=common.cle_api("PG_HOST"), port=int(common.cle_api("PG_PORT")),
                            dbname=common.cle_api("PG_DB"), user=common.cle_api("PG_USER"),
                            password=common.cle_api("PG_PASSWORD"), sslmode="require")
    try:
        conn.set_session(readonly=True)
        with conn.cursor() as cur:
            cur.execute("SELECT role, start_date, end_date, context, technologies "
                        "FROM experiences ORDER BY start_date DESC")
            colonnes = [c[0] for c in cur.description]
            return [dict(zip(colonnes, ligne)) for ligne in cur.fetchall()]
    finally:
        conn.close()


def construire_texte_profil(experiences):
    """Copie de profil_collector.construire_texte_profil (Top Offres)."""
    blocs = []
    for exp in experiences:
        debut = str(exp["start_date"]) if exp["start_date"] else "?"
        fin = str(exp["end_date"]) if exp["end_date"] else "aujourd'hui"
        technologies = ", ".join(exp["technologies"]) if exp["technologies"] else "non précisées"
        blocs.append(
            f"[EXPERIENCE] {exp['role']}\n"
            f"Période : {debut} à {fin}\n"
            f"Contexte : {exp['context'] or ''}\n"
            f"Technologies : {technologies}"
        )
    return "\n\n".join(blocs)


def lire_cibles_validees():
    if not common.GCP_PROJECT_ID:
        raise SystemExit("Variable GCP_PROJECT_ID absente.")
    table = f"{common.GCP_PROJECT_ID}.{common.TABLE_CIBLES}"
    requete = f"""
        SELECT version_cibles, intitule, niveau, description
        FROM `{table}`
        WHERE statut = 'validee'
          AND version_cibles = (
              SELECT version_cibles FROM `{table}`
              WHERE statut = 'validee' ORDER BY valide_le DESC LIMIT 1
          )
        ORDER BY cible_id
    """
    client = bigquery.Client(project=common.GCP_PROJECT_ID)
    config = bigquery.QueryJobConfig(maximum_bytes_billed=common.MAX_OCTETS_REQUETE)
    return [dict(ligne.items()) for ligne in client.query(requete, job_config=config).result()]


def main():
    debut = time.perf_counter()
    experiences = lire_experiences()
    if not experiences:
        raise SystemExit("Aucune expérience lue dans la table experiences.")
    cibles = lire_cibles_validees()
    texte = construire_texte_profil(experiences)
    version_cibles = cibles[0]["version_cibles"] if cibles else None
    cibles = [{k: c[k] for k in ("intitule", "niveau", "description")} for c in cibles]
    contenu = json.dumps({"texte_profil": texte, "cibles": cibles}, ensure_ascii=False, sort_keys=True)
    profil = {
        "version_profil": hashlib.sha256(contenu.encode("utf-8")).hexdigest()[:12],
        "cree_le": f"{datetime.now():%Y-%m-%d %H:%M:%S}",
        "nb_experiences": len(experiences),
        "version_cibles": version_cibles,
        "texte_profil": texte,
        "cibles": cibles,
    }
    common.DOSSIER_INPUT.mkdir(parents=True, exist_ok=True)
    common.ecrire_json(common.FICHIER_PROFIL, profil)
    tokens = int((len(texte) + len(json.dumps(cibles, ensure_ascii=False))) / CARACTERES_PAR_TOKEN)
    print(f"{len(experiences)} expériences, {len(cibles)} cibles (version {version_cibles or 'aucune validée'})")
    print(f"Profil : {len(texte)} caractères, ≈ {tokens} tokens avec les cibles (num_ctx {common.NUM_CTX})")
    print(f"-> {common.FICHIER_PROFIL} (version_profil {profil['version_profil']})")
    common.journaliser("exporter_profil.py", debut, experiences=len(experiences), cibles=len(cibles),
                       version_cibles=version_cibles, version_profil=profil["version_profil"], tokens_estimes=tokens)


if __name__ == "__main__":
    main()
