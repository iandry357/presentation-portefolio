# K1 — Préparation des jeux d'évaluation

## collecte

- **date** : 2026-11-26 23:20:27
**xfund**

**xfund / train**

| clé | valeur |
|---|---|
| formulaires | 149 |
| images_trouvees | 149 |

**xfund / val**

| clé | valeur |
|---|---|
| formulaires | 50 |
| images_trouvees | 50 |

- **xfund_licence** : CC BY-NC-SA 4.0
**ai4privacy**

| clé | valeur |
|---|---|
| exemples | 1500 |
| source | fichier existant |

- **ai4privacy_licence** : CC BY 4.0 selon les métadonnées Hugging Face (« other » via l'API) ; usage : évaluation interne, sans redistribution

## conversion

- **date** : 2026-11-27 01:15:58
- **version_taxonomie** : 1
**ai4privacy**

**ai4privacy / conservees**

| clé | valeur |
|---|---|
| GIVENNAME | 1082 |
| SURNAME | 390 |
| CITY | 258 |
| TELEPHONENUM | 252 |
| EMAIL | 191 |
| DATE | 162 |
| STREET | 161 |
| BUILDINGNUM | 148 |
| IDCARDNUM | 116 |
| ZIPCODE | 77 |
| PASSPORTNUM | 71 |
| TAXNUM | 34 |
| SOCIALNUM | 32 |
| DRIVERLICENSENUM | 24 |

**ai4privacy / ignorees**

| clé | valeur |
|---|---|
| TIME | 181 |
| TITLE | 101 |
| AGE | 70 |
| SEX | 34 |
| GENDER | 29 |
| CREDITCARDNUMBER | 27 |

- **ai4privacy / inconnues** : {}
- **ai4privacy / fusions_adresse** : 113
- **ai4privacy / spans_incoherents** : 0
**annotations_chargees**

| clé | valeur |
|---|---|
| cles | 1665 |
| ecriture_formulaires | 50 |
| ecriture_champs | 0 |
| isolees | 0 |

**xfund_train**

- **xfund_train / valeurs** : 3330
- **xfund_train / exclues_non_texte** : 97
- **xfund_train / isolees** : 2
- **xfund_train / cles_non_annotees** : {}
- **xfund_train / isolees_non_tranchees** : 0
**xfund_train / statuts**

| clé | valeur |
|---|---|
| non_sensible | 1494 |
| sensible | 1298 |
| neutre | 538 |

**xfund_train / codes**

| clé | valeur |
|---|---|
| NOM | 274 |
| TELEPHONE | 248 |
| ADRESSE | 183 |
| PRENOM | 146 |
| EMAIL | 133 |
| VILLE | 90 |
| CODE_POSTAL | 89 |
| DATE_NAISSANCE | 84 |
| LIEU_NAISSANCE | 26 |
| NIR | 11 |
| NUM_PIECE_ID | 10 |
| IBAN | 2 |
| NUM_FISCAL | 2 |

- **xfund_train / ecritures** : {}
**xfund_val**

- **xfund_val / valeurs** : 1242
- **xfund_val / exclues_non_texte** : 39
- **xfund_val / isolees** : 0
- **xfund_val / cles_non_annotees** : {}
- **xfund_val / isolees_non_tranchees** : 0
**xfund_val / statuts**

| clé | valeur |
|---|---|
| non_sensible | 547 |
| sensible | 502 |
| neutre | 193 |

**xfund_val / codes**

| clé | valeur |
|---|---|
| TELEPHONE | 104 |
| NOM | 89 |
| ADRESSE | 63 |
| EMAIL | 57 |
| PRENOM | 50 |
| CODE_POSTAL | 40 |
| VILLE | 35 |
| DATE_NAISSANCE | 35 |
| NIR | 11 |
| LIEU_NAISSANCE | 11 |
| NUM_PIECE_ID | 4 |
| IBAN | 2 |
| NUM_FISCAL | 1 |

**xfund_val / ecritures**

| clé | valeur |
|---|---|
| manuscrit | 860 |
| imprime | 382 |


## controle

- **date** : 2026-11-27 01:15:58
**ai4privacy_fr**

- **ai4privacy_fr / documents** : 1500
- **ai4privacy_fr / nb_erreurs** : 0
- **ai4privacy_fr / erreurs** : []
- **ai4privacy_fr / entites** : 2885
**ai4privacy_fr / par_statut**

| clé | valeur |
|---|---|
| sensible | 2885 |

**ai4privacy_fr / par_famille**

| clé | valeur |
|---|---|
| nom | 1472 |
| adresse | 531 |
| contact | 443 |
| identifiant | 277 |
| date | 162 |

**ai4privacy_fr / par_code**

| clé | valeur |
|---|---|
| PRENOM | 1082 |
| NOM | 390 |
| VILLE | 258 |
| TELEPHONE | 252 |
| NUM_PIECE_ID | 211 |
| ADRESSE | 196 |
| EMAIL | 191 |
| DATE_NAISSANCE | 162 |
| CODE_POSTAL | 77 |
| NUM_FISCAL | 34 |
| NIR | 32 |

**ai4privacy_fr / par_ecriture_sensibles**

| clé | valeur |
|---|---|
| - | 2885 |

**xfund_fr_train**

- **xfund_fr_train / documents** : 149
- **xfund_fr_train / nb_erreurs** : 0
- **xfund_fr_train / erreurs** : []
- **xfund_fr_train / entites** : 3330
**xfund_fr_train / par_statut**

| clé | valeur |
|---|---|
| non_sensible | 1494 |
| sensible | 1298 |
| neutre | 538 |

**xfund_fr_train / par_famille**

| clé | valeur |
|---|---|
| nom | 420 |
| adresse | 388 |
| contact | 381 |
| date | 84 |
| identifiant | 25 |

**xfund_fr_train / par_code**

| clé | valeur |
|---|---|
| NOM | 274 |
| TELEPHONE | 248 |
| ADRESSE | 183 |
| PRENOM | 146 |
| EMAIL | 133 |
| VILLE | 90 |
| CODE_POSTAL | 89 |
| DATE_NAISSANCE | 84 |
| LIEU_NAISSANCE | 26 |
| NIR | 11 |
| NUM_PIECE_ID | 10 |
| IBAN | 2 |
| NUM_FISCAL | 2 |

**xfund_fr_train / par_ecriture_sensibles**

| clé | valeur |
|---|---|
| - | 1298 |

**xfund_fr_val**

- **xfund_fr_val / documents** : 50
- **xfund_fr_val / nb_erreurs** : 0
- **xfund_fr_val / erreurs** : []
- **xfund_fr_val / entites** : 1242
**xfund_fr_val / par_statut**

| clé | valeur |
|---|---|
| non_sensible | 547 |
| sensible | 502 |
| neutre | 193 |

**xfund_fr_val / par_famille**

| clé | valeur |
|---|---|
| contact | 161 |
| adresse | 149 |
| nom | 139 |
| date | 35 |
| identifiant | 18 |

**xfund_fr_val / par_code**

| clé | valeur |
|---|---|
| TELEPHONE | 104 |
| NOM | 89 |
| ADRESSE | 63 |
| EMAIL | 57 |
| PRENOM | 50 |
| CODE_POSTAL | 40 |
| VILLE | 35 |
| DATE_NAISSANCE | 35 |
| NIR | 11 |
| LIEU_NAISSANCE | 11 |
| NUM_PIECE_ID | 4 |
| IBAN | 2 |
| NUM_FISCAL | 1 |

**xfund_fr_val / par_ecriture_sensibles**

| clé | valeur |
|---|---|
| manuscrit | 344 |
| imprime | 158 |

