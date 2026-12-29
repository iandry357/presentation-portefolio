"""Description d'une offre France Travail (lot B), pour les offres france_travail_api_<id> et
email_france_travail_<id> : le texte des pages France Travail n'est pas exploitable.
  1. BigQuery emploi_marche.offres_brutes, ligne france_travail_api_<id> à description non vide (l'extrait des
     lignes email_france_travail_* n'est jamais retenu)                                  -> statut "bigquery"
  2. sinon détail de l'API France Travail (client copié de gcp/sync_job, pas d'import)    -> statut "api"
  3. offre absente des deux (404, réponse vide : offre partenaire non déposée)            -> statut "indisponible"
  4. BigQuery ou API en erreur (réseau, identifiants, 5xx), rien obtenu                   -> statut "injoignable"
Appelé au clic par service_capture.py (résultat dans captures/<jour>/<nom>.ft.json) et retenté par
traiter_captures.py tant que la description n'est pas obtenue. Identifiants : FRANCE_TRAVAIL_CLIENT_ID et
FRANCE_TRAVAIL_CLIENT_SECRET dans pilot_coverage/.env.
  python france_travail.py <id_unique ou identifiant FT>     test : affiche le résultat, n'écrit rien"""
import json
import sys
import threading
import time
from datetime import datetime, timedelta

import requests
from google.cloud import bigquery

import common

# --- Paramètres configurables ---
STATUTS_OBTENUS = ("bigquery", "api")
CHAMPS = ("description", "entreprise", "presentation_entreprise", "lieu", "date_publication", "contrat", "salaire",
          "experience", "url")
LONGUEUR_APERCU = 400

_verrou = threading.Lock()  # service FastAPI : routes synchrones exécutées dans un pool de threads
_jeton = None
_jeton_expire = None
_client_bq = None


# --- BigQuery ---

def _client():
    global _client_bq
    with _verrou:
        if _client_bq is None:
            _client_bq = bigquery.Client(project=common.GCP_PROJECT_ID)
        return _client_bq


def lire_bigquery(ft):
    """Champs de la ligne france_travail_api_<ft> de offres_brutes (description non vide), ou None si absente."""
    if not common.GCP_PROJECT_ID:
        raise RuntimeError("GCP_PROJECT_ID absent de pilot_coverage/.env")
    requete = f"""
        SELECT description, entreprise_nom, localisation_libelle, CAST(date_publication AS STRING) AS date_publication,
               type_contrat_libelle, salaire_libelle, experience_libelle, competences, url_offre
        FROM `{common.GCP_PROJECT_ID}.{common.TABLE_OFFRES_BRUTES}`
        WHERE id_unique = @id_unique AND description IS NOT NULL AND TRIM(description) != ''
        LIMIT 1
    """
    config = bigquery.QueryJobConfig(
        maximum_bytes_billed=common.MAX_OCTETS_REQUETE,
        query_parameters=[bigquery.ScalarQueryParameter("id_unique", "STRING", f"{common.PREFIXE_ID_FT_API}{ft}")])
    lignes = list(_client().query(requete, job_config=config).result())
    if not lignes:
        return None
    l = lignes[0]
    return {"description": l["description"].strip(), "entreprise": l["entreprise_nom"], "presentation_entreprise": None,
            "lieu": l["localisation_libelle"], "date_publication": l["date_publication"],
            "contrat": l["type_contrat_libelle"], "salaire": l["salaire_libelle"], "experience": l["experience_libelle"],
            "competences": list(l["competences"] or []), "url": l["url_offre"]}


# --- API France Travail ---

def _jeton_api():
    """Jeton OAuth (client_credentials), gardé jusqu'à 60 s avant son expiration."""
    global _jeton, _jeton_expire
    with _verrou:
        if _jeton and _jeton_expire and datetime.now() < _jeton_expire:
            return _jeton
        if not (common.FRANCE_TRAVAIL_CLIENT_ID and common.FRANCE_TRAVAIL_CLIENT_SECRET):
            raise RuntimeError("FRANCE_TRAVAIL_CLIENT_ID / FRANCE_TRAVAIL_CLIENT_SECRET absents de pilot_coverage/.env")
        reponse = requests.post(common.FT_TOKEN_URL, params={"realm": common.FT_TOKEN_REALM},
                                data={"grant_type": "client_credentials", "client_id": common.FRANCE_TRAVAIL_CLIENT_ID,
                                      "client_secret": common.FRANCE_TRAVAIL_CLIENT_SECRET,
                                      "scope": common.FT_TOKEN_SCOPES},
                                timeout=common.FT_TIMEOUT_S)
        reponse.raise_for_status()
        donnees = reponse.json()
        _jeton = donnees["access_token"]
        _jeton_expire = datetime.now() + timedelta(seconds=donnees.get("expires_in", 1499) - 60)
        return _jeton


def lire_api(ft):
    """Champs du détail de l'offre, ou None si l'offre est absente de l'API (404, 204, réponse ou description vide)."""
    reponse = requests.get(f"{common.FT_OFFRE_URL}/{ft}", timeout=common.FT_TIMEOUT_S,
                           headers={"Authorization": f"Bearer {_jeton_api()}", "Accept": "application/json"})
    if reponse.status_code in (204, 404) or (reponse.ok and not reponse.content):
        return None
    reponse.raise_for_status()
    o = reponse.json()
    description = (o.get("description") or "").strip()
    if not description:
        return None
    entreprise = o.get("entreprise") or {}
    return {"description": description, "entreprise": entreprise.get("nom"),
            "presentation_entreprise": entreprise.get("description"),
            "lieu": (o.get("lieuTravail") or {}).get("libelle"), "date_publication": o.get("dateCreation"),
            "contrat": o.get("typeContratLibelle"), "salaire": (o.get("salaire") or {}).get("libelle"),
            "experience": o.get("experienceLibelle"),
            "competences": [c["libelle"] for c in o.get("competences") or [] if c.get("libelle")],
            "url": (o.get("origineOffre") or {}).get("urlOrigine")}


# --- Description d'une offre ---

def description_ft(ft):
    """Résultat complet (dict) : statut, champs de l'offre, erreurs, date, durée. Ne lève jamais d'exception."""
    debut = time.perf_counter()
    res = {"ft_id": ft, "statut": "", "date": f"{datetime.now():%Y-%m-%d %H:%M:%S}", "duree_s": None, "erreurs": [],
           **{c: None for c in CHAMPS}, "competences": []}
    for statut, lire in (("bigquery", lire_bigquery), ("api", lire_api)):
        try:
            champs = lire(ft)
        except Exception as e:
            res["erreurs"].append(f"{statut} : {type(e).__name__} : {e}")
            continue
        if champs:
            res.update(champs, statut=statut)
            break
    else:
        res["statut"] = "injoignable" if res["erreurs"] else "indisponible"
    res["duree_s"] = round(time.perf_counter() - debut, 2)
    return res


def resume(res):
    """Résumé enregistré dans le .json de la capture et renvoyé au popup."""
    return {"statut": res.get("statut"), "longueur_description": len(res.get("description") or ""),
            "erreurs": res.get("erreurs") or [], "duree_s": res.get("duree_s")}


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Usage : python france_travail.py <id_unique ou identifiant FT>")
    ft = common.ft_id(sys.argv[1]) or sys.argv[1]
    res = description_ft(ft)
    apercu = (res["description"] or "")[:LONGUEUR_APERCU]
    print(json.dumps({k: v for k, v in res.items() if k != "description"}, ensure_ascii=False, indent=2))
    print(f"\nDescription ({len(res['description'] or '')} caractères) :\n{apercu}")


if __name__ == "__main__":
    main()
