"""
K3c E1 — contrôle ponctuel (lecture seule) : pour des valeurs sensibles qui fuient une fois l'extension active, retrouve
la clé non sensible dont la valeur étendue les recouvre, la rangée de la ligne étendue (où est la clé sensible, est-elle
reconnue ?) et les détections GLiNER (au seuil de service) que la règle [3] retire sur cette ligne.

Usage (depuis realisations\\kyc-pseudonymisation\\scripts) :
  docker compose run --rm explore python scripts/diagnostic_extension.py
"""
import json
from pathlib import Path

from ml.config import GLINER_MODELE, GLINER_SEUIL
from ml.detection.cles import charger_lexique
from ml.detection.mise_en_page import _extension, cle_en_tete

# ===================== Paramètres =====================
ROOT = Path(__file__).resolve().parents[1]
OCR_DIR = ROOT / "data" / "ocr" / "k3" / "train"
PREDICTIONS_DIR = ROOT / "data" / "predictions" / "k3" / GLINER_MODELE / "train"
CAS = {                                  # formulaire -> valeurs suivies (texte lu par l'OCR, casse ignorée)
    "fr_train_76": ["Luna", "paris"],
    "fr_train_93": ["Léa"],
    "fr_train_101": ["paris"],
    "fr_train_46": ["234"],
}
# ======================================================


def _boite(b) -> str:
    return "[" + ", ".join(f"{v:.0f}" for v in b) + "]"


def _reconnue(texte: str, lexique: dict) -> str:
    trouve = cle_en_tete(texte, lexique)
    return f"clé {trouve[1][0]} ({trouve[1][2]}) « {texte[:trouve[0]]} »" if trouve else "pas de clé reconnue"


def main():
    lexique = charger_lexique()
    for image, valeurs in CAS.items():
        doc = json.loads((OCR_DIR / f"{image}.json").read_text(encoding="utf-8"))
        gliner = [g for g in json.loads((PREDICTIONS_DIR / f"{image}.json").read_text(encoding="utf-8"))["detections"]
                  if g["score"] >= GLINER_SEUIL]
        lignes, texte = doc["lignes"], doc["texte"]
        trouvees = set()
        print(f"\n===================== {image} =====================")
        for i, l in enumerate(lignes):
            trouve = cle_en_tete(l["texte"], lexique)
            if not trouve or trouve[1][0] != "non_sensible":
                continue
            fin_cle = trouve[0]
            x0, _, x1, _ = l["boite"]
            x_fin_cle = x0 + (x1 - x0) * fin_cle / max(1, len(l["texte"]))
            for debut, fin in _extension(lignes, i, fin_cle, lexique):
                suivies = [v for v in valeurs if v.lower() in texte[debut:fin].lower()]
                if not suivies:
                    continue
                trouvees.update(suivies)
                j = next(k for k, m in enumerate(lignes) if m["debut"] <= debut < m["fin"] + 1)
                e = lignes[j]
                print(f"\n--- valeur(s) {suivies}")
                print(f"  clé non sensible  : « {l['texte']} » boîte {_boite(l['boite'])} rangée {l['rangee']} "
                      f"; fin de clé x ≈ {x_fin_cle:.0f} ; {_reconnue(l['texte'], lexique)}")
                print(f"  ligne étendue     : « {e['texte']} » boîte {_boite(e['boite'])} rangée {e['rangee']} "
                      f"(écart à la clé : {j - i} lignes)")
                print("  rangée de la ligne étendue :")
                for m in lignes:
                    if m["rangee"] == e["rangee"]:
                        repere = "  <== étendue" if m is e else ""
                        print(f"    « {m['texte']} » boîte {_boite(m['boite'])} ; {_reconnue(m['texte'], lexique)}{repere}")
                retirees = [g for g in gliner if g["debut"] < fin and g["fin"] > debut and g["source"].startswith("gliner:")]
                print("  GLiNER sur la ligne étendue (retirées si recouvrement ≥ 0,5) :")
                for g in retirees or [None]:
                    print(f"    {g['code']} « {g['texte']} » score {g['score']:.3f}" if g else "    aucune")
        for v in valeurs:
            if v not in trouvees:
                print(f"\n--- valeur « {v} » : dans aucune valeur étendue (retrait par une autre voie)")


if __name__ == "__main__":
    main()
