# K2 — Détection (GLiNER + règles), niveau A — synthèse

Dates : 2026-11-27 au 2026-11-29. Branche `feature/kyc-pseudonymisation`. Taxonomie v1.
Rapports bruts : `data/reports/k2_niveau_a.{md,json}` et `k2_niveau_a_avant_convention.{md,json}` (locaux, non versionnés :
ils citent des textes d'ai4privacy, licence sans redistribution).

## Configuration retenue

| Paramètre | Valeur |
|---|---|
| Modèle | GLiNER2-PII (`fastino/gliner2-privacy-filter-PII-multi`), 13 étiquettes de la taxonomie |
| Seuil de service | **0,05** (seuil max conforme 0,10, rejeté : nom à 0,9035, marge insuffisante) |
| Règles | email, IBAN (mod 97), NIR (clé), téléphone, dates (numériques, ISO, en lettres, « mois/aa », « mois jj, aaaa »), code postal (contexte ou ville), NIF et pièce d'identité (format + contexte) |
| Fusion | union, chevauchements regroupés, catégorie au meilleur score |
| Fenêtres | 256 unités (mots et ponctuation, découpage de GLiNER), recouvrement 64 |
| Garde-fou de format | écarté (voir plus bas), désactivé par défaut |

## Jeux et mesures

- ai4privacy-fr : 1 500 phrases, 2 885 entités sensibles ; étiquettes ignorées gardées en `neutre`.
- XFUND-fr train : 149 formulaires, texte de vérité (sans OCR), annotation non revue à la main (bruitée).
- Masquage d'entité (mesure principale) : tous les caractères alphanumériques d'une entité sensible couverts, catégorie ignorée.
- Précision : détection fusionnée touchant une entité sensible ; détection sur une entité neutre non comptée.
- Sur-masquage : caractères masqués hors entités annotées ; sur XFUND, part des valeurs `non_sensible` touchées.

## Comparaison des configurations (ai4privacy, seuil 0,05)

| Configuration | Masquage | Nom | Date | Adresse | Précision |
|---|---|---|---|---|---|
| C1 gliner_multi_pii-v1 | 0,710 | 0,472 | 0,846 | 0,957 | 0,797 |
| C2 GLiNER2-PII | 0,947 | 0,931 | 0,901 | 0,949 | 0,914 |
| C3 règles seules | 0,171 | 0,000 | 0,673 | 0,015 | 1,000 |
| C4a gliner_multi_pii + règles | 0,715 | 0,472 | 0,938 | 0,957 | 0,799 |
| **C4b GLiNER2-PII + règles (retenue)** | **0,952** | **0,931** | **0,982** | **0,949** | **0,915** |
| C5 C4b + garde-fou | 0,951 | 0,931 | 0,982 | 0,944 | 0,915 |

gliner_multi_pii-v1 écarté : nom ≤ 0,60 à tout seuil. Apport des règles : dates (0,901 → 0,982), contact, identifiants.

## Courbe de seuil de la configuration retenue (ai4privacy)

| Seuil | Masquage | Nom | Date | Adresse | Précision |
|---|---|---|---|---|---|
| 0,02 | 0,970 | 0,961 | 0,988 | 0,959 | 0,883 |
| **0,05** | **0,952** | **0,931** | **0,982** | **0,949** | **0,915** |
| 0,10 | 0,933 | 0,904 | 0,982 | 0,936 | 0,935 |
| 0,20 | 0,909 | 0,867 | 0,969 | 0,913 | 0,949 |
| 0,50 | 0,844 | 0,772 | 0,963 | 0,863 | 0,971 |

Cibles du cahier (nom, adresse, date ≥ 0,90) atteintes au seuil 0,05 avec au moins 3 points de marge.
Sur-masquage hors entités : 1,9 %.

## XFUND train (texte de vérité, seuil 0,05)

| | Masquage | Nom | Date | Adresse | Précision | Valeurs non sensibles touchées |
|---|---|---|---|---|---|---|
| C4b, avant la convention | 0,920 | 0,891 | 0,964 | 0,918 | 0,539 | 28,5 % |
| **C4b, après la convention** | **0,920** | **0,891** | **0,964** | **0,918** | **0,571** | **21,5 %** |
| C5, après la convention | 0,919 | 0,891 | 0,964 | 0,915 | 0,575 | 21,0 % |

Convention (décidée avant toute mesure sur val) : dates autres que de naissance et lieux / dates de signature passés
en `neutre` (96 décisions dans `revue_cles_v1.csv`), en cohérence avec la convention de K1 sur le lieu de signature.
Sur-masquage restant : nombres (prix, durées, crédits ECTS, horaires), lieux non personnels, coordonnées d'organisation,
proposés par GLiNER à seuil bas.

## Garde-fou de format (écarté)

Longueur minimale des identifiants proposés par GLiNER (NIR, IBAN, NIF : 8 caractères ; pièce : 6). Filtre code postal
(4 chiffres) retiré après mesure (−2,3 pts d'adresse). Version finale : −0,6 pt d'adresse (ai4privacy) pour −0,5 pt de
valeurs non sensibles touchées (XFUND) : non retenu, le rappel prime.

## Temps (CPU du poste, 100 phrases ai4privacy)

| Modèle | Moyenne | Médiane | p95 |
|---|---|---|---|
| GLiNER2-PII | 156 ms | 151 ms | 197 ms |
| gliner_multi_pii-v1 | 162 ms | 157 ms | 205 ms |

GPU (banc) : environ 40 phrases/s pour GLiNER2-PII. À remesurer sur OVH.

## Corrections faites pendant K2

- Fenêtres : le comptage en mots séparés par des espaces dépassait la limite de 384 unités de GLiNER (troncature
  silencieuse de la fin des formulaires longs) ; comptage aligné sur le découpage de GLiNER (+182 et +71 détections sur
  XFUND train).
- Téléphone : motif borné à 22 caractères qui coupait un numéro collé à une date ; segments finissant sur un séparateur.
- Préfixe `00` accepté comme international (cas réel ou erreur d'OCR) ; le rappel prime.

## Fuites restantes typiques (C4b)

- Noms composés masqués en partie (« prénom1 prénom2 ») : partielles NOM 10,8 %, PRÉNOM 4,6 % (seuil 0,10).
- Numéros non conformes aux formats français (n° fiscal suisse, n° social étranger) : GLiNER seul (SOCIALNUM 0,94 au seuil 0,10).
- Numéros sans le 0 initial ou de format atypique : filet attendu en K3 (règle « clé sensible → valeur »).

## Limites

- XFUND train non revu à la main : valeurs aberrantes (« PÈRE », « rien », phrases de consentement héritant d'une clé
  téléphone ou email) ; chiffres pessimistes.
- Repérage des clés de date par mots-clés : une clé de date sans mot-clé reconnu reste `non_sensible`.
- Cible de sur-masquage (< 15 %) reportée au niveau B (val, avec OCR).
- Niveau A sans OCR : les fuites dues à l'OCR et à l'alignement sont mesurées en K3.

## Suite (K3)

OCR RapidOCR, découpage des lignes en mots, alignement, rendu en aplat, contrôle par re-OCR ; niveau B sur les 50
formulaires val ; règles tolérantes aux erreurs d'OCR ; règles de mise en page « clé sensible → valeur » et
« clé non sensible → ne pas masquer ».
