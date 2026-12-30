# Pilote de couverture — lancement quotidien

Parcours d'une journée : run Top Offres, captures des offres intéressantes depuis le Top du jour, `run_all.bat`,
lecture des analyses, candidature à une ou deux offres. Tout reste en local (cahier : `_docs-local/specs/pilot-coverage.md`).

## 0. Prérequis (une fois)

- `.venv` du pilote installé (`README.md`, section Installation), `.env` rempli, `input/profil.json` présent
  (`python exporter_profil.py`, à relancer quand les expériences ou les cibles changent).
- Extension chargée dans Edge : `edge://extensions` > Mode développeur > « Charger l'extension décompressée » >
  `pilot_coverage\extension\` ; jeton saisi dans le popup > « Options (jeton) ».
- Docker Desktop et Ollama lancés ; `gemma4:e4b` installé (`ollama list`), sur le GPU (`ollama ps` : `100% GPU`).

## 1. Run Top Offres (après la collecte de 12h, à partir de 14h)

```bat
"C:\Users\iandr\Documents\EXP\exp 2.0\projet cv\presentation-portefolio\realisations\top-offres\scripts\run_quotidien.bat" --pause
```

Attendu : verdict `succes` (environ 9 minutes pour 170 offres). Détails et dépannage :
`realisations/top-offres/GUIDE_LANCEMENT_ET_MISE_A_JOUR.md`.

## 2. Service de capture et frontend local (deux fenêtres Cmder, à laisser ouvertes)

```bat
"C:\Users\iandr\Documents\EXP\exp 2.0\projet cv\presentation-portefolio\pilot_coverage\service_capture.bat"
```

```bat
cd /d "C:\Users\iandr\Documents\EXP\exp 2.0\projet cv\presentation-portefolio\frontend"
npx next dev --webpack -p 3005
```

Le service écoute sur `127.0.0.1:8765`. Dans Edge : `http://localhost:3005/realisations/top-offres`, code d'accès
saisi sur ce domaine, onglet **Top du jour** (accès privé). Les badges de l'extension (Capturé, Scoré, Avis…)
apparaissent sur les cartes.

## 3. Captures

Pour chaque offre qui t'intéresse :

1. « Voir l'offre » depuis la carte (Top du jour ou onglet Entreprises) : l'onglet ouvert est rattaché à l'offre,
   redirections des alertes e-mail comprises.
2. Popup de l'extension > **Capturer** : retour immédiat (source de la description, longueur, offre expirée,
   alerte de règle en échec).
3. **Avis à l'aveugle** dans le popup (recommandation, score, commentaire), avant de voir l'analyse.

Offres France Travail : description lue dans BigQuery, sinon par l'API ; repli sur la page pour une offre partenaire.

## 4. Traitement : `run_all.bat`

```bat
cd /d "C:\Users\iandr\Documents\EXP\exp 2.0\projet cv\presentation-portefolio\pilot_coverage"
call .venv\Scripts\activate.bat
run_all.bat
```

Traite les captures non encore traitées, tous jours confondus (règles, Extracteur + Parser, Analyste) ; environ 22 s
par offre. Sorties : `output/descriptions/<jour>/`, `output/descriptions_<date>.csv`, lot archivé dans
`output/lots/`. Les badges passent à « Scoré » après rechargement de la page du Top.
Le tableau de suivi (`report.py`, section 7) s'affiche à la fin du lot (`RAPPORT=1` en tête de `run_all.bat`).

## 5. Lecture et avis corrigé

Popup > **Avis** (ou badge « Scoré ») : onglets Analyse / Description / Détails, filtres par titre, entreprise et
score. Relire l'analyse et l'orientation, puis donner l'**avis corrigé** (note et commentaire) : c'est ce qui servira
à régler la consigne de l'Analyste.

## 6. Candidature (une ou deux offres)

Choisir une ou deux offres dans la page d'avis (filtre par score, recommandation forte) et postuler sur le site de
l'offre. L'orientation de l'Analyste (angle, éléments à mettre en avant, points à préparer) sert pour le CV et la
lettre. Le passage par les brouillons de `/jobs` sera revu à la fusion avec la production.

## 7. Suivi

Popup > **Suivi**, ou en console :

```bat
python report.py
```

Jours d'utilisation, captures par jour, rattachement, extraction par site, couverture, durées, accord entre tes avis
et l'Analyste. Critère principal du passage en officiel : le nombre de jours d'utilisation réelle.

## Dépannage

| Symptôme | Piste |
|---|---|
| Badges absents, clic non relayé, onglet non rattaché | Après toute modification de l'extension : la recharger dans `edge://extensions`, puis recharger la page du Top |
| Capture refusée (403) | Jeton absent ou différent : popup > « Options (jeton) » |
| « Aucun rattachement » | Onglet ouvert hors de la carte : choisir l'offre dans la liste du popup |
| « Règle du site en échec » | Page pas entièrement chargée : recharger la page de l'offre, puis recapturer |
| `run_all.bat` très lent (≈ 100 s par offre) | Modèle sur le CPU : `ollama ps`, redémarrer complètement Ollama |
| `Profil absent ou vide` | `python exporter_profil.py` |
| Analyse à refaire (consigne ou profil changé) | `python traiter_captures.py --forcer` (ou `--jour AAAA-MM-JJ`) |