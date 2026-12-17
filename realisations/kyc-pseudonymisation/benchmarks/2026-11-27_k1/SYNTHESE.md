# K1 — Préparation des jeux d'évaluation (2026-11-27)

POC KYC pseudonymisation. Rapport brut : `k1_preparation.md` / `.json` (même dossier).
Code : `pipeline/` (image Docker `kyc-pipeline`, sans torch), `scripts/aide_annotation_xfund.py`, `scripts/annoter_llm.py`.
Taxonomie : `ml/taxonomie/taxonomie_v1.yaml`. Annotations versionnées : `pipeline/annotations/`.

## Format d'annotation unique

Un JSONL par jeu et split (`data/annotations/`, non versionné) :
`id · jeu · split · version_taxonomie · texte · entites[] (debut, fin, texte, code, famille, statut, origine)`,
plus pour XFUND `image · ecriture · mots[] (texte, boîte, id_champ, span)` et, par entité, `id_champ · id_cle_liee · ecriture`.
Le texte XFUND est reconstruit depuis les mots (alignement exact span ↔ boîte). Contrôle de format : **0 erreur** sur les trois fichiers.

## Taxonomie v1

13 codes en 5 familles : nom (`NOM`, `PRENOM`), date (`DATE_NAISSANCE`), adresse (`ADRESSE`, `CODE_POSTAL`, `VILLE`, `LIEU_NAISSANCE`),
contact (`TELEPHONE`, `EMAIL`), identifiant (`IBAN`, `NIR`, `NUM_PIECE_ID`, `NUM_FISCAL`).
`NUM_FISCAL` ajouté au cahier (NIF de l'auto-certification CRS/FATCA des KYC bancaires).
Statuts XFUND : `sensible` (code obligatoire), `non_sensible` (masquer = sur-masquage), `neutre` (quasi-identifiant hors taxonomie : ni fuite ni sur-masquage).

## Correspondance ai4privacy → taxonomie

GIVENNAME → PRENOM, SURNAME → NOM, STREET + BUILDINGNUM → ADRESSE (113 fusions de spans contigus), ZIPCODE → CODE_POSTAL, CITY → VILLE,
TELEPHONENUM → TELEPHONE, EMAIL → EMAIL, DATE → DATE_NAISSANCE (évaluation à la famille « date », ai4privacy ne distingue pas la naissance),
IDCARDNUM / PASSPORTNUM / DRIVERLICENSENUM → NUM_PIECE_ID, SOCIALNUM → NIR (formats non français : GLiNER seul), TAXNUM → NUM_FISCAL.
Ignorées : TIME, TITLE, AGE, SEX, GENDER, CREDITCARDNUMBER (non évalué). Spans incohérents : 0.

## Annotation des clés XFUND (1 665 clés distinctes, train + val)

| Étape | Clés | Méthode |
|---|---|---|
| Règles par mots-clés | 451 proposées | `aide_annotation_xfund.py` |
| LLM local (annotateur indépendant du système évalué) | 1 665 | Gemma 4 26B A4B QAT (LM Studio, température 0, sans raisonnement, lots de 20, clé + 2 exemples de valeurs), 2,0 s/clé, ≈ 55 min |
| Accord règle / LLM | 340 | accepté |
| LLM seul, confiance haute | 1 053 | accepté |
| Désaccord ou doute, revue manuelle | 272 (dont 4 corrections de l'échantillon) | `revue_cles_v1.csv`, motif par ligne |

Conventions de la revue : clés composites date + lieu → `DATE_NAISSANCE`, CP + ville → `CODE_POSTAL`, nom + prénom → `NOM` ;
nom d'une personne physique dans un rôle (médecin, contact d'urgence, responsable) → `NOM` ; coordonnées d'une organisation → `non_sensible`,
coordonnées professionnelles de la personne → sensibles ; signatures, lieu de signature, santé, religion → `neutre` ;
n° national belge, AVS, SSN → `NIR` ; n° de compte / folio → `IBAN` ; NEPH → `NUM_PIECE_ID`.

**Choix de l'annotateur, mesuré sur le premier lot (20 clés)** : Gemma 4 26B : 0 erreur nette ; Qwen3.5 9B (tient en VRAM) : 4 erreurs
(signature → NOM, téléphone → EMAIL, email → non sensible, pays → non sensible), même vitesse (2,2 s/clé). Gemma retenu.

**Contrôle d'un échantillon de clés acceptées sans revue (30, graine 42)** : 26/30 exactes (87 %) ; 28/30 sur la frontière sensible / non sensible ;
**1/30 aurait masqué une fuite** (« Docteur (ou Monsieur) » classé neutre). Les 4 erreurs sont corrigées. Incertitude résiduelle estimée :
≈ 3 % des clés acceptées automatiquement pourraient sous-estimer la fuite.

## Écriture des formulaires (split val)

Gemma (image, 1 600 px) : 48 formulaires tagués en confiance haute, 2 « mixte » revus à l'œil → manuscrits (seul le texte pré-imprimé est tapé).
Résultat : 34 manuscrits, 16 imprimés, aucun mixte.

## Effectifs

| Jeu | Documents | Valeurs | Sensibles | Non sensibles | Neutres | Exclues (cases, ponctuation) |
|---|---|---|---|---|---|---|
| ai4privacy-fr (niveau A) | 1 500 | 2 885 entités | 2 885 | — | — | — |
| XFUND train (réglage) | 149 | 3 330 | 1 298 | 1 493 | 538 | 97 |
| **XFUND val (niveau B)** | **50** | **1 242** | **501** | **547** | **193** | **39** |

Sensibles par famille :

| Famille | ai4privacy-fr | XFUND train | XFUND val |
|---|---|---|---|
| nom | 1 472 | 420 | 139 |
| adresse | 531 | 388 | 148 |
| contact | 443 | 381 | 161 |
| identifiant | 277 | 25 | 18 |
| date | 162 | 84 | 35 |

XFUND val, sensibles par écriture : 344 manuscrits, 157 imprimés. Valeurs isolées (sans clé) : 0 en val, 2 en train (neutres).

## Limites

- Petits effectifs en val pour la date (35) et les identifiants (18) : une erreur pèse 3 à 6 points ; donner un intervalle de confiance en K3.
- Identifiants XFUND rares (IBAN 2, NUM_FISCAL 1 en val) : validateurs couverts par tests unitaires (K2), pas par la mesure de fuite.
- Annotation par valeur : une donnée personnelle **dans une clé** n'est pas vue (cas réel : « telephone 06/ 201 91/ 21/ 41 qualite », fusion de deux champs dans XFUND). À traiter en K3.
- Licence ai4privacy : CC BY 4.0 selon les métadonnées Hugging Face, « other » via l'API ; usage limité à l'évaluation interne, sans redistribution.

## Données réelles (règle retenue)

Annotation faite **entièrement en local** (aucun appel à une API externe). Avec de vrais dossiers KYC : seuls les intitulés de clés
pourraient sortir du poste ; valeurs et images restent locales ; les aides visuelles (`data/annotation_aide/planches`, `isolees`)
contiennent des formulaires complets : disque chiffré, purge en fin d'annotation, jamais de copie hors du poste.

## Décisions

- Format d'annotation unique et taxonomie v1 (avec `NUM_FISCAL`) figés pour K2 à K4.
- Annotation des clés : règles ∪ LLM local, désaccords revus à la main, décisions versionnées et motivées (`revue_cles_v1.csv`).
- Jeux prêts : niveau A = `ai4privacy_fr.jsonl`, réglage = `xfund_fr_train.jsonl`, niveau B = `xfund_fr_val.jsonl`.
