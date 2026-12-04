"""
K3c — Lexique des clés de formulaire pour les règles de mise en page (ml/detection/lexique_cles_v1.yaml).

Contenu (intitulés de clés seulement, jamais de valeurs) :
  generiques  mots-clés de scripts/aide_annotation_xfund.py (REGLES : type, motif, statut, code)
  cles        clés XFUND présentes dans train (cles_xfund_v1.csv, occurrences_train > 0) -> statut, code ;
              les clés propres à val sont exclues (décision D1 de K3)
Affiche la part des occurrences de clés de val déjà couvertes par les clés de train (E3).

Usage (depuis realisations\\kyc-pseudonymisation\\scripts ; pipeline/ monté en lecture seule) :
  docker compose run --rm explore python scripts/construire_lexique.py
"""
import time
from collections import Counter
from pathlib import Path

import yaml

from aide_annotation_xfund import REGLES
from pipeline.config import CLES_CSV, TAXONOMIE_VERSION
from pipeline.transformation.xfund import lire_csv

# ===================== Paramètres =====================
ROOT = Path(__file__).resolve().parents[1]
SORTIE = ROOT / "ml" / "detection" / f"lexique_cles_v{TAXONOMIE_VERSION}.yaml"
# ======================================================


def main():
    lignes = lire_csv(CLES_CSV)
    train = sorted((l for l in lignes if int(l["occurrences_train"] or 0) > 0 and l["statut"]),
                   key=lambda l: l["cle_normalisee"])
    cles = {l["cle_normalisee"]: {"statut": l["statut"], "code": l["code"] or None} for l in train}

    occ_val = sum(int(l["occurrences_val"] or 0) for l in lignes)
    occ_val_connues = sum(int(l["occurrences_val"] or 0) for l in lignes if l["cle_normalisee"] in cles)
    cles_val = [l for l in lignes if int(l["occurrences_val"] or 0) > 0]
    cles_val_connues = [l for l in cles_val if l["cle_normalisee"] in cles]

    lexique = {
        "version": TAXONOMIE_VERSION,
        "genere": time.strftime("%Y-%m-%d"),
        "source": "scripts/construire_lexique.py : REGLES de scripts/aide_annotation_xfund.py + clés vues dans "
                  "XFUND train (pipeline/annotations/cles_xfund_v1.csv)",
        "generiques": [{"type": t, "motif": m, "statut": s, "code": c or None} for t, m, s, c in REGLES],
        "cles": cles,
    }
    SORTIE.write_text(yaml.safe_dump(lexique, allow_unicode=True, sort_keys=False, width=120), encoding="utf-8")

    print(f"Lexique écrit : {SORTIE}")
    print(f"  génériques : {len(REGLES)} ; clés train : {len(cles)} {dict(Counter(d['statut'] for d in cles.values()))}")
    print(f"  E3 : clés de val connues de train : {len(cles_val_connues)} / {len(cles_val)} distinctes, "
          f"{occ_val_connues} / {occ_val} occurrences ({occ_val_connues / occ_val:.1%})" if occ_val else "")


if __name__ == "__main__":
    main()
