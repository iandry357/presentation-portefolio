# Pilote de couverture (`pilot_coverage/`)

Exploration isolée : retrouver la description complète des offres de Top Offres. Les résultats restent en local
et BigQuery est en lecture seule. Cahier : `_docs-local/specs/pilot-coverage.md`.

- **Phase 1 (2026-11-10 → 2026-12-07)** : recherche automatique sur les sites employeurs (moteur de recherche,
  domaine, sitemaps). Conservée, désactivée par défaut à partir de X3.
- **Phase 2 (à partir du 2026-12-21)** : capture manuelle depuis Edge (extension et service local), traitée en
  priorité par `run_all.bat`. Étapes X1 à X5 du cahier.
  LinkedIn : inutile de déplier les « … plus » pour la description, le texte replié est déjà dans la page (vérifié sur
  Elevate et IDEMIA) ; le bloc « Priorités de l'entreprise » est peut-être tronqué sans dépliage (à vérifier).

Les sites d'offres (APEC, HelloWork, etc.) ne sont jamais collectés automatiquement (CGU, droit des bases de données).

## Installation

```bat
cd /d "C:\Users\iandr\Documents\EXP\exp 2.0\projet cv\presentation-portefolio\pilot_coverage"
python -m venv .venv
call .venv\Scripts\activate.bat
pip install -r requirements.txt
```

`.env` (hors Git) : `GCP_PROJECT_ID` ; `BRAVE_API_KEY` et `SERPER_API_KEY` facultatifs (moteurs payants) ;
`OLLAMA_URL` facultatif (défaut `http://localhost:11434`) ; `PG_HOST`, `PG_PORT`, `PG_DB`, `PG_USER`, `PG_PASSWORD`
(utilisateur PostgreSQL en lecture seule de Top Offres, pour `exporter_profil.py`).

## Agents locaux (X4, Ollama)

| Script | Rôle | Sortie |
|---|---|---|
| `banc_extracteur.py [--jour AAAA-MM-JJ]` | Extracteur (ancres de la description, entreprise, lieu, offre expirée) puis Parser (`parsed_data` de `job_crew`) sur les captures | `output/banc_extracteur_<date>.csv` et un JSON par capture |
| `exporter_profil.py` | Profil figé : expériences (PostgreSQL, table `experiences`) et cibles validées (`top_offres.cibles`), avec une empreinte `version_profil` ; à relancer quand le profil change | `input/profil.json` |
| `banc_analyste.py [--source <banc>]` | Analyste (`analysis` de `job_crew` : score, points forts, écarts, différenciants, recommandation) sur le dernier banc de l'Extracteur ; une analyse par offre (capture la plus récente) | `output/banc_analyste_<date>.csv` et un JSON par offre |

Modèles : `MODELE_EXTRACTEUR`, `MODELE_PARSER`, `MODELE_ANALYSTE` (défaut `gemma4:e4b`, surchargeables dans le
`.env`). Offres expirées analysées aussi : une offre expirée et pertinente est marquée `a_surveiller` (republication
possible). Colonne `mon_avis` du CSV de l'Analyste à remplir à la main.

## Lancement

```bat
call .venv\Scripts\activate.bat
run_all.bat        & rem offres d'hier et d'aujourd'hui
run_all.bat 3      & rem offres des 3 derniers jours
```

Paramètres en tête de `run_all.bat` (`JOURS_MAX`, `RELECTURE`, `FOURNISSEURS`) et de `common.py`.

## Enchaînement de `run_all.bat`

| # | Script | Rôle | Sortie |
|---|---|---|---|
| 1 | `recap.py --debut` | Marque le début du lot | `output/executions.log` |
| 2 | `00_inspect_schema.py` | Offres de `top_offres.mart_top_du_jour` (repli `emploi_marche.stg_offres`), plafond 1 Go | `input/offers_sample.csv` |
| 3 | `purge_vides.py` | Supprime du cache les recherches vides et les offres sans domaine, pour les rejouer | `cache/` |
| 4 | `run_pilot.py --etape-a-seule` | Recherche du domaine employeur | `cache/offers/` |
| 5 | `domaine_alternatif.py --injecter` | Domaine sans moteur payant (Wikidata, domaine deviné) | `output/domaines_alternatifs.csv` |
| 6 | `sitemap_check.py --verifier` | Sitemaps, rapprochement titre / URL, téléchargement | `output/sitemap_check.csv` |
| 7 | `regrouper.py --telecharger` | Départage, empreinte des descriptions, doublons | `output/sitemap_final.csv`, `groupes.csv` |
| 8 | `exporter.py` | Un dossier par entreprise | `output/entreprises/` |
| 9 | `recap.py --archiver` | Récapitulatif et archivage du lot | `output/lots/<date>_<heure>/` |

Scripts hors enchaînement :
- `search.py "requête"` : test de recherche et état des compteurs ;
- `fetch.py` : téléchargement et extraction (JSON-LD `JobPosting`, sinon bloc principal) ;
- `comparer_lots.py --avant <lot> --apres <lot>` : nouvelles, déjà vues et republiées → `comparaison.csv`.

## Plafond de recherche

Les compteurs cumulés sont dans `cache/counters.json`. `MAX_REQUETES_TOTAL` (`common.py`) a été relevé à 5 000 le
2026-12-21, avec 1 325 requêtes consommées (DuckDuckGo 1 305, Brave 10, Serper 10). Serper est plafonné à part
(`MAX_REQUETES_SERPER`). En X3, le plafond ne comptera plus que les moteurs payants.

## Résultats de la phase 1 (14 lots)

| | Valeur |
|---|---|
| Offres traitées (cumul des lots, avec chevauchements) | 5 244 |
| Identifiants distincts (estimation par le haut) | ≈ 3 470 |
| Offres avec description | 485, soit 9,2 % |
| Taux par lot | 11 à 15 % mi-novembre, ≈ 6 % en décembre |
| Première cause d'échec | `titre_non_present` (≈ 45 % des offres) |
| Republications sous un nouvel identifiant (même entreprise et même titre) | 991 sur 4 258, soit 23 % |

Conclusion : la recherche automatique plafonne autour de 10 %, d'où la capture manuelle de la phase 2. Une
description capturée peut resservir pour les republications de la même offre.

Lot inexploitable : `2026-11-27_14-40` (57 offres, toutes déjà vues : mart non rafraîchi). `2026-11-23_12-13`
est un lancement vide.

## Données (hors Git)

`input/`, `cache/`, `output/`, `.env`, puis `captures/` en phase 2.