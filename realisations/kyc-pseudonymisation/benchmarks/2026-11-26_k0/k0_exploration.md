# K0 — Exploration KYC pseudonymisation

## xfund

- **date** : 2026-11-26 16:39:00
- **licence** : CC BY-NC-SA 4.0 (README du dépôt)
- **acces_restreint** : False
- **fichiers** : 204
**extensions**

| clé | valeur |
|---|---|
| .jpg | 199 |
| .json | 2 |
| .zip | 2 |
| .md | 1 |

- **dossiers** : [".", "data", "images", "images/fr.train", "images/fr.val"]
- **format** : JSON XFUND d'origine
**stats**

| split | formulaires | images_trouvees | mots_moyen | mots_max | formulaires_plus_de_384_mots | label_other | label_header | label_question | label_answer |
|---|---|---|---|---|---|---|---|---|---|
| train | 149 | 149 | 257 | 720 | 22 | 2709 | 183 | 2497 | 3427 |
| val | 50 | 50 | 283 | 970 | 10 | 1131 | 66 | 1023 | 1281 |

**cles_frequentes**

| cle | occurrences |
|---|---|
| nom : | 78 |
| adresse : | 65 |
| prénom : | 63 |
| code postal : | 54 |
| date de naissance : | 49 |
| téléphone : | 37 |
| code postal | 33 |
| nom | 32 |
| ville : | 32 |
| ville | 27 |
| adresse | 26 |
| signature : | 25 |
| pays : | 22 |
| prénom | 22 |
| date : | 21 |
| date de naissance | 21 |
| nationalité : | 21 |
| e-mail : | 20 |
| sexe : | 19 |
| téléphone | 18 |
| courriel : | 17 |
| email : | 16 |
| courriel | 12 |
| commune : | 11 |
| sexe | 11 |
| rue : | 11 |
| fonction : | 11 |
| lieu de naissance : | 11 |
| date | 11 |
| prenom : | 10 |
| pays | 10 |
| signature | 10 |
| tél. : | 10 |
| lieu de naissance | 10 |
| à | 10 |
| fax : | 10 |
| tél : | 9 |
| nom: | 9 |
| année | 8 |
| date: | 7 |
| né(e) le | 7 |
| prénom: | 7 |
| profession : | 7 |
| nom d'usage : | 7 |
| mail : | 7 |
| localité : | 7 |
| e-mail | 7 |
| province | 7 |
| tel : | 7 |
| code postal: | 6 |
| province : | 6 |
| adresse courriel : | 6 |
| nationalité | 6 |
| prénom* | 6 |
| portable : | 6 |
| numéro de téléphone | 6 |
| lieu | 6 |
| nom de naissance : | 6 |
| fonction | 5 |
| nom, prénom : | 5 |


## ai4privacy

- **date** : 2026-11-26 16:34:12
- **licence** : other
- **acces_restreint** : False
- **colonnes** : ["source_text", "masked_text", "privacy_mask", "split", "uid", "language", "region", "script", "mbert_tokens", "mbert_token_classes"]
- **colonne_langue** : language
- **exemples** : 1500
- **longueur_moyenne_caracteres** : 128
- **longueur_max_caracteres** : 411
- **fichier** : data/raw/ai4privacy/ai4privacy_fr_echantillon.jsonl
**etiquettes**

| clé | valeur |
|---|---|
| GIVENNAME | 1082 |
| SURNAME | 390 |
| CITY | 258 |
| TELEPHONENUM | 252 |
| EMAIL | 191 |
| TIME | 181 |
| DATE | 162 |
| STREET | 161 |
| BUILDINGNUM | 148 |
| IDCARDNUM | 116 |
| TITLE | 101 |
| ZIPCODE | 77 |
| PASSPORTNUM | 71 |
| AGE | 70 |
| TAXNUM | 34 |
| SEX | 34 |
| SOCIALNUM | 32 |
| GENDER | 29 |
| CREDITCARDNUMBER | 27 |
| DRIVERLICENSENUM | 24 |


## ocr (cuda)

- **date** : 2026-11-26 17:52:12
- **split** : val
- **graine** : 42
- **note** : rappel = mots de la vérité XFUND retrouvés (multiensemble, texte normalisé) ; « valeurs » = mots des champs remplis (label answer), là où sont les données personnelles ; ram_ajoutee_mo fiable pour le premier moteur seulement (même processus)
- **visuels** : data/reports/ocr_visuels/cuda
**moteurs**

| moteur | boites | chargement_s | ram_ajoutee_mo | formulaires | temps_moyen_s | boites_moyen | rappel_mots | rappel_mots_valeurs | couverture_valeurs |
|---|---|---|---|---|---|---|---|---|---|
| doctr | mot | 4.8 | 1064 | 3 | 0.52 | 356 | 0.803 | 0.629 | 0.834 |
| tesseract | mot | 0.4 | 49 | 3 | 2.55 | 327 | 0.67 | 0.532 | 0.593 |


## paddle_bench (cpu)

- **date** : 2026-11-26 17:32:05
- **split** : val
- **graine** : 42
- **cpu_disponibles** : 8
- **threads** : défaut PaddleOCR
- **cles_resultat_paddle** : ["doc_preprocessor_res", "dt_polys", "input_path", "model_settings", "page_index", "rec_boxes", "rec_polys", "rec_scores", "rec_texts", "return_word_box", "text_det_params", "text_rec_score_thresh", "text_type", "textline_orientation_angles", "vis_fonts"]
- **visuels** : data/reports/paddle_bench
**configs**

| nom | chargement_s | formulaires | temps_moyen_s | boites_moyen | rappel_mots | rappel_mots_valeurs | onednn | erreur | limite | det | rec |
|---|---|---|---|---|---|---|---|---|---|---|---|
| medium_plein | 14.0 | 3 | 80.62 | 99 | 0.877 | 0.658 |  |  |  |  |  |
| medium_plein_onednn |  |  |  |  |  |  | True | NotImplementedError: (Unimplemented) ConvertPirAttribute2RuntimeAttribute not support [pir::ArrayAttribute<pir::DoubleAttribute>]  (at /paddle/paddle/fluid/framework/new_executor/instruction/onednn/onednn_instruction.cc:116)  |  |  |  |
| medium_1600 | 0.7 | 3 | 34.07 | 95 | 0.864 | 0.647 |  |  | 1600 |  |  |
| medium_960 | 0.7 | 3 | 25.69 | 90 | 0.847 | 0.607 |  |  | 960 |  |  |
| mobile_v5_plein | 8.3 | 3 | 25.55 | 98 | 0.864 | 0.573 |  |  |  | PP-OCRv5_mobile_det | latin_PP-OCRv5_mobile_rec |
| mobile_v5_plein_onednn |  |  |  |  |  |  | True | NotImplementedError: (Unimplemented) ConvertPirAttribute2RuntimeAttribute not support [pir::ArrayAttribute<pir::DoubleAttribute>]  (at /paddle/paddle/fluid/framework/new_executor/instruction/onednn/onednn_instruction.cc:116)  |  | PP-OCRv5_mobile_det | latin_PP-OCRv5_mobile_rec |
| mobile_v5_1600 | 0.2 | 3 | 17.36 | 94 | 0.856 | 0.596 |  |  | 1600 | PP-OCRv5_mobile_det | latin_PP-OCRv5_mobile_rec |


## paddle_bench (cpu, threads 8)

- **date** : 2026-11-26 18:00:21
- **split** : val
- **graine** : 42
- **cpu_disponibles** : 8
- **threads** : 8
- **cles_resultat_paddle** : ["doc_preprocessor_res", "dt_polys", "input_path", "model_settings", "page_index", "rec_boxes", "rec_polys", "rec_scores", "rec_texts", "return_word_box", "text_det_params", "text_rec_score_thresh", "text_type", "textline_orientation_angles", "vis_fonts"]
- **visuels** : data/reports/paddle_bench/threads_8
**configs**

| nom | chargement_s | formulaires | temps_moyen_s | boites_moyen | rappel_mots | rappel_mots_valeurs | couverture_valeurs | limite | det | rec |
|---|---|---|---|---|---|---|---|---|---|---|
| medium_plein | 10.4 | 3 | 79.99 | 99 | 0.877 | 0.658 | 0.978 |  |  |  |
| medium_1600 | 0.9 | 3 | 33.02 | 95 | 0.864 | 0.647 | 0.969 | 1600 |  |  |
| mobile_v5_1600 | 0.3 | 3 | 16.02 | 94 | 0.856 | 0.596 | 1.0 | 1600 | PP-OCRv5_mobile_det | latin_PP-OCRv5_mobile_rec |


## paddle_bench (cpu, onnx)

- **date** : 2026-11-26 18:30:15
- **split** : val
- **graine** : 42
- **cpu_disponibles** : 8
- **threads** : 8
- **cles_resultat_paddle** : ["boxes", "elapse", "elapse_list", "img", "scores", "txts", "viser", "word_results"]
- **visuels** : data/reports/paddle_bench/onnx
**configs**

| nom | moteur | version | langue | taille | cote_max | chargement_s | formulaires | temps_moyen_s | boites_moyen | rappel_mots | rappel_mots_valeurs | couverture_valeurs |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| rapid_v6_medium_plein | rapidocr | PP-OCRv6 | ch | medium | 4000 | 1.3 | 3 | 129.5 | 97 | 0.881 | 0.67 | 0.971 |
| rapid_v6_medium_2000 | rapidocr | PP-OCRv6 | ch | medium |  | 0.0 | 3 | 85.52 | 100 | 0.896 | 0.68 | 0.959 |
| rapid_v6_small_2000 | rapidocr | PP-OCRv6 | ch | small |  | 0.0 | 3 | 3.18 | 97 | 0.873 | 0.649 | 0.993 |


## paddle_bench (cpu, retenus_10)

- **date** : 2026-11-26 18:39:19
- **split** : val
- **graine** : 42
- **cpu_disponibles** : 8
- **threads** : 8
- **cles_resultat_paddle** : ["boxes", "elapse", "elapse_list", "img", "scores", "txts", "viser", "word_results"]
- **visuels** : data/reports/paddle_bench/retenus_10
**configs**

| nom | moteur | version | langue | taille | chargement_s | formulaires | temps_moyen_s | boites_moyen | rappel_mots | rappel_mots_valeurs | couverture_valeurs | mots | format_mots | boites | det | rec | limite |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| rapid_v6_small_2000 | rapidocr | PP-OCRv6 | ch | small | 1.6 | 10 | 2.86 | 73 | 0.913 | 0.781 | 0.928 |  |  |  |  |  |  |
| rapid_v6_small_2000_mots | rapidocr | PP-OCRv6 | ch | small | 0.0 | 10 | 2.82 | 270 | 0.922 | 0.797 | 0.83 | True | (('S', 0.99685, [[233, 122], [406, 122], [406, 403], [233, 403]]),) | mot |  |  |  |
| paddle_mobile_v5_1600 |  |  |  |  | 11.3 | 10 | 13.27 | 72 | 0.896 | 0.685 | 0.979 |  |  |  | PP-OCRv5_mobile_det | latin_PP-OCRv5_mobile_rec | 1600 |


## gliner (cpu)

- **date** : 2026-11-26 22:18:17
- **exemples** : 20
- **seuil** : 0.3
- **etiquettes** : first name, last name, date of birth, place of birth, street address, postal code, city, phone number, email address, iban, social security number, identity document number
- **note** : rappel indicatif : valeur ai4privacy contenue dans une prédiction (ou l'inverse), toutes étiquettes, sans correspondance de taxonomie ; la vraie mesure est en K2
**modeles**

| modele | device | chargement_s | temps_moyen_ms | ram_ajoutee_mo | entites_predites | rappel_indicatif | apercus |
|---|---|---|---|---|---|---|---|
| urchade/gliner_multi_pii-v1 | cpu | 57.3 | 161 | 2127 | 30 | 0.635 |  |
| urchade/gliner_multi_pii-v1 (aperçus) |  |  |  |  |  |  | [{"texte": " Nous vous rappelons que votre numéro de téléphone +33 19.411 0528 est enregistré dans notre base de données. Si vous souhaitez mettre à jour vos coordonnées, veuillez nous contacter à noellatev@tutan", "predictions": [{"texte": "+33 19.411 0528", "etiquette": "phone number", "score": 0.999}, {"texte": "noellatev@tutanota.com", "etiquette": "email address", "score": 0.998}]}, {"texte": "À l'attention de Luo Boni Lavicka, veuillez trouver ci-joint la liste des documents requis pour le projet d'histoire de l'architecture des bâtiments civiques, y compris votre CHE-049-243-855 et votre ", "predictions": [{"texte": "CHE-049-243-855", "etiquette": "postal code", "score": 0.775}, {"texte": "O@aol.com", "etiquette": "email address", "score": 0.958}]}, {"texte": "Je suis perdu Mhamed, je ne peux pas trouver le chemin pour rejoindre le groupe de conversation à Oberengstringen. Pouvez-vous m'aider ?", "predictions": [{"texte": "Mhamed", "etiquette": "first name", "score": 0.807}, {"texte": "Oberengstringen", "etiquette": "city", "score": 0.8}]}] |
| fastino/gliner2-privacy-filter-PII-multi | défaut bibliothèque | 52.2 | 150 | 401 | 53 | 0.865 |  |
| fastino/gliner2-privacy-filter-PII-multi (aperçus) |  |  |  |  |  |  | [{"texte": " Nous vous rappelons que votre numéro de téléphone +33 19.411 0528 est enregistré dans notre base de données. Si vous souhaitez mettre à jour vos coordonnées, veuillez nous contacter à noellatev@tutan", "predictions": [{"texte": "+33 19.411 0528", "etiquette": "phone number"}, {"texte": "noellatev@tutanota.com", "etiquette": "email address"}]}, {"texte": "À l'attention de Luo Boni Lavicka, veuillez trouver ci-joint la liste des documents requis pour le projet d'histoire de l'architecture des bâtiments civiques, y compris votre CHE-049-243-855 et votre ", "predictions": [{"texte": "Luo", "etiquette": "first name"}, {"texte": "Lavicka", "etiquette": "last name"}, {"texte": "CHE-049-243-855", "etiquette": "phone number"}, {"texte": "O@aol.com", "etiquette": "email address"}]}, {"texte": "Je suis perdu Mhamed, je ne peux pas trouver le chemin pour rejoindre le groupe de conversation à Oberengstringen. Pouvez-vous m'aider ?", "predictions": [{"texte": "Mhamed", "etiquette": "first name"}, {"texte": "Oberengstringen", "etiquette": "city"}]}] |


## paddle_bench (cpu, seuils_10)

- **date** : 2026-11-26 22:40:39
- **split** : val
- **graine** : 42
- **cpu_disponibles** : 8
- **threads** : 8
- **cles_resultat_paddle** : ["boxes", "elapse", "elapse_list", "img", "scores", "txts", "viser", "word_results"]
- **visuels** : data/reports/paddle_bench/seuils_10
**configs**

| nom | moteur | version | langue | taille | chargement_s | formulaires | temps_moyen_s | boites_moyen | rappel_mots | rappel_mots_valeurs | couverture_valeurs | det_params | cote_max |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| small_ref | rapidocr | PP-OCRv6 | ch | small | 0.8 | 10 | 2.78 | 73 | 0.913 | 0.781 | 0.928 |  |  |
| small_bt03 | rapidocr | PP-OCRv6 | ch | small | 0.0 | 10 | 2.92 | 73 | 0.916 | 0.788 | 0.934 | {"box_thresh": 0.3} |  |
| small_bt03_t02 | rapidocr | PP-OCRv6 | ch | small | 0.0 | 10 | 2.85 | 73 | 0.92 | 0.794 | 0.94 | {"box_thresh": 0.3, "thresh": 0.2} |  |
| small_bt03_u20 | rapidocr | PP-OCRv6 | ch | small | 0.0 | 10 | 2.73 | 73 | 0.927 | 0.806 | 0.936 | {"box_thresh": 0.3, "unclip_ratio": 2.0} |  |
| small_bt02_t02_u20 | rapidocr | PP-OCRv6 | ch | small | 0.0 | 10 | 2.72 | 73 | 0.924 | 0.81 | 0.937 | {"box_thresh": 0.2, "thresh": 0.2, "unclip_ratio": 2.0} |  |
| small_bt03_2500 | rapidocr | PP-OCRv6 | ch | small | 0.0 | 10 | 3.76 | 74 | 0.922 | 0.808 | 0.933 | {"box_thresh": 0.3} | 2500 |


## paddle_bench (cpu, diag_10)

- **date** : 2026-11-26 22:49:50
- **split** : val
- **graine** : 42
- **cpu_disponibles** : 8
- **threads** : 8
- **cles_resultat_paddle** : ["boxes", "elapse", "elapse_list", "img", "scores", "txts", "viser", "word_results"]
- **visuels** : data/reports/paddle_bench/diag_10
**configs**

| nom | moteur | version | langue | taille | det_params | chargement_s | formulaires | temps_moyen_s | boites_moyen | rappel_mots | rappel_mots_valeurs | couverture_valeurs | non_couverts_nb | non_couverts | det_version | det_taille |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| small_bt03_t02 | rapidocr | PP-OCRv6 | ch | small | {"box_thresh": 0.3, "thresh": 0.2} | 1.8 | 10 | 2.86 | 73 | 0.92 | 0.794 | 0.94 | 42 | fr_val_4.jpg:□ ; fr_val_26.jpg:□ ; fr_val_26.jpg:□ ; fr_val_26.jpg:□ ; fr_val_26.jpg:□ ; fr_val_26.jpg:▣ ; fr_val_26.jpg:□ ; fr_val_26.jpg:□ ; fr_val_26.jpg:□ ; fr_val_26.jpg:□ ; fr_val_26.jpg:□ ; fr_val_26.jpg:□ ; fr_val_26.jpg:□ ; fr_val_26.jpg:□ ; fr_val_26.jpg:□ ; fr_val_26.jpg:□ ; fr_val_26.jpg:▣ ; fr_val_26.jpg:▣ ; fr_val_29.jpg:_ ; fr_val_29.jpg:□ ; fr_val_29.jpg:□ ; fr_val_29.jpg:□ ; fr_val_29.jpg:□ ; fr_val_29.jpg:□ ; fr_val_29.jpg:□ ; fr_val_29.jpg:] ; fr_val_29.jpg:□ ; fr_val_29.jpg:□ ; fr_val_29.jpg:□ ; fr_val_29.jpg:□ ; fr_val_29.jpg:□ ; fr_val_29.jpg:□ ; fr_val_29.jpg:□ ; fr_val_29.jpg:□ ; fr_val_29.jpg:□ ; fr_val_29.jpg:□ ; fr_val_29.jpg:□ ; fr_val_29.jpg:□ ; fr_val_29.jpg:□ ; fr_val_29.jpg:□ ; fr_val_29.jpg:□ ; fr_val_29.jpg:□ |  |  |
| hyb_det_v5mobile | rapidocr | PP-OCRv6 | ch | small |  | 0.0 | 10 | 2.26 | 71 | 0.924 | 0.806 | 0.973 | 20 | fr_val_45.jpg:) ; fr_val_26.jpg:□ ; fr_val_26.jpg:□ ; fr_val_26.jpg:□ ; fr_val_26.jpg:□ ; fr_val_26.jpg:□ ; fr_val_26.jpg:□ ; fr_val_26.jpg:□ ; fr_val_26.jpg:□ ; fr_val_29.jpg:com ; fr_val_29.jpg:_ ; fr_val_29.jpg:□ ; fr_val_29.jpg:□ ; fr_val_29.jpg:□ ; fr_val_29.jpg:□ ; fr_val_29.jpg:□ ; fr_val_29.jpg:□ ; fr_val_29.jpg:] ; fr_val_29.jpg:□ ; fr_val_29.jpg:D | PP-OCRv5 | mobile |
| hyb_det_v5mobile_seuils | rapidocr | PP-OCRv6 | ch | small | {"box_thresh": 0.3, "thresh": 0.2} | 0.0 | 10 | 2.19 | 74 | 0.927 | 0.811 | 0.973 | 20 | fr_val_45.jpg:) ; fr_val_26.jpg:□ ; fr_val_26.jpg:□ ; fr_val_26.jpg:□ ; fr_val_26.jpg:□ ; fr_val_26.jpg:□ ; fr_val_26.jpg:□ ; fr_val_26.jpg:□ ; fr_val_26.jpg:□ ; fr_val_29.jpg:com ; fr_val_29.jpg:_ ; fr_val_29.jpg:□ ; fr_val_29.jpg:□ ; fr_val_29.jpg:□ ; fr_val_29.jpg:□ ; fr_val_29.jpg:□ ; fr_val_29.jpg:□ ; fr_val_29.jpg:] ; fr_val_29.jpg:□ ; fr_val_29.jpg:D | PP-OCRv5 | mobile |
| hyb_det_v5server | rapidocr | PP-OCRv6 | ch | small |  | 0.0 | 10 | 13.19 | 82 | 0.923 | 0.807 | 0.942 | 43 | fr_val_45.jpg:) ; fr_val_45.jpg:□ ; fr_val_26.jpg:▣ ; fr_val_26.jpg:□ ; fr_val_26.jpg:▣ ; fr_val_26.jpg:□ ; fr_val_26.jpg:□ ; fr_val_26.jpg:□ ; fr_val_26.jpg:□ ; fr_val_26.jpg:□ ; fr_val_26.jpg:□ ; fr_val_26.jpg:□ ; fr_val_26.jpg:□ ; fr_val_26.jpg:□ ; fr_val_26.jpg:□ ; fr_val_26.jpg:□ ; fr_val_26.jpg:▣ ; fr_val_26.jpg:▣ ; fr_val_26.jpg:▣ ; fr_val_26.jpg:□ ; fr_val_29.jpg:français ; fr_val_29.jpg:katell@hotmail. ; fr_val_29.jpg:com ; fr_val_29.jpg:_ ; fr_val_29.jpg:□ ; fr_val_29.jpg:□ ; fr_val_29.jpg:□ ; fr_val_29.jpg:□ ; fr_val_29.jpg:□ ; fr_val_29.jpg:□ ; fr_val_29.jpg:] ; fr_val_29.jpg:□ ; fr_val_29.jpg:□ ; fr_val_29.jpg:□ ; fr_val_29.jpg:Richard ; fr_val_29.jpg:19931010 ; fr_val_29.jpg:Lille ; fr_val_29.jpg:□ ; fr_val_29.jpg:Alain ; fr_val_29.jpg:012 392032 ; fr_val_29.jpg:□ ; fr_val_29.jpg:□ ; fr_val_16.jpg:□ | PP-OCRv5 | server |

