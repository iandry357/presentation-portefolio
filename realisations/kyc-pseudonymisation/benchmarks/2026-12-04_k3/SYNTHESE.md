# K3 — OCR, alignement, rendu et contrôle, niveau B — synthèse

Dates : après K2 (2026-11-29), close le 2026-12-04. Branche `feature/kyc-pseudonymisation`. Taxonomie v1.
Rapport brut : `k3_niveau_b.md` (copie de `data/reports/k3_niveau_b.md`, XFUND-fr seulement, CC BY-NC-SA 4.0).
Diagnostics CSV (fuites, valeurs et mots hors valeur touchés, fuites relues) : `data/reports/`, locaux, non versionnés.

## En une phrase

Sur 50 formulaires XFUND-fr jamais vus pendant le réglage, **3,4 % des valeurs sensibles restent lisibles après
pseudonymisation** (fuite relue par re-OCR, IC 95 % [2,1 – 5,4]), sans aucun entraînement ; le **sur-masquage
(18,4 %) dépasse la cible** et la mesure géométrique, plus stricte, donne 6,2 % de fuite.

## Configuration figée (avant le passage unique sur val)

| Étape | Choix |
|---|---|
| OCR | RapidOCR (ONNX, CPU), détection PP-OCRv5 mobile + reconnaissance PP-OCRv6 small ; lignes en ordre de lecture (rangées) ; mots positionnés par la reconnaissance (96 à 97 %), repli au prorata |
| Détection | GLiNER2-PII au seuil 0,05 ∪ règles à validateurs (K2) ∪ règles tolérantes à l'OCR [2] (téléphone collé, email espacé, chiffres lus un à un, séparateur de date lu « 1 ») |
| Mise en page | Lexique de clés (53 génériques + 1 229 clés de train) ; [1] valeur d'une clé sensible détectée, avec séparation nette pour une clé « contient » (C1) ; [3] détections GLiNER retirées dans la valeur d'une clé non sensible, étendue aux lignes placées dessous (E1, rangées contiguës) |
| Alignement | Mot OCR touché masqué entier, zones voisines comblées, marge horizontale 24 px |
| Rendu | Aplat noir + étiquette `[CODE]` ; masque en pixels commun au rendu et à la mesure |
| Contrôle [7] | Re-OCR de l'image rendue, mots relus sur un aplat écartés (étiquettes isolées, C3), détection de service sur le texte relu |

## Résultats

| Mesure | Train (réglage, 149 formulaires) | **Val (passage unique, 50 formulaires)** | Cible |
|---|---|---|---|
| Valeurs sensibles | 1 268 | 502 | |
| **Fuite relue (R1)** | 1,97 % (25) [1,3 – 2,9] | **3,39 % (17) [2,1 – 5,4]** | < 5 % : atteinte (borne haute de l'IC au-dessus) |
| Fuite par couverture (X = 0,9) | 5,21 % (66) [4,1 – 6,6] | 6,18 % (31) [4,4 – 8,6] | |
| Causes (couverture) | alignement 39, NER 20, OCR 7 | alignement 15, NER 15, OCR 1 | |
| **Sur-masquage** | 13,31 % (115 / 864) [11,2 – 15,7] | **18,44 % (66 / 358) [14,8 – 22,8]** | < 15 % : non atteinte sur val |
| Clés liées touchées | 5,80 % (6 919 mots) | 10,68 % (2 789 mots) | indicateur |
| Autre texte touché (en-têtes, paragraphes) | 6,42 % (19 674 mots) | 8,76 % (6 882 mots) | indicateur |
| Contrôle : rappel sur les fuites relues / par couverture | 40 % / 32 % | 47 % / 45 % | |
| Contrôle : alertes par page (part de fausses) | 4,8 (94 %) | 6,2 (92 %) | |

Définitions : fuite relue (R1) = valeur sensible dont un mot de vérité est recouvert à ≥ 0,5 de sa surface par un mot
relu hors aplat d'au moins 2 caractères alphanumériques (définition du cahier : « valeurs sensibles relues par re-OCR
après masquage ») ; fuite par couverture = valeur dont un mot n'est pas couvert à ≥ 0,9 par le masque (plus stricte :
un bord de mot non couvert compte, même illisible) ; sur-masquage = valeur non sensible dont un mot est couvert à ≥ 0,5.
Croisement : aucune fuite relue sans fuite par couverture (train et val) ; la mesure géométrique est un majorant.

### Val par famille (petits effectifs, IC de Wilson)

| Famille | n | Fuite relue | IC 95 % | Fuite par couverture |
|---|---|---|---|---|
| nom | 139 | 9,4 % | [5,6 – 15,3] | 10,8 % |
| identifiant | 21 | 14,3 % | [5,0 – 34,6] | 14,3 % |
| adresse | 150 | 0,7 % | [0,1 – 3,7] | 4,7 % |
| date | 35 | 0,0 % | [0,0 – 9,9] | 8,6 % |
| contact | 157 | 0,0 % | [0,0 – 2,4] | 1,9 % |

Les fuites relues de val se concentrent sur les noms (13 des 17) : noms courts isolés (« Petit », « Léo », « Macha »)
que GLiNER ne voit pas hors contexte et sous des clés inconnues du lexique de train.

## Ce que K3 a appris (train)

| Étape | Fuite (couverture) | Sur-masquage |
|---|---|---|
| K3b : marge 0, positions au prorata | 21,1 % | |
| K3b : mots RapidOCR + comblement, marge 24 px | 9,6 % | |
| K3c : convention F1 (valeurs vides de sens -> neutre) | 8,4 % | |
| + [1] valeur d'une clé sensible | 5,2 % | |
| + [2] règles tolérantes à l'OCR | 4,9 % | |
| + [3] retrait GLiNER dans la valeur d'une clé non sensible | 5,0 % | 18,6 % |
| + E1 (valeur étendue sous la clé, rangées contiguës) | 5,08 % | 13,9 % |
| + C1 (séparation nette clé / valeur pour [1]) | 5,16 % | 13,3 % |
| Annotations figées (K3d-3) | 5,21 % | 13,3 % |

- **Alignement** : c'est la première cause de fuite géométrique, mais surtout des bords de mots ; la fuite relue montre
  que la plupart ne sont pas lisibles (train : 41 fuites par couverture sur 66 ne sont pas relues).
- **C2 essayée puis écartée** : retirer GLiNER dans l'intitulé d'une clé gagnait 0,8 pt de clés liées touchées pour
  2 fuites de plus ; la lisibilité ne justifie pas une fuite (le rappel prime).
- **Clés touchées** : l'indicateur d'origine comptait tout texte hors valeur ; il est séparé en clés liées (intitulés des
  champs) et autre texte. Une part des clés liées touchées vient d'intitulés fondus dans un mot OCR avec la valeur, que
  seul un meilleur découpage de l'OCR corrigerait.
- **Contrôle par re-OCR** : bonne mesure, pas une alarme fiable (un tiers à la moitié des fuites signalées, noyées
  dans plus de 90 % de fausses alertes). Un artefact du rendu (intitulé relu collé à l'étiquette `[CODE]`) gonflait la
  fuite relue de train de 5 valeurs ; corrigé (C3).

## Généralisation et limites

- **Écart train / val** attendu : 44 % seulement des occurrences de clés de val sont connues de train (E3) ; les règles
  de mise en page, réglées sur train, aident moins sur val (sur-masquage 13,3 % -> 18,4 %, clés liées 5,8 % -> 10,7 %).
- **Annotation** : clés annotées par règles et LLM local, revues à la main en partie ; ≈ 3 % d'incertitude sur les clés
  acceptées automatiquement (K1). Train non revu à la main (phrases de consentement sous une clé téléphone, adresses
  d'administration annotées ADRESSE) : chiffres de train pessimistes.
- **Corrections d'annotation avant val (K3d-3)**, vérifiées sur les planches de val et décidées avant toute mesure de
  val : « bureau » -> neutre (libellés d'options imprimés) ; « no » -> sensible ADRESSE (n° de rue) ; « numero » ->
  sensible (n° de passeport, de visa, de rue). Le système (lexique) n'a pas été modifié.
- **Donnée personnelle dans une clé** (XFUND fusionne parfois clé et valeur : « telephone 06/ 201 91/ 21/ 41 qualite »)
  : non mesurée, la mesure se fait par valeur.
- **Fuites typiques** : noms courts isolés, chiffres manuscrits lus un à un (n° de CNI, de TP), valeurs illisibles pour
  l'OCR (« aiance » pour une date).
- **Petits effectifs** : identifiants (21), dates (35) ; leurs IC sont larges.

## Correction de K2 (niveau A, ai4privacy-fr)

La synthèse K2 donnait une précision de 0,915 et un sur-masquage hors entités de 1,9 % pour la configuration retenue.
Ces chiffres ont été mesurés avant que les 442 étiquettes ignorées d'ai4privacy (TIME, TITLE, AGE, SEX, GENDER,
CREDITCARDNUMBER) soient présentes au statut neutre dans les annotations (régénérées le 2026-12-03 ; détections GLiNER
inchangées). **Chiffres corrigés : précision 0,954, sur-masquage hors entités 1,2 %**, masquage inchangé (0,952 ; nom
0,931, date 0,982, adresse 0,949). Les règles [2] n'ont aucun effet sur ai4privacy et un effet faible et positif sur
XFUND en texte de vérité (masquage 0,9357 -> 0,9365).

## Suite (K4)

- Seconde passe guidée par le contrôle : sur val, 9 des 17 fuites relues sont signalées (Leroy, Léo, « paule »…) ; les
  masquer réduirait la fuite, au prix d'un sur-masquage accru (plus de 90 % de fausses alertes) ; à mesurer sur train.
- Pseudonymisation cohérente (`[NOM_1]`), table de correspondance chiffrée, service `ml/` en Docker local, mesure de la
  RAM et du temps en CPU (OCR 2,1 s/page).
- Modèles en local uniquement (`HF_HUB_OFFLINE=1`), le réseau habituel bloquant Hugging Face et ModelScope.
