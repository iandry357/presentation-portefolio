# K4d — Seconde passe guidée par le contrôle (train)

Date 2026-12-04 14:39:37 ; train : 149 formulaires, 1268 valeurs sensibles (1223 hors bruit) ; val non remesuré. Rendu au couple de référence (marge x 24 px, X = 0.9) ; alertes retenues réalignées sur les mots relus avec la même marge. Critère : fuite relue en baisse par rapport à V0, sur-masquage ≤ V0 + 0.01, clés liées touchées ≤ V0 + 0.01. Hors bruit = hors formulaires xfund_fr_train_3, xfund_fr_train_7, xfund_fr_train_53, xfund_fr_train_90 (fuites dues à l'annotation, backlog 28).

| variante | sélection | alertes retenues | zones ajoutées / page | pages modifiées | fuite relue (n) | IC 95 % | fuite relue hors bruit (n) | fuite par couverture (n) | sur-masquage (n) | clés liées touchées | autre texte touché | critère |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| V0 | aucune | 0 | 0.0 | 0 | 0.0197 (25) | [0.0134, 0.0289] | 0.0106 (13) | 0.0521 (66) | 0.1331 (115) | 0.058 | 0.0642 | référence |
| V1 | toutes | 629 | 4.75 | 126 | 0.0142 (18) | [0.009, 0.0223] | 0.0049 (6) | 0.0402 (51) | 0.1759 (152) | 0.1243 | 0.0826 | non tenu |
| V2 | adjacentes | 204 | 1.54 | 90 | 0.0189 (24) | [0.0128, 0.028] | 0.0098 (12) | 0.0442 (56) | 0.1331 (115) | 0.0861 | 0.0704 | non tenu |
| V3 | regles | 86 | 0.6 | 59 | 0.0189 (24) | [0.0128, 0.028] | 0.0098 (12) | 0.0473 (60) | 0.1412 (122) | 0.0741 | 0.0692 | non tenu |
| V4-0.1 | score {'score_min': 0.1} | 437 | 3.32 | 114 | 0.0142 (18) | [0.009, 0.0223] | 0.0049 (6) | 0.041 (52) | 0.1725 (149) | 0.1064 | 0.077 | non tenu |
| V4-0.3 | score {'score_min': 0.3} | 242 | 1.86 | 97 | 0.0174 (22) | [0.0115, 0.0261] | 0.0082 (10) | 0.045 (57) | 0.1632 (141) | 0.0882 | 0.072 | non tenu |
| V4-0.5 | score {'score_min': 0.5} | 183 | 1.38 | 87 | 0.0181 (23) | [0.0121, 0.0271] | 0.009 (11) | 0.045 (57) | 0.1574 (136) | 0.0828 | 0.0715 | non tenu |
| V4-0.7 | score {'score_min': 0.7} | 132 | 0.96 | 75 | 0.0181 (23) | [0.0121, 0.0271] | 0.009 (11) | 0.0465 (59) | 0.1481 (128) | 0.0796 | 0.0702 | non tenu |
