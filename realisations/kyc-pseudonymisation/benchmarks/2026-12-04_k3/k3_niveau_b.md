# K3 — Niveau B (images XFUND-fr)

## OCR

Date 2026-12-03 23:49:27 ; configuration {'det': 'PP-OCRv5 mobile', 'rec': 'PP-OCRv6 small', 'det_params': {'box_thresh': 0.3, 'thresh': 0.2}, 'cote_max': 2000, 'tolerance_rangee': 0.5, 'boites_mots': 'rapidocr'}.

| split | formulaires | images manquantes | lus cette fois | temps moyen (s) | lignes / page | mots / page | mots positionnés par RapidOCR |
|---|---|---|---|---|---|---|---|
| val | 50 | 0 | 0 | 2.14 | 67.0 | 266.0 | 0.9601 |

## Fuite et sur-masquage

Date 2026-12-03 23:57:17 ; GLiNER gliner2_pii au seuil 0.05 ∪ règles, fusion par union ; fuite = valeur sensible dont un mot n'est pas couvert à ≥ X ; sur-masquage = valeur non sensible dont un mot est couvert à ≥ 0.5 ; clés touchées = mots hors valeur couverts à ≥ 0.5.

### train (149 formulaires, 16.5 détections / page)

**Balayage marge horizontale × X** (marge verticale 0 px)

| marge x (px) | X | fuite | IC 95 % | sur-masquage | clés touchées | causes |
|---|---|---|---|---|---|---|
| 0 | 0.8 | 0.0694 | [0.0567, 0.0847] | 0.1296 | 0.0584 | {'alignement': 56, 'ner': 25, 'ocr': 7} |
| 0 | 0.9 | 0.183 | [0.1627, 0.2052] | 0.1296 | 0.0584 | {'alignement': 199, 'ner': 24, 'ocr': 9} |
| 0 | 0.95 | 0.3628 | [0.3368, 0.3896] | 0.1296 | 0.0584 | {'alignement': 428, 'ner': 23, 'ocr': 9} |
| 8 | 0.8 | 0.0442 | [0.0342, 0.0569] | 0.1308 | 0.0592 | {'alignement': 28, 'ner': 22, 'ocr': 6} |
| 8 | 0.9 | 0.0741 | [0.061, 0.0899] | 0.1308 | 0.0592 | {'alignement': 64, 'ner': 22, 'ocr': 8} |
| 8 | 0.95 | 0.1356 | [0.1179, 0.1556] | 0.1308 | 0.0592 | {'alignement': 142, 'ner': 22, 'ocr': 8} |
| 16 | 0.8 | 0.0371 | [0.028, 0.0489] | 0.1331 | 0.0604 | {'ner': 21, 'alignement': 20, 'ocr': 6} |
| 16 | 0.9 | 0.0591 | [0.0474, 0.0735] | 0.1331 | 0.0604 | {'alignement': 48, 'ner': 20, 'ocr': 7} |
| 16 | 0.95 | 0.0844 | [0.0703, 0.101] | 0.1331 | 0.0604 | {'alignement': 79, 'ner': 20, 'ocr': 8} |
| 24 | 0.8 | 0.0331 | [0.0246, 0.0445] | 0.1331 | 0.0626 | {'ner': 20, 'alignement': 18, 'ocr': 4} |
| 24 | 0.9 | 0.0521 | [0.0411, 0.0657] | 0.1331 | 0.0626 | {'alignement': 39, 'ner': 20, 'ocr': 7} |
| 24 | 0.95 | 0.0741 | [0.061, 0.0899] | 0.1331 | 0.0626 | {'alignement': 67, 'ner': 20, 'ocr': 7} |
| 32 | 0.8 | 0.0331 | [0.0246, 0.0445] | 0.1331 | 0.0653 | {'alignement': 19, 'ner': 19, 'ocr': 4} |
| 32 | 0.9 | 0.0434 | [0.0335, 0.056] | 0.1331 | 0.0653 | {'alignement': 32, 'ner': 19, 'ocr': 4} |
| 32 | 0.95 | 0.0694 | [0.0567, 0.0847] | 0.1331 | 0.0653 | {'alignement': 63, 'ner': 19, 'ocr': 6} |

**Référence : marge x 24 / y 0 px, X = 0.9**

Valeurs sensibles 1268 ; fuite 0.0521 (IC 95 % [0.0411, 0.0657], dont 21 partielles) ; causes {'alignement': 39, 'ner': 20, 'ocr': 7} ; sur-masquage 0.1331 (IC 95 % [0.1121, 0.1574], 864 valeurs) ; mots hors valeur touchés 0.0626 (26593 mots), dont clés liées 0.058 (6919 mots) et autre texte 0.0642 (19674 mots).

| famille | n | fuite | IC 95 % | partielles | causes |
|---|---|---|---|---|---|
| adresse | 384 | 0.0573 | [0.0381, 0.0852] | 12 | {'alignement': 17, 'ner': 5} |
| contact | 373 | 0.0456 | [0.0286, 0.0718] | 3 | {'alignement': 11, 'ner': 3, 'ocr': 3} |
| date | 83 | 0.0964 | [0.0497, 0.1788] | 1 | {'alignement': 4, 'ner': 3, 'ocr': 1} |
| identifiant | 25 | 0.08 | [0.0222, 0.2497] | 0 | {'ner': 1, 'ocr': 1} |
| nom | 403 | 0.0422 | [0.0265, 0.0665] | 5 | {'ner': 8, 'alignement': 7, 'ocr': 2} |

| code | n | fuite | IC 95 % | partielles | causes |
|---|---|---|---|---|---|
| ADRESSE | 184 | 0.0924 | [0.0585, 0.143] | 11 | {'alignement': 13, 'ner': 4} |
| CODE_POSTAL | 89 | 0.0337 | [0.0115, 0.0945] | 1 | {'alignement': 3} |
| DATE_NAISSANCE | 83 | 0.0964 | [0.0497, 0.1788] | 1 | {'alignement': 4, 'ner': 3, 'ocr': 1} |
| EMAIL | 128 | 0.0469 | [0.0217, 0.0985] | 2 | {'ner': 2, 'alignement': 2, 'ocr': 2} |
| IBAN | 2 | 0.0 | [0.0, 0.6576] | 0 | {} |
| LIEU_NAISSANCE | 26 | 0.0 | [0.0, 0.1287] | 0 | {} |
| NIR | 10 | 0.1 | [0.0179, 0.4042] | 0 | {'ner': 1} |
| NOM | 265 | 0.0453 | [0.0261, 0.0775] | 5 | {'ner': 7, 'alignement': 3, 'ocr': 2} |
| NUM_FISCAL | 2 | 0.0 | [0.0, 0.6576] | 0 | {} |
| NUM_PIECE_ID | 11 | 0.0909 | [0.0162, 0.3774] | 0 | {'ocr': 1} |
| PRENOM | 138 | 0.0362 | [0.0156, 0.082] | 0 | {'alignement': 4, 'ner': 1} |
| TELEPHONE | 245 | 0.0449 | [0.0253, 0.0786] | 1 | {'alignement': 9, 'ner': 1, 'ocr': 1} |
| VILLE | 85 | 0.0235 | [0.0065, 0.0818] | 0 | {'alignement': 1, 'ner': 1} |

**Valeurs non masquées (extrait)**

| id | code | état | cause | origine |
|---|---|---|---|---|
| xfund_fr_train_1 | DATE_NAISSANCE | fuite | alignement | cle:date de naissance |
| xfund_fr_train_1 | PRENOM | fuite | alignement | cle:prenom |
| xfund_fr_train_3 | TELEPHONE | fuite | ner | cle:tel. mobile eleve |
| xfund_fr_train_3 | NOM | fuite | ner | cle:nom & prenom du responsable legal |
| xfund_fr_train_3 | EMAIL | partielle | ner | cle:adresse mail |
| xfund_fr_train_7 | NIR | fuite | ner | cle:14a. no de securite sociale americaine (citoyens americains/residents permanents aux etats-unis) |
| xfund_fr_train_13 | EMAIL | partielle | ner | cle:adresses electroniques (veuillez indiquer deux adresses electroniques distinctes) |
| xfund_fr_train_20 | ADRESSE | partielle | alignement | cle:adresse de correspondance (valable pour l'envoi de la convocation) |
| xfund_fr_train_21 | ADRESSE | partielle | alignement | cle:adresse |
| xfund_fr_train_21 | ADRESSE | fuite | ner | cle:adresse |
| xfund_fr_train_21 | NOM | fuite | ocr | cle:nom d'usage |
| xfund_fr_train_21 | EMAIL | fuite | alignement | cle:email |
| xfund_fr_train_26 | NOM | partielle | ner | cle:demande speciale |
| xfund_fr_train_27 | NOM | partielle | alignement | cle:prenom, nom et titre |
| xfund_fr_train_29 | PRENOM | fuite | alignement | cle:prenom (s) |
| xfund_fr_train_32 | DATE_NAISSANCE | fuite | alignement | cle:ne(e) le |
| xfund_fr_train_32 | EMAIL | fuite | alignement | cle:mail |
| xfund_fr_train_32 | TELEPHONE | fuite | alignement | cle:tel |
| xfund_fr_train_41 | CODE_POSTAL | fuite | alignement | cle:code postal |
| xfund_fr_train_42 | ADRESSE | partielle | alignement | cle:adresse de residence actuelle / current postal address |
| xfund_fr_train_44 | VILLE | fuite | alignement | cle:ville |
| xfund_fr_train_46 | NUM_PIECE_ID | fuite | ocr | cle:visa de sejour (ou enregistrement) no |
| xfund_fr_train_50 | ADRESSE | partielle | alignement | cle:[adresse] |
| xfund_fr_train_52 | ADRESSE | partielle | ner | cle:addresse |
| xfund_fr_train_52 | TELEPHONE | fuite | alignement | cle:telecopieur |
| xfund_fr_train_53 | NOM | partielle | ner | cle:donnees personnelles |
| xfund_fr_train_53 | NOM | partielle | ner | cle:donnees personnelles |
| xfund_fr_train_60 | ADRESSE | fuite | ner | cle:adresse |
| xfund_fr_train_64 | NOM | fuite | ocr | cle:nom |
| xfund_fr_train_64 | EMAIL | fuite | ocr | cle:email |
| xfund_fr_train_66 | PRENOM | fuite | alignement | cle:prenom |
| xfund_fr_train_67 | NOM | fuite | ner | cle:nom |
| xfund_fr_train_70 | EMAIL | fuite | ocr | cle:adresse electronique |
| xfund_fr_train_75 | TELEPHONE | fuite | alignement | cle:poste telephonique |
| xfund_fr_train_76 | PRENOM | fuite | ner | cle:prenom de l'eleve |
| xfund_fr_train_77 | DATE_NAISSANCE | fuite | ner | cle:date et lieu de naissance |
| xfund_fr_train_78 | TELEPHONE | partielle | alignement | cle:telephone au domicile |
| xfund_fr_train_83 | DATE_NAISSANCE | fuite | alignement | cle:date de naissance |
| xfund_fr_train_88 | TELEPHONE | fuite | alignement | cle:telephone accessible durant les heures de bureau |
| xfund_fr_train_89 | DATE_NAISSANCE | partielle | alignement | cle:date de naissance |

### val (50 formulaires, 21.4 détections / page)

**Balayage marge horizontale × X** (marge verticale 0 px)

| marge x (px) | X | fuite | IC 95 % | sur-masquage | clés touchées | causes |
|---|---|---|---|---|---|---|
| 0 | 0.8 | 0.0777 | [0.0573, 0.1044] | 0.1844 | 0.0887 | {'alignement': 23, 'ner': 15, 'ocr': 1} |
| 0 | 0.9 | 0.1912 | [0.1592, 0.2279] | 0.1844 | 0.0887 | {'alignement': 80, 'ner': 15, 'ocr': 1} |
| 0 | 0.95 | 0.3765 | [0.3352, 0.4197] | 0.1844 | 0.0887 | {'alignement': 174, 'ner': 14, 'ocr': 1} |
| 8 | 0.8 | 0.0618 | [0.0438, 0.0863] | 0.1844 | 0.0898 | {'alignement': 15, 'ner': 15, 'ocr': 1} |
| 8 | 0.9 | 0.0797 | [0.0591, 0.1067] | 0.1844 | 0.0898 | {'alignement': 24, 'ner': 15, 'ocr': 1} |
| 8 | 0.95 | 0.1335 | [0.1065, 0.166] | 0.1844 | 0.0898 | {'alignement': 51, 'ner': 15, 'ocr': 1} |
| 16 | 0.8 | 0.0578 | [0.0405, 0.0817] | 0.1844 | 0.091 | {'ner': 15, 'alignement': 13, 'ocr': 1} |
| 16 | 0.9 | 0.0677 | [0.0489, 0.0932] | 0.1844 | 0.091 | {'alignement': 18, 'ner': 15, 'ocr': 1} |
| 16 | 0.95 | 0.0837 | [0.0625, 0.1112] | 0.1844 | 0.091 | {'alignement': 26, 'ner': 15, 'ocr': 1} |
| 24 | 0.8 | 0.0538 | [0.0372, 0.0771] | 0.1844 | 0.0932 | {'ner': 15, 'alignement': 11, 'ocr': 1} |
| 24 | 0.9 | 0.0618 | [0.0438, 0.0863] | 0.1844 | 0.0932 | {'alignement': 15, 'ner': 15, 'ocr': 1} |
| 24 | 0.95 | 0.0797 | [0.0591, 0.1067] | 0.1844 | 0.0932 | {'alignement': 24, 'ner': 15, 'ocr': 1} |
| 32 | 0.8 | 0.0518 | [0.0356, 0.0748] | 0.1844 | 0.0971 | {'ner': 15, 'alignement': 10, 'ocr': 1} |
| 32 | 0.9 | 0.0598 | [0.0422, 0.084] | 0.1844 | 0.0971 | {'ner': 15, 'alignement': 14, 'ocr': 1} |
| 32 | 0.95 | 0.0737 | [0.0539, 0.0999] | 0.1844 | 0.0971 | {'alignement': 21, 'ner': 15, 'ocr': 1} |

**Référence : marge x 24 / y 0 px, X = 0.9**

Valeurs sensibles 502 ; fuite 0.0618 (IC 95 % [0.0438, 0.0863], dont 4 partielles) ; causes {'alignement': 15, 'ner': 15, 'ocr': 1} ; sur-masquage 0.1844 (IC 95 % [0.1476, 0.2278], 358 valeurs) ; mots hors valeur touchés 0.0932 (9671 mots), dont clés liées 0.1068 (2789 mots) et autre texte 0.0876 (6882 mots).

| famille | n | fuite | IC 95 % | partielles | causes |
|---|---|---|---|---|---|
| adresse | 150 | 0.0467 | [0.0228, 0.0932] | 0 | {'alignement': 5, 'ner': 2} |
| contact | 157 | 0.0191 | [0.0065, 0.0547] | 1 | {'alignement': 3} |
| date | 35 | 0.0857 | [0.0296, 0.2238] | 0 | {'alignement': 2, 'ocr': 1} |
| identifiant | 21 | 0.1429 | [0.0498, 0.3464] | 0 | {'ner': 2, 'alignement': 1} |
| nom | 139 | 0.1079 | [0.0665, 0.1704] | 3 | {'ner': 11, 'alignement': 4} |

| code | n | fuite | IC 95 % | partielles | causes |
|---|---|---|---|---|---|
| ADRESSE | 64 | 0.0156 | [0.0028, 0.0833] | 0 | {'ner': 1} |
| CODE_POSTAL | 40 | 0.05 | [0.0138, 0.165] | 0 | {'alignement': 2} |
| DATE_NAISSANCE | 35 | 0.0857 | [0.0296, 0.2238] | 0 | {'alignement': 2, 'ocr': 1} |
| EMAIL | 57 | 0.0351 | [0.0097, 0.1192] | 1 | {'alignement': 2} |
| IBAN | 2 | 0.0 | [0.0, 0.6576] | 0 | {} |
| LIEU_NAISSANCE | 11 | 0.2727 | [0.0975, 0.5657] | 0 | {'alignement': 2, 'ner': 1} |
| NIR | 11 | 0.0 | [0.0, 0.2588] | 0 | {} |
| NOM | 89 | 0.1348 | [0.0788, 0.221] | 3 | {'ner': 9, 'alignement': 3} |
| NUM_FISCAL | 1 | 1.0 | [0.2065, 1.0] | 0 | {'alignement': 1} |
| NUM_PIECE_ID | 7 | 0.2857 | [0.0822, 0.6411] | 0 | {'ner': 2} |
| PRENOM | 50 | 0.06 | [0.0206, 0.1622] | 0 | {'ner': 2, 'alignement': 1} |
| TELEPHONE | 100 | 0.01 | [0.0018, 0.0545] | 0 | {'alignement': 1} |
| VILLE | 35 | 0.0286 | [0.0051, 0.1453] | 0 | {'alignement': 1} |

**Valeurs non masquées (extrait)**

| id | code | état | cause | origine |
|---|---|---|---|---|
| xfund_fr_val_8 | TELEPHONE | fuite | alignement | cle:(travail) |
| xfund_fr_val_13 | NOM | fuite | ner | cle:nom de famille |
| xfund_fr_val_14 | NOM | fuite | ner | cle:nom |
| xfund_fr_val_14 | NOM | fuite | ner | cle:chez |
| xfund_fr_val_14 | PRENOM | fuite | ner | cle:prenom |
| xfund_fr_val_14 | NUM_PIECE_ID | fuite | ner | cle:numero |
| xfund_fr_val_15 | VILLE | fuite | alignement | cle:ville |
| xfund_fr_val_15 | CODE_POSTAL | fuite | alignement | cle:code postal |
| xfund_fr_val_19 | PRENOM | fuite | ner | cle:prenom |
| xfund_fr_val_19 | NOM | fuite | alignement | cle:nom |
| xfund_fr_val_22 | DATE_NAISSANCE | fuite | ocr | cle:date de naissance |
| xfund_fr_val_23 | NOM | partielle | ner | cle:nom et fonction du contact referent |
| xfund_fr_val_24 | NOM | fuite | ner | cle:monitrice |
| xfund_fr_val_25 | NOM | fuite | alignement | cle:nom d'usage |
| xfund_fr_val_25 | LIEU_NAISSANCE | fuite | alignement | cle:ville de naissance |
| xfund_fr_val_25 | LIEU_NAISSANCE | fuite | ner | cle:arrondissement de naissance (paris, lyon et marseille) |
| xfund_fr_val_29 | EMAIL | fuite | alignement | cle:email |
| xfund_fr_val_30 | LIEU_NAISSANCE | fuite | alignement | cle:lieu de naissance |
| xfund_fr_val_31 | NOM | partielle | ner | cle:nom, prenom |
| xfund_fr_val_33 | NUM_PIECE_ID | fuite | ner | cle:c n i ou carte de sejour no |
| xfund_fr_val_33 | NUM_FISCAL | fuite | alignement | cle:no d'identification a la tp |
| xfund_fr_val_36 | NOM | partielle | ner | cle:nom et prenom du maitre de classe |
| xfund_fr_val_37 | PRENOM | fuite | alignement | cle:prenoms (dans l'ordre de l'etat civil) |
| xfund_fr_val_37 | CODE_POSTAL | fuite | alignement | cle:code postal |
| xfund_fr_val_38 | DATE_NAISSANCE | fuite | alignement | cle:date de naissance |
| xfund_fr_val_43 | EMAIL | partielle | alignement | cle:adresse mail _ |
| xfund_fr_val_43 | NOM | fuite | ner | cle:je soussigne (e) madame/monsieur |
| xfund_fr_val_46 | NOM | fuite | ner | cle:rempli par |
| xfund_fr_val_46 | ADRESSE | fuite | ner | cle:adresse de residence permanente |
| xfund_fr_val_48 | NOM | fuite | alignement | cle:nom usuel |
| xfund_fr_val_48 | DATE_NAISSANCE | fuite | alignement | cle:ne(e) le (jour/mois/annee) |

## Contrôle (re-OCR de l'image rendue)

Date 2026-12-03 23:58:49 ; rendu au couple de référence (marge x 24 px, X = 0.9) ; mots relus couverts à ≥ 0.5 par un aplat écartés ; détection de service sur le texte relu ; fuite relue (R1) = valeur sensible dont un mot de vérité est recouvert à ≥ 0.5 par un mot relu hors aplat d'au moins 2 caractères alphanumériques.

### train (149 formulaires, 1268 valeurs sensibles)

| fuite relue | IC 95 % | fuite par couverture | rappel du contrôle (relues) | rappel du contrôle (couverture) | alertes / page | part de fausses alertes | mots écartés / page |
|---|---|---|---|---|---|---|---|
| 0.0197 (25) | [0.0134, 0.0289] | 0.0521 (66) | 0.4 | 0.3182 | 4.7517 | 0.9435 | 11.2617 |

**Croisement fuite relue × fuite par couverture**

| cas | valeurs |
|---|---|
| relue_et_couverture | 25 |
| relue_seule | 0 |
| couverture_seule | 41 |
| aucune | 1202 |

| famille | n | fuite relue | IC 95 % |
|---|---|---|---|
| adresse | 384 | 0.0234 | [0.0124, 0.0439] |
| contact | 373 | 0.0054 | [0.0015, 0.0193] |
| date | 83 | 0.0361 | [0.0124, 0.101] |
| identifiant | 25 | 0.04 | [0.0071, 0.1954] |
| nom | 403 | 0.0248 | [0.0135, 0.0451] |

### val (50 formulaires, 502 valeurs sensibles)

| fuite relue | IC 95 % | fuite par couverture | rappel du contrôle (relues) | rappel du contrôle (couverture) | alertes / page | part de fausses alertes | mots écartés / page |
|---|---|---|---|---|---|---|---|
| 0.0339 (17) | [0.0212, 0.0536] | 0.0618 (31) | 0.4706 | 0.4516 | 6.16 | 0.9156 | 14.6 |

**Croisement fuite relue × fuite par couverture**

| cas | valeurs |
|---|---|
| relue_et_couverture | 17 |
| relue_seule | 0 |
| couverture_seule | 14 |
| aucune | 471 |

| famille | n | fuite relue | IC 95 % |
|---|---|---|---|
| adresse | 150 | 0.0067 | [0.0012, 0.0368] |
| contact | 157 | 0.0 | [0.0, 0.0239] |
| date | 35 | 0.0 | [0.0, 0.0989] |
| identifiant | 21 | 0.1429 | [0.0498, 0.3464] |
| nom | 139 | 0.0935 | [0.0555, 0.1534] |
