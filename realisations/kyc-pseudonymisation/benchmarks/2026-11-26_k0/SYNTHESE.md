# Benchmark K0 — Exploration OCR et NER (2026-11-26)

POC KYC pseudonymisation. Rapport brut : `k0_exploration.md` / `.json` (même dossier).
Script : `scripts/explore_kyc.py` (étapes `xfund`, `ai4privacy`, `ocr`, `paddle_bench`, `gliner`),
image Docker `kyc-explore` (`scripts/Dockerfile`), poste local : 8 CPU alloués à Docker, RTX 5060.

## Jeux

| Jeu | Contenu | Usage |
|---|---|---|
| XFUND-fr (CC BY-NC-SA 4.0) | 149 formulaires train + 50 val, scannés A4 300 dpi, valeurs fictives souvent manuscrites | OCR (val, graine 42 : 3 puis 10 formulaires) |
| ai4privacy open-pii-masking-500k, partie fr (licence « other », à lire) | 1 500 phrases synthétiques annotées (graine 42) ; pas d'IBAN ; textes courts (128 car. en moyenne) | NER (20 phrases) |

## Métriques OCR

- **rappel valeurs** : mots des champs remplis (label `answer`) relus à l'identique — pessimiste (« 12/12/1994 » lu « 1211211994 » = raté).
- **couverture valeurs** : part des mots-valeurs dont la boîte est couverte à ≥ 50 % par une boîte lue — indicateur direct du risque de fuite côté OCR.

## OCR — résultats

### 3 formulaires (val, graine 42)

| Moteur / configuration | Matériel | s/page | Rappel valeurs | Couverture |
|---|---|---|---|---|
| docTR | GPU | 0,52 | 0,629 | 0,834 |
| Tesseract `fra` | CPU | 2,55 | 0,532 | 0,593 |
| PaddleOCR 3.7 PP-OCRv6 medium, pleine résolution | CPU sans oneDNN | 80 | 0,658 | 0,978 |
| PaddleOCR PP-OCRv6 medium, côté max 1600 | CPU | 33 | 0,647 | 0,969 |
| PaddleOCR PP-OCRv5 mobile, 1600 | CPU | 16 | 0,596 | 1,000 |
| RapidOCR 3.10 PP-OCRv6 medium (ONNX), pleine résolution | CPU | 129,5 | 0,670 | 0,971 |
| RapidOCR PP-OCRv6 medium (ONNX), 2000 | CPU | 85,5 | 0,680 | 0,959 |
| RapidOCR PP-OCRv6 small (ONNX), 2000 | CPU | 3,2 | 0,649 | 0,993 |

### 10 formulaires (val, graine 42)

| Configuration | s/page | Rappel valeurs | Couverture | Ratés de texte réel |
|---|---|---|---|---|
| RapidOCR v6 small (lignes) | 2,9 | 0,781 | 0,928 | — |
| RapidOCR v6 small, boîtes par mot RapidOCR | 2,8 | 0,797 | 0,830 | — |
| PaddleOCR v5 mobile 1600 | 13,3 | 0,685 | 0,979 | — |
| v6 small, box_thresh 0,3 / thresh 0,2 | 2,9 | 0,794 | 0,940 | 0 (42 ratés = cases à cocher, ponctuation) |
| v6 small, + unclip 2,0 | 2,7 | 0,806–0,810 | 0,936–0,937 | — |
| v6 small, côté max 2500 | 3,8 | 0,808 | 0,933 | — |
| **Hybride : détection v5 mobile + reconnaissance v6 small, box_thresh 0,3 / thresh 0,2** | **2,2** | **0,811** | **0,973** | **2 (« com », « D »)** |
| Hybride : détection v5 server + reconnaissance v6 small | 13,2 | 0,807 | 0,942 | 8 (noms, ville, date, courriel) |

Autres constats : PaddlePaddle 3.3.1 + oneDNN en CPU → `NotImplementedError` (PIR), quels que soient les modèles ;
8 threads au lieu de ~2,4 cœurs utilisés : aucun gain ; les seuils de détection ne créent pas de nouvelles boîtes (73 partout).

## NER — GLiNER en CPU (20 phrases ai4privacy-fr, seuil 0,3)

| Modèle | ms/phrase | RAM | Entités | Rappel indicatif |
|---|---|---|---|---|
| urchade/gliner_multi_pii-v1 | 161 | 2,1 Go | 30 | 0,635 |
| **fastino/gliner2-privacy-filter-PII-multi** | **150** | **0,4 Go** | 53 | **0,865** |

Rappel indicatif = valeur annotée contenue dans une prédiction, toutes étiquettes, sans correspondance de taxonomie (mesure réelle en K2).

## Décisions

- **OCR V1** : RapidOCR, détection PP-OCRv5 mobile + reconnaissance PP-OCRv6 small, `box_thresh` 0,3, `thresh` 0,2, côté max 2000, ONNX Runtime, CPU (cible OVH).
- Écartés : docTR, Tesseract, PaddleOCR natif (vitesse, bug oneDNN), RapidOCR medium, détection v5 server, boîtes par mot RapidOCR ; `paddlepaddle` / `paddleocr` non repris dans le service `ml/`.
- **NER** : GLiNER2-PII pressenti, à confirmer en K2.
- Pour la suite : boîtes de ligne découpées en mots par nous (K3) ; fenêtres GLiNER (10 formulaires val sur 50 > 384 mots) ;
  cases à cocher hors annotation sensible (K1) ; règle « clé sensible → valeur voisine » à évaluer.