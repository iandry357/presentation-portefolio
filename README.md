# Portfolio CV — Iandry RAKOTONIAINA

Plateforme full-stack d'intelligence de recherche d'emploi, construite en solo, à double vocation :

1. **Portfolio technique live** — démontrer des compétences réelles Data/AI Engineering, ML et MLOps à travers des MVPs sectoriels déployés en production.
2. **Outil de veille emploi opérationnel** — observatoire du marché de l'emploi data, utilisé au quotidien (collecte multi-sources, scoring sémantique, enrichissement IA, suivi de candidatures).

🔗 **Démo live** : [portfoliocvcy2iktuv-portfolio-cv-frontend.functions.fnc.fr-par.scw.cloud](https://portfoliocvcy2iktuv-portfolio-cv-frontend.functions.fnc.fr-par.scw.cloud/)
📁 **Repo** : [github.com/iandry357/presentation-portefolio](https://github.com/iandry357/presentation-portefolio/tree/infra-scaleway-v1.1)

---

## Sommaire

- [Ce que fait la plateforme](#ce-que-fait-la-plateforme)
- [Architecture globale](#architecture-globale)
- [MVPs sectoriels](#mvps-sectoriels)
- [Workflows clés](#workflows-clés)
- [Infrastructure](#infrastructure)
- [Stack technique](#stack-technique)
- [Pages de la plateforme](#pages-de-la-plateforme)
- [Pipeline Gmail alerts](#pipeline-gmail-alerts)
- [Prérequis](#prérequis)
- [Installation et lancement](#installation-et-lancement)
- [Variables d'environnement](#variables-denvironnement)
- [Déploiement](#déploiement)
- [Structure du projet](#structure-du-projet)
- [Roadmap](#roadmap)

---

## Ce que fait la plateforme

| Module | Description |
|---|---|
| **CV interactif** | Chatbot RAG (BM25 + VoyageAI embeddings + reranking, LiteLLM multi-provider) qui répond aux questions sur le parcours |
| **Matching d'offres** | Collecte automatique France Travail + Gmail alerts (10 sources), scoring hybride, enrichissement agents LLM |
| **Tracker de candidatures** | Suivi des offres avec statuts, ajout manuel ; enrichissement offre via CrewAI + fiche entreprise via LangChain LCEL (`company_crew`) ; suivi des pipelines via LangSmith |
| **Explorer** | Parcours paginé de toutes les offres collectées avec filtres avancés |
| **Observatoire Marché** | Analytics BigQuery temps réel sur le marché de l'emploi data/ML (Q01–Q11), désormais servi par une **couche de transformation dbt** (Q01–Q10 lisent des tables agrégées, Q11 reste en lecture directe) |
| **Feedback** | Système de retour visiteur intégré sur toutes les pages |
| **Accès public / privé** | Version publique des offres pour tout visiteur ; statut, notes, fiches, Explorer, Companies et actions d'écriture réservés derrière un code unique (session de 15 min glissantes, cookie httpOnly) |
| **Réalisations** | 7 MVPs et 1 POC listés — Sanofi (Graph RAG + LLM fine-tuné), Savencia (NLP + Computer Vision), SG Assurances (YOLO + NER + QLoRA), Banque de France (Classification + RAG + Scoring EBA), Gestion Patrimoine (RAG juridique + function calling ReAct), Top Offres (classement quotidien des offres par LLM local, dbt, BigQuery), Immobilier (DVF + DPE + BDNB, loyers, carte IGN, assistant juridique, Paris 75), KYC pseudonymisation (POC : OCR + NER zero-shot sur formulaires scannés, mesure des fuites) |
| **POC de veille entreprise** | Pages non listées (noindex) : SQLI, Beelix, Wavestone — veille + Ask AI (RAG) + topic modeling, construits en quelques jours pour un échange avec l'entreprise |

---

## Architecture globale

```
Frontend (Next.js — Scaleway)
          │
          │ HTTP/REST — jobs, explore, companies, accès : proxy Next.js `/backend/*`
          │ (cookies first-party) ; MVPs sectoriels : appel direct
          ▼
Backend (FastAPI — Scaleway Serverless Container)
          │
          ├── RAG Chatbot CV ───────────────► PostgreSQL + pgvector (Scaleway)
          │
          ├── Pipeline Jobs
          │     ├── Collecte France Travail API
          │     ├── Collecte Gmail alerts (10 sources)
          │     ├── Scoring hybride (BM25 + VoyageAI + rerank-2)
          │     └── Enrichissement CrewAI (Parser → Analyste → Rédacteur)
          │
          ├── Routers Réalisations (sanofi / savencia / sg / banque_de_france / gestion_patrimoine / kyc_pseudonymisation)
          │     ├── orchestrator_client.py ──► Orchestrateur OVH :8080
          │     │                                 │
          │     │                                 ▼
          │     │                        Wake-on-demand des services ML et des llama-server
          │     │                        (démarrage/arrêt containers Docker,
          │     │                         timer d'inactivité 5 min, groupe llama limité à 2 actifs)
          │     │
          │     └── profil_agent.py (gestion_patrimoine) ──► Mistral / Gemini (LiteLLM, appel direct, pas de service dédié)
          │
          ├── Routers Top Offres / Immobilier ──► BigQuery (comptes de service dédiés) ;
          │     Immobilier : + ChromaDB `referentiel_immobilier` (assistant, embeddings Mistral),
          │     API IGN (Géoplateforme, API Carto) et Géorisques
          │
          ├── Routers POC de veille (sqli / beelix / wavestone) ──► BigQuery + ChromaDB (RAG)
          │
          ├── Contrôle d'accès public / privé (/access) — gardes sur Explorer, Companies, routes d'écriture jobs
          │
          ├── API Jobs / CV / Explorer / Market / Feedback
          │
          └── GCP BigQuery ◄──────────────── Cloud Run Job (sync-ft-bigquery)
                    │                               ▲
                    │ déclenche (fire-and-forget)  GCP Workflows
                    ▼                               ▲
              Cloud Run Job (dbt-emploi-marche)   Cloud Scheduler (3 triggers)
                    │
                    ▼
        stg_offres / int_offres_agg_* (BigQuery)

OVH VPS (51.68.130.23) — Compute ML / VectorDB
    ├── ChromaDB (port 8000, always-on)
    ├── Sanofi   : ml-service (8001), Neo4j (7474/7687), llama-server Mistral 7B (8006, conteneur à la demande)
    ├── Savencia : ml-service (8002)
    ├── SG Assurances   : ml-service (8003), llama-server Qwen fine-tuné (8005, conteneur à la demande)
    ├── Embedding Service (8004) — partagé SG Assurances, Banque de France, Gestion Patrimoine, Top Offres, POC de veille
    ├── Banque de France : ml-service (8007) — classification, topic modeling, scoring EBA
    ├── Gestion Patrimoine : ml-service (8008, function calling ReAct), llama-server Qwen2.5-3B base (8009, conteneur à la demande)
    └── KYC pseudonymisation : ml-service (8010, CPU) — OCR, NER zero-shot, pseudonymisation, contrôle par re-OCR
    (Top Offres : aucun service dédié ; réutilise l'Embedding Service 8004 via l'orchestrateur — le worker tourne en local)
    (Immobilier : aucun service OVH hors ChromaDB ; pipeline local → BigQuery `immobilier`, lu par le backend avec un compte de service dédié)
```

---

## MVPs sectoriels

Chaque MVP suit le même pattern structurel : **pipeline ETL → ML Service OVH → Backend Scaleway → Frontend Next.js**, avec ses modèles enregistrés dans Vertex AI Model Registry (`europe-west9`) quand applicable.

### Sanofi — ✅ En production (Release 2)
*Cible : poste "Accelerator Data Scientist Paris H/F" (CDI, Digital R&D)*

**Release 1 :**
- Pipeline ETL : ClinicalTrials (391 essais), PubMed (100 publications), Google News + Press Releases → BigQuery + ChromaDB
- ML : KMeans clustering (11 clusters thérapeutiques, TF-IDF + embeddings hybrides), Bayesian GLM forecasting (Poisson + MAP BFGS + approximation de Laplace), Topic Modeling
- RAG multi-sources avec fallback multi-provider
- Frontend : 6 vues — Essais Cliniques, Publications R&D, Actualités, Press Releases, Ask AI, ML Insights

**Release 2 — Therapeutic Insight + Graph RAG :**
- Ingestion OpenTargets GraphQL (gènes / maladies / médicaments / essais) → graphe Neo4j local
- Profils de clusters (Mature / Émergent / Exploratoire / Actif) basés sur `bio_score_avg` × `approved_drug_rate`
- Fine-tuning Mistral 7B (QLoRA) sur corpus drug discovery — win-rate **46,7 %** vs modèle de base
- Endpoint Graph RAG dédié (Neo4j + LLM fine-tuné), intégré dans la vue clusters (~125–140s de réponse)
- Serving : llama.cpp, OVH port 8006 (`-c 2048`), conteneur `llama-sanofi` déclaré dans l'orchestrateur mais laissé arrêté (génération > 146 s en CPU)
- Modèle enregistré dans Vertex AI Model Registry (adaptateurs LoRA sur GCS, bucket `sanofi-models`)

### Savencia — ✅ En production
*Cible : Soredab, centre R&D agroalimentaire*

- Pipeline ETL Google News (2 flux RSS + Trafilatura) → BigQuery `savencia_veille` + ChromaDB
- ML : Topic Modeling LDA (5 topics cohérents en français), Computer Vision ViT (val_acc = 1.00 avec encoder dégelé + Grad-CAM heatmaps)
- Frontend : `/realisations/savencia` — Actualités, Ask AI RAG, Topics LDA, Détection maturité fromagère
- Deployed : OVH port 8002, réseau `savencia-ml-network`

### SG Assurances — ✅ En production
*Cible : secteur Banque/Assurance*

- Pipeline ETL → BigQuery `sg_assurance_veille` + ChromaDB (74 articles, embeddings 768 dim)
- 3 modèles ML entraînés et enregistrés dans Vertex AI Model Registry :
  - YOLO document detection — mAP50 = 0.51 (4 classes : contract, identity, amount, signature)
  - CamemBERT NER — F1 = 0.84 (5 entités : NUMERO_POLICE, NOM_ASSURE, MONTANT, DATE, ADRESSE)
  - QLoRA Qwen2.5-1.5B — win-rate = 29 % (r=32, lora_alpha=64, NEFTune noise_alpha=5)
- Serving : llama.cpp sur OVH port 8005 (Q4_K_M ~934 Mo, ~20 tok/sec CPU), conteneur `llama-sg` réveillé à la demande par l'orchestrateur
- ML Service OVH port 8003, Embedding Service port 8004 (partagé avec Banque de France et Gestion Patrimoine)

### Banque de France — ✅ En production
*Cible : offre Data Scientist Suptech (ACPR), en complément du MVP SG Assurances*

- Pipeline ETL veille RSS (2 flux) + décisions ACPR (découverte automatique du Recueil des sanctions, extraction PDF) → BigQuery `banque_de_france_veille` + ChromaDB (156-158 docs veille, 1924 chunks / 105 décisions ACPR)
- Classification multi-label des griefs de sanction : corps `sentence-camembert-base` fine-tuné + têtes k-NN one-vs-rest par catégorie (4 catégories), seuils dérivés du déséquilibre positif/négatif — modèle enregistré Vertex AI Model Registry (registre seul, inférence sur OVH)
- Scoring composite EBA : indicateur comparatif de robustesse financière (CET1 fully loaded / levier fully phased-in / NPL) des 6 grandes banques françaises vs moyenne UE simple, calcul déterministe (pas de ML), couverture 2022-2024
- RAG + Topic Modeling LDA restreints à la veille (décisions ACPR exclues, registres de langue trop différents)
- Frontend : `/realisations/banque-de-france` — Actualités, Ask AI, ML Insights (Topic Modeling / Scoring EBA / Classification avec démo interactive sur 82 décisions réelles)
- Backlog assumé : Webstat (fréquence des séries insuffisante), NER (chantier lourd pour un gain surtout méthodologique)

### Gestion Patrimoine — ✅ En production
*Copilote d'ingénierie patrimoniale — démonstration d'un pattern agentique RAG juridique avec anti-hallucination*

- Génération de profils clients synthétiques RGPD-safe via `profil_agent` (Mistral, fallback Gemini natif via LiteLLM, validation Pydantic stricte, 1 retry sur échec)
- Pipeline ETL Légifrance (API PISTE) → 213 articles du Code Général des Impôts, 761 chunks (chunking par marqueurs juridiques), BigQuery `referentiel_patrimoine` + ChromaDB
- `assistant_agent` : function calling **simulé par prompt (pattern ReAct)** — pas de function calling natif OpenAI-style, choix délibéré pour la robustesse sur un petit modèle local quantifié et la cohérence avec le pattern d'appel `llama-server` existant (SG/Sanofi)
- Anti-hallucination stricte : refus explicite si aucun article pertinent trouvé, citation obligatoire (numéro d'article + URL Légifrance) sur toute réponse
- Serving : llama.cpp, OVH port 8009, Qwen2.5-3B-Instruct **base** (non fine-tuné), `-c 4096`, conteneur `llama-gp` réveillé à la demande par l'orchestrateur (heartbeat envoyé par le service ML pendant les requêtes longues)
- ML Service OVH port 8008 (boucle ReAct + `search_referentiel`)
- Frontend dédié : flux séquentiel profil → chat, format de conversation propre (carte profil persistante + fil de discussion, articles cités en pastilles cliquables)
- **Statut** : en production — testé de bout en bout (génération profil → RAG → réponse citée, latence mesurée ~94s sur ce VPS), mergé dans `infra-scaleway-v1.1`

### Top Offres — ✅ En production
*Veille emploi personnelle : classement quotidien des offres collectées selon leur pertinence pour un profil — outil utilisé au quotidien*

- Cibles de postes dérivées de la table `experiences` par un LLM local (`gemma3:12b`), relues et validées à la main (8 cibles) ; la version des cibles entre dans la `version_scoring`
- Pipeline local (Windows, Docker, GPU) : sélection et dédoublonnage dbt, filtres durs marqués (stage, alternance, hors Île-de-France), enrichissement des entreprises (API Recherche d'entreprises, secteur par recherche web + LLM local), similarité par embeddings (service OVH partagé, port 8004), scoring par LLM local `gemma4:e4b` sur Ollama, **une offre par appel** (écart nul entre copies identiques contre 11,5 à 16 points en lots de 5 à 20)
- Porte de contrôle dbt avant fusion (tests sur le staging : un échec ne fusionne rien) ; marts `mart_top_du_jour` et `mart_stats` dans BigQuery `top_offres`
- Évaluation : rappel de 91,4 % à un seuil de 60 sur les offres déjà postulées ou enregistrées (lots de 1), benchmark de 5 modèles, run réel de 170 offres en 531 s
- Backend `/top-offres` : statistiques publiques ; Top du jour (filtre « Métier cible », pagination, offres expirées), Entreprises, décisions « intéressé / pas intéressé » (brouillon dans `job_offers` pré-rempli depuis l'API France Travail, contrôle de doublon, offres déjà dans `/jobs` masquées du top) et correction du type d'entreprise réservés au code d'accès
- Frontend : `/realisations/top-offres` — vue d'ensemble (graphiques), Top du jour, Entreprises (tableau triable, offres dépliables), Brouillons ; `/jobs` adapté au statut `brouillon` (brouillon vide complété à l'ouverture)
- Serving : aucun service dédié ; seul l'Embedding Service OVH (8004) est utilisé, via l'orchestrateur
- Backlog assumé : clôture de l'évaluation (objectif de rappel, garde-fou GPU, revue du prompt), Planificateur de tâches Windows, groupes par mot-clé, bonus de mots-clés, signal de récurrence

### Immobilier — ✅ En production (MVP non clos)
*Veille immobilière Paris (75) sur données ouvertes : repérer qu'un bien s'est amélioré (DPE refait) et situer son prix — support d'échange avec un agent immobilier indépendant*

- V1 (en production le 2026-10-20) : DPE ADEME (échantillon de 97 937 DPE chargé, 854 971 au total) et DVF Etalab 2021-2025 (145 128 ventes validées), pipeline Docker → BigQuery `immobilier`, agrégats, page avec carte des arrondissements et repères pédagogiques
- BDNB CSTB (en production le 2026-10-22) : 6 tables `bdnb_*` (1,12 Go), agrégats, onglet « Bâtiments (BDNB) », textes pédagogiques calculés ; DVF Etalab à jour (livraison 2026-10), ventes rattachées à un bâtiment à 97,8 %, vue « Analyse »
- Référentiel bailleur (2026-10-25 et 26) : vue « Loyers » (encadrement des loyers de Paris, ODbL, 148 034 ventes rattachées à un quartier sur 151 897, soit 97,5 %, cube `agg_loyers_ventes`) et « Assistant immobilier » : corpus de 385 chunks (Légifrance via PISTE : loi 89-462, décret 2002-120, CCH, CGI, lois de finances 2022-2026 ; BOFiP), recherche BM25 + `mistral-embed` + fusion RRF (20/20 au top 8 sur le jeu de 20 questions), réponse Gemini puis Mistral avec citation obligatoire, public avec limite de débit
- Géoplateforme et BDNB complémentaire (2026-10-27) : vue « Carte » (Plan IGN, cadastre, adresse, parcelle qui contient le point et zone d'urbanisme au clic, API Carto), rapport Géorisques au clic, 6 tables BDNB complémentaires (fichiers fonciers, BD Topo, copropriétés, risques, urbanisme, Sitadel) et cube « Ventes et bâti » (époque, taille de copropriété, inondation, patrimoine)
- Organisation de la page (2026-10-28, version en ligne) : sept entrées (Ventes, Diagnostics, Immeubles, Croisement, Exploration, Sources, Qualité) avec une période commune paramétrable depuis le 2025-05-01 ; tables `org_*` construites à côté de l'existant (cubes au mois, `org_dpe_ademe` : 218 309 DPE collectés depuis l'API ADEME, `org_sources` datées, 24 indicateurs `org_qualite`) ; tableaux bruts téléchargeables en CSV (50 000 lignes au plus, 23 colonnes BDNB complémentaires) ; anciens onglets masqués par une constante, code conservé
- Accès : agrégats publics (cellules de moins de 5 ventes masquées si verrouillé) ; tableaux bruts réservés au code d'accès, ouverts temporairement pour la démonstration
- Serving : aucun service OVH hors ChromaDB, pas de ML entraîné ; le backend lit BigQuery avec un compte de service dédié
- Constat honnête : les prix varient peu avec la classe DPE (F+G contre D : +1,1 % sur la période commune)
- Backlog assumé : pipeline DPE V1 complet, caractéristiques de la parcelle derrière le code d'accès, loyers v2 (époque d'après les fichiers fonciers), affichage mobile, 404 intermittents de Géorisques, phase 4 (fiche bien)
- Détail et lancement : `realisations/immobilier/README.md`

### KYC pseudonymisation — ✅ En production (POC)
*Pseudonymiser des formulaires KYC scannés sans données d'entraînement, avec une mesure honnête des fuites résiduelles*

- Chaîne CPU, sans entraînement : OCR RapidOCR (ONNX, détection v5 mobile + reconnaissance v6 small, 2,1 s par page) → détection GLiNER2-PII zero-shot (seuil 0,05) + règles avec validateurs (email, IBAN mod 97, NIR avec clé, téléphone, dates, code postal, NIF et pièce d'identité avec contexte) + règles de mise en page (clé de formulaire → valeur) → alignement sur les mots → aplat avec pseudonyme (`[NOM_1]`) → contrôle par re-OCR de l'image rendue
- Pseudonymes cohérents dans un dossier ; table de correspondance chiffrée AES-256-GCM liée au dossier, stockée à part ; purge des tables et des données dérivées ; aucune valeur en clair dans les réponses ni les journaux
- Jeux d'évaluation au format unique : ai4privacy-fr (1 500 phrases, 2 885 entités) et XFUND-fr (149 formulaires train, 50 val ; clés annotées par règles + LLM local + revue manuelle) ; taxonomie de 13 codes en 5 familles
- Niveau A (texte, ai4privacy-fr) : masquage **0,952** ; nom 0,931, date 0,982, adresse 0,949 (cible 0,90)
- Niveau B (image, XFUND-fr val, passage unique, 502 valeurs sensibles) : **fuite relue 3,4 % [2,1 – 5,4]** (cible < 5 % atteinte), fuite par couverture 6,2 %, **sur-masquage 18,4 %** (cible 15 % ratée) ; seconde passe guidée par le contrôle mesurée et écartée (aucune variante sans hausse du sur-masquage)
- Service FastAPI CPU, OVH port 8010, réveillé par l'orchestrateur : chargement 16,5 s, 2,5 Go de RAM, 5,8 s par page avec contrôle en local (≈ 8 à 25 s sur le VPS) ; jeton partagé avec le backend
- Backend `/kyc` : statut sans réveil, traitement d'un exemple, téléversement avec consentement explicite ; 5 traitements par 15 min et par IP ; rien n'est conservé (ni image ni table)
- Frontend : `/realisations/kyc-pseudonymisation` (noindex) — 8 exemples XFUND pré-calculés servis en statique, test en direct, méthode et limites
- Limites assumées : URL contenant un nom non masquée, termes techniques parfois pris pour des noms (sur-masquage), contrôle par re-OCR très bruité (plus de 90 % de fausses alertes)
- Détail et lancement : `realisations/kyc-pseudonymisation/README.md`

### POC de veille entreprise — ✅ En ligne (pages non listées, noindex)
*POC rapides, sans cahier des charges, sur le pattern SG Assurances : veille, Ask AI (RAG), topic modeling*

- **SQLI** (2026-11-09) : Google News (4 flux, FR et EN) + pages de sqli.com (actualités, cas clients, expertise Data & AI) → BigQuery `sqli_veille` + ChromaDB ; Ask AI avec dates « publié le » / « collecté le » ; LDA par langue (FR 4 topics, EN 3) libellé et résumé par LLM
- **Beelix** (2026-11-20) : signaux de prospection — offres data/IA du mart Top Offres rattachées au secteur de l'entreprise qui recrute par son code NAF (12 334 offres, 806 dans les 6 secteurs suivis, 170 comptes) ; vues Comptes / Concurrence / Besoins, Ask AI (5 491 morceaux indexés), actualités ; BigQuery `beelix_veille`
- **Wavestone** (2026-11-20, cas clients le 2026-11-26) : wavestone.com FR et EN (sitemaps, Trafilatura, mode incrémental) + presse ; Ask AI réservé au code d'accès ; LDA par langue avec nombre de thèmes choisi automatiquement (6 FR, 3 EN) ; 124 cas clients classés par LLM (secteur, type de mission, catégories tirées des données) ; onglet Recrutement (offres Wavestone du mart Top Offres, score réservé au code d'accès) ; BigQuery `wavestone_veille`
- Commun : embeddings du service OVH 8004, compte de service SG, datasets dans le Terraform SG ; topic modeling relancé à la main, JSON embarqué dans l'image backend
- Backlog assumé : limite de débit sur `/sqli/rag` et `/beelix/rag`

### Mirakl — 🔜 Prochain MVP
*E-commerce NLP/GenAI — analyse sentiment, détection d'anomalie prix, agent IA vendeur (BERT, PyTorch, LangChain + Mistral via LiteLLM)*

---

## Workflows clés

### Accès public / privé
```
Visiteur ──► /jobs (public) : offres sans statut, notes ni fiche ; pas d'Explorer ni de Companies
   │ bouton « Déverrouiller » (Header) → POST /backend/access/unlock { code }
   ▼
Backend : anti brute-force (5 essais, blocage 10 min, par cookie visiteur, compteur en base)
   │ code correct
   ▼
Jeton opaque (SHA-256 en base, clair seulement dans le cookie httpOnly) — 15 min glissantes,
prolongées à chaque requête protégée ; GET /access/status en lecture seule
   ▼
Gardes FastAPI : stricte (403) sur Explorer, Companies et routes d'écriture jobs ;
souple sur GET /jobs et /jobs/{id} (schéma public ou privé, `raw_data` réservé au privé)
```
Côté frontend : état global (`AccessProvider`), `PrivateSection` (option `reauth` : popup de code qui
conserve la saisie en modale), et tout 403 d'un appel API resynchronise l'état d'accès.

### Observatoire emploi (collecte → transformation → restitution)
```
Cloud Scheduler (7h / 12h / 1er-15 du mois)
        │
        ▼
Cloud Run Job "sync-ft-bigquery"
   ├── Collecte France Travail API
   └── Collecte Gmail OAuth (10 sources)
        │
        ▼
BigQuery emploi_marche.offres_brutes
        │
        │ déclenchement fire-and-forget si succès
        ▼
Cloud Run Job "dbt-emploi-marche"
   ├── dbt source freshness → fraîcheur de offres_brutes (signal : exécution en échec au-delà de 48 h, non bloquant)
   └── dbt build → staging (dédup) + intermediate (agrégats jour/entreprise/localisation), chaque
                   modèle testé avant ses descendants : un test KO saute la reconstruction en aval
                   (agrégats de la veille conservés). stg_offres reste une vue, non protégée.
        │
        ▼
Frontend /market (Q01–Q10 sur tables agrégées, Q11 direct sur offres_brutes)
```

### Wake-on-demand OVH (orchestrateur)
```
Utilisateur ouvre une page Réalisations
        │
        ▼
Backend appelle wake(service_key) → Orchestrateur OVH :8080
        │
        ▼
Orchestrateur démarre le container ML via SDK Docker
        │
        ▼
Backend poll /health du service jusqu'à 200 OK
        │
        ▼
Appel ML exécuté normalement, heartbeat envoyé
        │
        ▼
Timer 5 min armé, reset à chaque heartbeat
        │
        ▼
Inactivité 5 min → container stoppé automatiquement
```
Services concernés : ChromaDB (always-on), Sanofi ML, Neo4j, Savencia ML, SG ML, Embedding Service (partagé), Banque de France ML, Gestion Patrimoine ML, KYC ML, et les trois `llama-server` (`llama-sg`, `llama-sanofi`, `llama-gp`).

> Les `llama-server` tournent en **conteneurs à la demande** (`ovh/llama/`) dans le groupe `llama` de l'orchestrateur : 2 actifs au plus, jamais arrêtés pour libérer de la RAM, réveil refusé si le groupe est plein ou si la RAM manque (message affiché sur la page du MVP). VPS de 7,7 Go sans swap : ≈ 6,1 Go disponibles au repos depuis la bascule.

### CI/CD (déploiement application)
```
Push / merge sur infra-scaleway-v1.1
        ├── backend/**  → Deploy Backend  (build, push Registry, redeploy)
        ├── frontend/** → Deploy Frontend (build-args NEXT_PUBLIC_* et BACKEND_URL, redeploy)
        └── infra/**    → Terraform Infra (fmt, validate, plan ; apply sur push ou dispatch)
```
Infrastructure Scaleway et GCP gérées exclusivement via Terraform — aucune modification manuelle via console.

---

## Infrastructure

### Scaleway
| Ressource | Usage |
|---|---|
| Serverless Container | Backend FastAPI (`min_scale=1` : démarrage à froid lent ; `max_scale=2`) |
| Serverless Container | Frontend Next.js |
| PostgreSQL managé + pgvector | Données candidat, offres trackées, embeddings, sessions/messages MVPs sectoriels |
| Container Registry | Images Docker backend + frontend |
| Secret Manager | Secrets applicatifs, dont `ACCESS_CODE` et `KYC_JETON_SERVICE` |
| Terraform state | Bucket S3 `portfolio-tfstate` |

### GCP 
| Ressource | Usage |
|---|---|
| BigQuery `emploi_marche.offres_brutes` | Source de vérité des offres marché (partitionné `date_publication`, clustérisé `source, code_rome`) |
| BigQuery `stg_offres`, `int_offres_agg_*` | Couche de transformation dbt (staging + intermediate) |
| BigQuery `referentiel_patrimoine.articles_cgi` | Traçabilité des articles du CGI (Gestion Patrimoine) |
| Cloud Run Job `sync-ft-bigquery` | Pipeline de collecte France Travail + Gmail → BigQuery |
| Cloud Run Job `dbt-emploi-marche` | Transformation dbt déclenchée après chaque sync réussie |
| Cloud Scheduler × 3 | Sync 7h/12h quotidien + exploration ROME 1er/15 du mois |
| GCP Workflows | Orchestration Scheduler → Cloud Run Job |
| Vertex AI Model Registry (`europe-west9`) | Modèles fine-tunés (Mistral 7B Sanofi, YOLO/NER/Qwen SG Assurances, classification griefs Banque de France) |
| Secret Manager | Secrets pipeline GCP (`ft-client-id`, `ft-client-secret`, `gmail-token`, `gmail-credentials`) |
| Cloud Storage `portfolio-emploi-config` | Configuration ROME codes + liste entreprises exclues |
| Cloud Storage `sanofi-models` | Adaptateurs LoRA Sanofi |
| Cloud Storage `banque-de-france-models` | Corps d'embeddings + têtes k-NN classification griefs ACPR |
| BigQuery `banque_de_france_veille` | Veille + décisions ACPR (colonne `source` distingue les deux) |
| BigQuery `top_offres` | Cibles, cache des entreprises, scores et marts dbt du MVP Top Offres (compte de service `pipeline-top-offres`) |
| BigQuery `immobilier` | Tables brutes (`dpe_logements`, `dvf_mutations`), `bdnb_*`, loyers (`loyers_*`, `agg_loyers_ventes`), corpus de l'assistant (`referentiel_corpus`), tables `org_*` de la page actuelle, agrégats `agg_*` et métadonnées du MVP Immobilier (compte de service dédié) |
| BigQuery `sqli_veille`, `beelix_veille`, `wavestone_veille` | POC de veille entreprise (Terraform SG, compte de service SG) |
| Artifact Registry `europe-west9` | Images Docker Cloud Run Jobs |

### OVH VPS
| Service | Port | Rôle |
|---|---|---|
| Orchestrateur (FastAPI) | 8080 | Wake-on-demand, heartbeat, statut, health, groupe `llama` (2 actifs au plus) |
| ChromaDB | 8000 | Base vectorielle globale — always-on |
| Sanofi ML Service | 8001 | Clustering, forecasting, topic modeling, Graph RAG |
| Neo4j | 7474 / 7687 | Graphe Therapeutic Insight (Sanofi Release 2) |
| Savencia ML Service | 8002 | Topic modeling, inférence ViT |
| SG ML Service | 8003 | YOLO, NER, topic modeling |
| Embedding Service | 8004 | Embeddings pour RAG — partagé SG Assurances, Banque de France, Gestion Patrimoine, Top Offres, POC de veille |
| llama-server Qwen fine-tuné (SG) | 8005 | Serving Qwen2.5 fine-tuné QLoRA (`-c 1024`), conteneur `llama-sg` à la demande |
| llama-server Mistral (Sanofi) | 8006 | Serving Mistral 7B fine-tuné (`-c 2048`), conteneur `llama-sanofi` à la demande (laissé arrêté) |
| Banque de France ML Service | 8007 | Classification griefs, topic modeling, scoring EBA |
| Gestion Patrimoine ML Service | 8008 | Boucle ReAct, function calling simulé, `search_referentiel` |
| llama-server Qwen2.5-3B base (Gestion Patrimoine) | 8009 | Serving Qwen2.5-3B-Instruct **non fine-tuné** (`-c 4096`), conteneur `llama-gp` à la demande |
| KYC ML Service | 8010 | OCR RapidOCR, détection GLiNER2-PII + règles, pseudonymisation, contrôle par re-OCR (CPU, jeton `X-Kyc-Jeton`) |

Toute l'infra est versionnée en **Terraform IaC**, déployée via **GitHub Actions** sur la branche `infra-scaleway-v1.1`.

---

## Stack technique

| Couche | Technologies |
|---|---|
| Frontend | Next.js App Router, TypeScript, Tailwind CSS, shadcn/ui, Recharts, TipTap, ReactMarkdown, Leaflet (`react-leaflet`) |
| Backend | FastAPI, Python, SQLAlchemy (async), asyncpg, Pydantic |
| Pipeline IA | CrewAI, LangChain LCEL, LiteLLM |
| LLMs | OpenAI (agents `job_crew`, Parser sur `gpt-6-luna`), Mistral (small, medium, magistral-small + Mistral 7B fine-tuné), Gemini 2.5 Flash (GCP), Groq (`gpt-oss-20b`), Qwen2.5 fine-tuné (SG), Qwen2.5-3B base (Gestion Patrimoine), Gemma (Ollama local : `gemma4:e4b`, `gemma3:12b`) |
| Embeddings / Rerank | VoyageAI `voyage-3`, `rerank-2` ; `paraphrase-multilingual-mpnet-base-v2` (RAG sectoriels) ; `mistral-embed` (assistant immobilier) |
| ML sectoriel | KMeans, Bayesian GLM (MAP + Laplace), LDA, ViT, YOLO, CamemBERT NER, QLoRA, CamemBERT + k-NN (classification multi-label) |
| Documents et données personnelles | RapidOCR (ONNX, CPU), GLiNER2-PII (NER zero-shot), règles avec validateurs, AES-256-GCM (table de correspondance) |
| Bases de données | PostgreSQL + pgvector (Scaleway), BigQuery (GCP), Neo4j (OVH), ChromaDB (OVH) |
| Transformation data | dbt-core + dbt-bigquery |
| Données géographiques | Géoplateforme IGN (WMTS, géocodage), API Carto (cadastre, urbanisme), Géorisques |
| Recherche web | DuckDuckGo (`backend="html"`), Brave Search API |
| Matching ROME | ROMEO v2 API |
| Monitoring | LangSmith (projet `portfolio-rag` — traces CrewAI + company_crew) |
| Contrôle d'accès | Jeton serveur httpOnly (SHA-256), anti brute-force PostgreSQL, proxy Next.js (`rewrites`) |
| Infra as Code | Terraform (Scaleway `infra/`, GCP `gcp/infra/`, `gcp/dbt_transformation/infra/`, OVH orchestrateur) |
| CI/CD | GitHub Actions + Docker |

---

## Pages de la plateforme

| Route | Description |
|---|---|
| `/` | Landing page |
| `/cv` | CV statique rendu depuis PostgreSQL |
| `/cv/edit` | Interface CRUD expériences |
| `/chat` | Chatbot RAG interactif |
| `/jobs` | Offres (public) ; statut, filtres de suivi et actions (🔒 privé) |
| `/jobs/[id]` | Détail offre (public) ; fiche enrichie, notes, recalcul max 3, fiche entreprise (🔒 privé) |
| `/companies/[id]` | 🔒 Fiche entreprise enrichie pour préparation entretien |
| `/explore` | 🔒 Exploration des offres BigQuery avec filtres |
| `/market` | Observatoire marché emploi — catalogue Q01–Q11 (dbt) |
| `/realisations` | Vue d'ensemble des MVPs sectoriels |
| `/realisations/sanofi` | MVP Sanofi — Essais Cliniques, PubMed, Actualités, Press Releases, Ask AI, ML Insights, Graph RAG |
| `/realisations/savencia` | MVP Savencia — Actualités, Ask AI, Topics LDA, Détection maturité fromagère |
| `/realisations/sg/sg-assurances` | MVP SG Assurances — Actualités, RAG, YOLO/NER (Document), Qwen |
| `/realisations/banque-de-france` | MVP Banque de France — Actualités, Ask AI, ML Insights (Topic Modeling, Scoring EBA, Classification) |
| `/realisations/gestion-patrimoine` | MVP Gestion Patrimoine — génération de profil, assistant RAG juridique avec citation |
| `/realisations/top-offres` | MVP Top Offres — vue d'ensemble (public : tuiles et graphiques) ; 🔒 Top du jour (décisions, brouillons), Entreprises (tableau triable), Brouillons |
| `/realisations/immobilier` | MVP Immobilier (Paris 75, noindex) — Ventes, Diagnostics, Immeubles (analyses + 🔒 tableaux bruts), Croisement, Exploration (carte IGN et Géorisques, loyers, assistant immobilier), Sources, Qualité ; période commune paramétrable |
| `/realisations/kyc-pseudonymisation` | POC KYC pseudonymisation (noindex) — exemples pré-calculés, test en direct avec consentement, méthode et limites |
| `/realisations/sqli` | POC SQLI (non listé, noindex) — Actualités, Ask AI, Topic Modeling |
| `/realisations/beelix` | POC Beelix (non listé, noindex) — Comptes qui recrutent, Concurrence, Besoins, Ask AI, Actualités |
| `/realisations/wavestone` | POC Wavestone (non listé, noindex) — 🔒 Ask AI, Actualités, Thèmes, Cas clients, Recrutement (🔒 score) |

---

## Pipeline Gmail alerts

10 sources parsées automatiquement via alertes email :

| Source | Adresse expéditeur |
|---|---|
| France Travail | `nepasrepondre@offre.francetravail.fr` |
| LinkedIn | `jobalerts-noreply@linkedin.com` |
| APEC | `offres@diffusion.apec.fr` |
| Hellowork | `notification@emails.hellowork.com` |
| Talent.com | `no-reply@alerts.talent.com` |
| Jobijoba | `contact@jobijoba.com` |
| Free-Work | `alerts@welcometothejungle.com` |
| WTTJ | — |
| Indeed | `donotreply-jobalert@indeed.com` |
| JobLeads | `mailer@jobleads.com` |
| Meteojob | `ne-pas-repondre@meteojob.com` |

> ⚠️ Token OAuth Gmail à régénérer manuellement tous les 7 jours (app en mode Test).
> Voir `backend/scripts/README_gmail_token.md` pour la procédure.

---

## Prérequis

- Docker et Docker Compose (`docker-compose` v1 syntax requis côté OVH — bug connu `KeyError: 'ContainerConfig'` sur recréation, voir Roadmap)
- Node.js v18+
- Python 3.11+
- Comptes : Scaleway, GCP, VoyageAI, OpenAI, Mistral, Gemini, Groq, LangSmith
- Voir section Variables d'environnement

---

## Installation et lancement

### Application (backend + frontend) — Avec Docker *(recommandé)*

```bash
git clone https://github.com/iandry357/presentation-portefolio.git
cd presentation-portefolio
git checkout infra-scaleway-v1.1
```

Créer les fichiers `.env` (voir section suivante), puis :

```bash
# Backend
cd backend
docker compose up --build

# Frontend (autre terminal)
cd frontend
docker build -t portfolio-frontend .
docker run -p 3000:3000 --env-file .env portfolio-frontend
```

### Application — Sans Docker

```bash
# Backend
cd backend
python -m venv .venv
.venv\Scripts\activate  # Windows
pip install -r requirements.txt
uvicorn app.main:app --reload

# Frontend
cd frontend
npm install
npm run dev
```

### Couche dbt (Observatoire Emploi) — en local

```bash
cd gcp/dbt_transformation
python -m venv venv-dbt
venv-dbt\Scripts\activate
pip install -r requirements.txt
gcloud auth application-default login

dbt debug                  # vérifier la connexion BigQuery (target dev)
dbt run                    # construire tous les modèles
dbt test                   # lancer les tests qualité
dbt source freshness       # vérifier la fraîcheur de offres_brutes
```

### Orchestrateur OVH (wake-on-demand)

```bash
cd ovh
docker-compose up -d
# API disponible sur le port 8080 : /wake, /heartbeat, /status, /health
```

Les `llama-server` sont déclarés dans `ovh/llama/docker-compose.yml` et démarrés par l'orchestrateur (entrées `llama-*` de `ovh/orchestrator/registry.yaml`), jamais à la main.

### Pipeline ETL Gestion Patrimoine (ponctuel, one-shot)

```bash
cd realisations/gestion-patrimoine/pipeline
docker-compose run --rm pipeline
```

### Top Offres (worker local)

Prérequis : Docker Desktop, Ollama (`gemma4:e4b`), GPU. Détail : `realisations/top-offres/README.md`.

```bash
cd realisations/top-offres/pipeline
docker-compose build pipeline
docker-compose run --rm pipeline pipeline/orchestrator.py run --auto
```

### Immobilier (pipeline Docker + chargement BDNB local)

Détail et prérequis : `realisations/immobilier/README.md`.

```bash
cd realisations/immobilier/pipeline
docker-compose run --rm pipeline python pipeline/orchestrator.py --source dvf
```

### KYC pseudonymisation (service ML en local)

Prérequis : `.env` à la racine du MVP (`KYC_CLE_TABLE`, `KYC_JETON_SERVICE`), modèles dans `data/modeles/` (RapidOCR + cache Hugging Face). Détail, évaluation et exemples : `realisations/kyc-pseudonymisation/README.md`.

```bash
cd realisations/kyc-pseudonymisation
docker compose -f ml/docker-compose.yml up --build
# Service sur le port 8010 : /health, /pseudonymiser, /exemples (jeton X-Kyc-Jeton)
```

---

## Variables d'environnement

### Backend — `backend/.env`

```env
# Base de données
DATABASE_URL=postgresql+asyncpg://user:password@host:5432/dbname

# Sécurité
SECRET_KEY=your_secret_key

# Accès privé (code unique ; pas de valeur par défaut)
ACCESS_CODE=

# France Travail API
FRANCE_TRAVAIL_CLIENT_ID=
FRANCE_TRAVAIL_CLIENT_SECRET=

# LLM
OPENAI_API_KEY=
MISTRAL_API_KEY=
GEMINI_API_KEY=
GROQ_API_KEY=

# Embeddings & Reranking
VOYAGE_API_KEY=

# ROME prediction
ROMEO_API_KEY=

# GCP (un compte de service par MVP)
GCP_SERVICE_ACCOUNT_JSON=
GCP_SERVICE_ACCOUNT_JSON_SANOFI=
GCP_SERVICE_ACCOUNT_JSON_SAVENCIA=
GCP_SERVICE_ACCOUNT_JSON_SG=
GCP_SERVICE_ACCOUNT_JSON_BANQUE=
GCP_SERVICE_ACCOUNT_JSON_TOP_OFFRES=
GCP_SERVICE_ACCOUNT_JSON_IMMOBILIER=

# ChromaDB (OVH)
CHROMA_HOST=
CHROMA_PORT=8000
CHROMA_USER=
CHROMA_PASSWORD=

# Orchestrateur et services OVH
OVH_ML_HOST=
OVH_ORCHESTRATOR_PORT=8080

# KYC pseudonymisation (jeton partagé avec le service ML, port 8010 par défaut)
KYC_JETON_SERVICE=
OVH_ML_PORT_KYC=8010

# Monitoring
LANGSMITH_API_KEY=
LANGCHAIN_TRACING_V2=true
LANGSMITH_PROJECT=portfolio-rag
```

### Frontend — `frontend/.env.local`

```env
NEXT_PUBLIC_API_URL=http://localhost:8000
NEXT_PUBLIC_FT_BASE_URL=https://candidat.francetravail.fr/offres/recherche/detail
# Cible du proxy /backend (lue au build ; défaut http://localhost:8000)
BACKEND_URL=http://localhost:8000
```

### Gestion Patrimoine — `realisations/gestion-patrimoine/.env` (OVH, hors dépôt)

```env
CHROMA_HOST=
CHROMA_PORT=8000
CHROMA_USER=
CHROMA_PASSWORD=
EMBEDDING_SERVICE_URL=http://<gateway_gestion-patrimoine-ml-network>:8004
OVH_ORCHESTRATOR_URL=http://<gateway_gestion-patrimoine-ml-network>:8080
LLAMA_SERVER_URL=http://<gateway_gestion-patrimoine-ml-network>:8009/v1/chat/completions
```

### KYC pseudonymisation — `realisations/kyc-pseudonymisation/.env` (hors dépôt, modèle `.env.example`)

```env
KYC_CLE_TABLE=          # clé AES-256-GCM des tables de correspondance
KYC_JETON_SERVICE=      # même valeur que dans le backend
```

### dbt — `gcp/dbt_transformation/profiles.yml`

Valeurs de connexion (projet, dataset, SA à impersonner) mises en dur — dbt ne lit pas automatiquement de `.env`. Deux targets : `dev` (ADC + impersonation SA `pipeline-dbt` en local) et `prod` (SA natif attaché au Cloud Run Job).

---

## Déploiement

Entièrement automatisé via **GitHub Actions** sur push de la branche `infra-scaleway-v1.1` :

1. Build images Docker backend + frontend
2. Push sur Scaleway Container Registry
3. Déploiement Serverless Containers Scaleway

Les Cloud Run Jobs (`sync-ft-bigquery`, `dbt-emploi-marche`) se redéploient manuellement via `gcloud run jobs update` après changement d'image (voir procédures dans `gcp/sync_job/` et `gcp/dbt_transformation/`).

L'infrastructure Scaleway est gérée via **Terraform** (`infra/`). L'infrastructure GCP est gérée via **Terraform** (`gcp/infra/`, `gcp/dbt_transformation/infra/`). Aucune modification manuelle via console.

**Nouvelle variable d'infra** : la valeur va dans `infra/terraform.tfvars` (ignoré par git) et dans le secret GitHub `TF_VARS_FILE`, puis `terraform apply` **avant** de fusionner le code qui la lit (le backend plante au démarrage sans `ACCESS_CODE`). Le workflow Terraform tourne en `-input=false` et contrôle les noms du tfvars : une variable absente fait échouer le plan au lieu de le bloquer en attente de saisie. `BACKEND_URL` est un build-arg du frontend (`Dockerfile`, `deploy-frontend.yml`), figé au `next build`.

**Services OVH** : pas de CI/CD ; mise à jour par `git pull` (sparse-checkout) ou `scp` sur le serveur, puis reconstruction de l'image et recréation du conteneur (`docker stop` seul relance l'ancienne image).

**Gestion Patrimoine** : développé sur la branche `feature/gestion-patrimoine-mvp`, mergé dans `infra-scaleway-v1.1` et déployé par le CI/CD comme les autres MVPs. Procédure de lancement OVH : `realisations/gestion-patrimoine/Guide_Lancement_Gestion_Patrimoine.md`.

---

## Structure du projet

```
presentation-portefolio/
├── backend/
│   ├── app/
│   │   ├── core/                  # Config, base de données, sécurité (access_control.py, time_utils.py), llm_client.py
│   │   ├── models/                # Modèles SQLAlchemy
│   │   ├── routers/                # Endpoints FastAPI (jobs, cv, explore, market, feedback, chat, company, access...)
│   │   ├── schemas/                # Schémas Pydantic
│   │   └── services/
│   │       ├── job_crew/           # Agents CrewAI (Parser, Analyste, Rédacteur)
│   │       ├── company_crew/       # Agents fiche entreprise (LangChain LCEL)
│   │       ├── gmail_alerts/       # Parsing alertes email
│   │       ├── orchestrator_client.py  # Wake + heartbeat vers l'orchestrateur OVH
│   │       ├── immobilier_*.py     # Lectures BigQuery, cubes org, tableaux bruts, recherche et assistant, Géoplateforme
│   │       ├── market_queries.py
│   │       ├── excluded_companies.py
│   │       └── bigquery_client.py
│   ├── routers/
│   │   ├── sanofi/                 # router, ml.py, rag.py, schemas.py
│   │   ├── savencia/                # router, ml.py, rag.py, schemas.py
│   │   ├── sg/sg_assurances/        # router, ml.py, rag.py, schemas.py
│   │   ├── banque_de_france/        # router, ml.py, rag.py, schemas.py
│   │   ├── gestion_patrimoine/      # router.py, schemas.py, profil_agent.py (copie — exécution directe backend)
│   │   ├── top_offres/              # router.py, schemas.py (lectures BigQuery via services/top_offres_bigquery.py)
│   │   ├── immobilier/              # router.py, bdnb_router.py, org_router.py, bati_router.py, point_router.py,
│   │   │                            # georisques_router.py, assistant_router.py + schémas
│   │   ├── kyc_pseudonymisation/    # router.py (/kyc, limite par IP), ml.py (client du service, jeton), schemas.py
│   │   └── sqli/, beelix/, wavestone/   # POC de veille : router, rag.py, schemas.py (+ data/ JSON de topic modeling)
│   ├── migrations/sql/              # Scripts SQL (001 → 022)
│   ├── scheduler/                   # job_pipeline.py
│   ├── scripts/                     # Scripts utilitaires manuels
│   └── Dockerfile
├── gcp/
│   ├── sync_job/                    # Cloud Run Job (France Travail + Gmail → BigQuery)
│   │   ├── sources/
│   │   │   ├── france_travail.py
│   │   │   └── gmail_alerts/        # 10 parseurs sources
│   │   ├── main.py                  # inclut _trigger_dbt_job (fire-and-forget)
│   │   └── Dockerfile
│   ├── dbt_transformation/          # Cloud Run Job — couche dbt Observatoire Emploi
│   │   ├── models/
│   │   │   ├── staging/             # stg_offres (dédup id_unique)
│   │   │   ├── intermediate/        # int_offres_agg_jour / entreprise / localisation
│   │   │   └── marts/               # vide pour l'instant
│   │   ├── profiles.yml
│   │   ├── entrypoint.sh
│   │   ├── Dockerfile
│   │   └── infra/                   # Terraform SA pipeline-dbt + IAM
│   ├── immobilier/infra/            # Terraform dédié (dataset immobilier, comptes de service)
│   └── infra/                       # Terraform GCP (sync job, scheduler, secrets)
├── ovh/
│   ├── orchestrator/                # Orchestrateur wake-on-demand
│   │   ├── registry.yaml            # déclaration des services et du groupe llama (inclut kyc-ml, port 8010)
│   │   ├── docker_client.py
│   │   ├── resource_manager.py
│   │   ├── timer_manager.py
│   │   └── main.py                  # API FastAPI /wake /heartbeat /status /health
│   ├── llama/                       # Dockerfile + docker-compose.yml des llama-server (llama-sg, llama-sanofi, llama-gp)
│   └── docker-compose.yml
├── realisations/
│   ├── sanofi/
│   │   ├── ml/                      # graph_rag.py, neo4j_ingestion.py, pipeline_orchestrator.py
│   │   └── training/                 # finetune.py, export_gguf.py, evaluate.py, register_model.py
│   ├── savencia/
│   │   ├── pipeline/                 # ETL Google News + Trafilatura
│   │   └── scripts/                  # check_data.py, inspect_chromadb.py, reset_chromadb.py
│   ├── sg/sg-assurances/
│   │   ├── ml/, embedding-service/, serving/, training/
│   │   └── scripts/
│   ├── banque-de-france/
│   │   ├── pipeline/                 # ETL veille RSS + décisions ACPR
│   │   ├── ml/                       # classification_inference.py, eba_service.py, topic_modeling.py
│   │   ├── training/                 # classification/, eba/, ner/ (backlog), webstat/ (backlog)
│   │   └── scripts/                  # check_data.py, inspect_chromadb.py
│   ├── gestion-patrimoine/
│   │   ├── pipeline/                 # ETL Légifrance (API PISTE) — collectors/loaders/transformation/validators
│   │   ├── agents/                   # profil_agent.py, assistant_agent.py, tools.py (function calling ReAct)
│   │   ├── ml/                       # main.py (FastAPI /chat), config.py, Dockerfile, docker-compose.yml
│   │   └── scripts/                  # check_data.py
│   ├── top-offres/
│   │   ├── pipeline/                 # Worker local : collectors, transformation, validators, loaders, orchestrator.py
│   │   ├── agents/                   # cibles_agent.py, scoring_agent.py, secteur_agent.py, prompts/
│   │   ├── dbt/                      # Projet dbt dédié : int_offres_a_scorer, offres_scores, mart_top_du_jour, mart_stats
│   │   └── scripts/                  # run_quotidien.bat, test_rappel.py, benchmark.py
│   ├── immobilier/
│   │   ├── pipeline/                 # V1 DPE ADEME + DVF Etalab (Docker) ; bdnb/, bdnb_complement/, loyers/,
│   │   │                             # referentiel/ (corpus de l'assistant), organisation/ (tables org_*), dpe_ademe/
│   │   └── scripts/                  # check_sources.py, convert_bdnb_parquet.py, explore_*.py, evaluer_recherche.py, evaluer_assistant.py
│   ├── kyc-pseudonymisation/
│   │   ├── pipeline/                 # Jeux d'évaluation : collectors (XFUND, ai4privacy), transformation, validators, annotations/
│   │   ├── ml/                       # Service FastAPI CPU (port 8010) : ocr/, detection/, fusion/, alignement/, rendu/,
│   │   │                             # pseudonymisation/, controle/, taxonomie/, tests/ (203 tests)
│   │   ├── scripts/                  # Bancs niveau A et B, annotation, preparer_exemples.py, purger_donnees.py, lire_table.py
│   │   └── benchmarks/               # Synthèses versionnées par étape (K0 à K4d)
│   └── sqli/, beelix/, wavestone/    # POC de veille : pipeline/ (+ ml/ topic modeling pour SQLI et Wavestone, exploration/)
├── infra/                            # Terraform Scaleway
└── frontend/
    ├── app/
    │   ├── cv/, chat/, jobs/, companies/, explore/, market/
    │   └── realisations/
    │       ├── sanofi/
    │       ├── savencia/
    │       ├── sg/sg-assurances/
    │       ├── banque-de-france/
    │       ├── gestion-patrimoine/
    │       ├── top-offres/             # page.tsx, layout.tsx
    │       ├── immobilier/             # page.tsx (organisation en sept entrées ; anciens onglets masqués)
    │       ├── kyc-pseudonymisation/   # page.tsx, layout.tsx (noindex)
    │       └── sqli/, beelix/, wavestone/   # POC non listés (layout noindex)
    ├── components/
    │   ├── sanofi/ml/, savencia/ml/, sg/sg-assurances/ml/, banque-de-france/ml/
    │   ├── gestion-patrimoine/       # ProfilGenerator.tsx, ChatAssistant.tsx
    │   ├── top-offres/               # TopSidebar, OverviewView, TopCharts, TopDuJourView, EntreprisesView, BrouillonsView...
    │   ├── immobilier/               # V1 ; bdnb/ (Loyers, Assistant, Carte, Analyse) ; org/ (page actuelle)
    │   ├── kyc-pseudonymisation/     # KycSidebar, ExemplesView, DirectView, MethodeView, ResultatPanel
    │   ├── sqli/, beelix/, wavestone/
    │   ├── AccessProvider.tsx, AccessCodeForm.tsx, PrivateSection.tsx   # accès public / privé
    │   └── ui/                       # shadcn/ui
    ├── public/kyc-pseudonymisation/exemples/   # exemples KYC pré-calculés (images + JSON)
    ├── lib/                          # api.ts (helper request, ApiError), access.ts, topOffres.ts, sanofiApi.ts, savenciaApi.ts, sgApi.ts, banqueApi.ts, gestionPatrimoineApi.ts, immobilier*Api.ts, kycApi.ts, sqli/beelix/wavestoneApi.ts
    └── Dockerfile
```

---

## Roadmap

### Court terme
- OVH : finir la bascule des `llama-server` en conteneurs (retirer les unités systemd SG et Gestion Patrimoine, encore activées comme filet) ; mettre à jour le serveur par `git pull` après la fusion de KYC (nettoyage des copies `scp`)
- KYC pseudonymisation : TLS sur le service (port 8010), puis retrait du noindex
- Mettre à jour `docker-compose` sur OVH (bug `KeyError: 'ContainerConfig'`, incompatibilité avec le moteur Docker actuel — impacte potentiellement tous les MVPs, contourné ponctuellement par `docker rm -f` + `DOCKER_BUILDKIT=0`)
- Toujours isoler le nom de projet Docker Compose (`-p <nom>`) sur OVH — plusieurs dossiers `ml/` homonymes entre MVPs créent une confusion de nommage de conteneurs
- Finaliser le backlog Release 2 Sanofi (règle iptables persistante, streaming Graph RAG, LangSmith sur Graph RAG)
- Replis des modèles LLM pour les agents de `job_crew` et `company_crew` (un modèle peut être arrêté par son fournisseur) et log d'erreur qui nomme l'agent et le modèle
- MVP Mirakl — E-commerce NLP/GenAI
- Banque de France : Webstat (détection d'anomalies, série à fréquence adaptée à trouver) et NER (établissement, base légale) sur les décisions ACPR
- Top Offres : clôturer l'évaluation (objectif de rappel, garde-fou si le modèle tourne sur CPU, revue du prompt de scoring), Planificateur de tâches Windows pour le run quotidien, recouvrement des 30 jours en tranches, groupes d'offres par mot-clé, bonus de mots-clés, signal de récurrence ; descriptions complètes des offres (pilote de couverture en cours)
- Immobilier : pipeline DPE complet (854 971 diagnostics, la V1 affiche un échantillon), code d'accès des tableaux bruts, caractéristiques de la parcelle, puis phase 4 (fiche bien)
- POC de veille : limite de débit sur `/sqli/rag` et `/beelix/rag`

### Moyen terme
- Automatisation Cloud Run Jobs pour les MVPs (refresh périodique des pipelines ML)
- Pipeline de scraping qualifié complet des offres partenaires (BM25 → filtre LLM local → scraping)
- `NEXT_PUBLIC_ENV` pour conditionner `isDev` en prod
- Migrer les familles restantes de `lib/api.ts` (CV, access, feedback, session, chat) vers le helper `request`
- Aligner la garde du CV (`X-CV-Edit-Code`) sur le jeton d'accès ; éventuelle migration de la session du chat
- Domaine custom Scaleway
- Investiguer la cause du timeout `embedding-service` observé au premier wake à froid (Gestion Patrimoine) — `WAKE_TIMEOUT_SEC` potentiellement trop court

### Long terme
- Multi-utilisateur onboarding (upload CV PDF + extraction LLM)
- LangGraph pour orchestration du scraping
- Pattern multi-secteurs réplicable (autres comptes cibles)

---

## Ce qui différencie ce projet

- **Construit seul**, de bout en bout : data engineering, ML training, MLOps, DevOps, frontend
- **En production réelle** : chaque composant est containerisé, déployé, monitoré — pas des notebooks
- **Piloté par un objectif métier concret** : décrocher un CDI Data Scientist à Paris
- **Architecture scalable** : pattern IaC Terraform + GitHub Actions reproductible à chaque nouveau secteur
- **Décisions pragmatiques assumées** : seuils MVP acceptés (mAP50=0.51, F1=0.84), coût OVH CPU préféré à Vertex AI T4 permanent, on-demand plutôt que toujours-allumé, function calling simulé par prompt plutôt que natif quand la robustesse prime sur l'élégance
- **Mesure honnête** : cibles ratées affichées comme telles (sur-masquage KYC 18,4 % pour une cible de 15 %), cas limites gardés dans les démos

---

## Licence

Projet personnel — tous droits réservés.
