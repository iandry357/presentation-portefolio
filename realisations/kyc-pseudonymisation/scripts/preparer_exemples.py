"""
Exemples de la démo publique (K5a) : formulaires XFUND val (CC BY-NC-SA 4.0, données synthétiques).

Étapes :
    copier       images de EXEMPLES -> data/exemples/ + manifeste.json (lu par le service, monté en lecture seule)
    precalculer  appelle le service LOCAL (même code et même CPU qu'en production) pour chaque exemple et écrit
                 data/exemples_prets/<id>.png (image pseudonymisée), <id>.json (entités, contrôle, temps) et index.json ;
                 ces fichiers seront copiés vers le frontend en K5c (résultats affichés sans réveiller OVH)

Bibliothèque standard seulement : lancé avec le Python de Windows, service local démarré (docker compose up).
Le jeton est lu dans ../.env (KYC_JETON_SERVICE) ou dans l'environnement ; il n'est jamais affiché.

    python scripts\\preparer_exemples.py copier
    python scripts\\preparer_exemples.py precalculer
"""
import argparse
import base64
import csv
import json
import os
import shutil
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

# ===================== Paramètres =====================
ROOT = Path(__file__).resolve().parents[1]
# Choix provisoire (2026-12-10), à revoir sur les rendus : 4 manuscrits, 4 imprimés ; fr_val_19 (manuscrit) et
# fr_val_33 (imprimé, chiffres en cases) gardent des fuites relues en K3 (message « mesure honnête des fuites »)
EXEMPLES = ["fr_val_0", "fr_val_3", "fr_val_8", "fr_val_19",
            "fr_val_2", "fr_val_5", "fr_val_11", "fr_val_33"]
SOURCE_IMAGES = ROOT / "data" / "raw" / "xfund" / "images" / "fr.val"
EXTENSION = ".jpg"
ECRITURE_CSV = ROOT / "pipeline" / "annotations" / "ecriture_formulaires_v1.csv"
SORTIE_EXEMPLES = ROOT / "data" / "exemples"
SORTIE_PRETS = ROOT / "data" / "exemples_prets"
MANIFESTE = "manifeste.json"                      # même nom que EXEMPLES_MANIFESTE (ml/config.py)
FICHIER_ENV = ROOT / ".env"
JETON_ENV = "KYC_JETON_SERVICE"
JETON_ENTETE = "X-Kyc-Jeton"
SERVICE_URL = os.environ.get("KYC_SERVICE_URL", "http://localhost:8010")
CONTROLE = True
TIMEOUT_S = 180
# ======================================================


def _ecritures() -> dict[str, str]:
    with open(ECRITURE_CSV, encoding="utf-8-sig", newline="") as f:     # CSV écrit avec BOM
        return {Path(r["image"]).stem: r["ecriture"] for r in csv.DictReader(f, delimiter=";")}


def copier() -> None:
    ecritures = _ecritures()
    SORTIE_EXEMPLES.mkdir(parents=True, exist_ok=True)
    manifeste = []
    for ident in EXEMPLES:
        source = SOURCE_IMAGES / f"{ident}{EXTENSION}"
        if not source.is_file():
            sys.exit(f"[ERREUR] image absente : {source}")
        if ecritures.get(ident) not in {"manuscrit", "imprime"}:
            sys.exit(f"[ERREUR] écriture inconnue pour {ident} dans {ECRITURE_CSV.name}")
        shutil.copy2(source, SORTIE_EXEMPLES / source.name)
        manifeste.append({"id": ident, "fichier": source.name, "ecriture": ecritures[ident]})
        print(f"  {ident:<10} {ecritures[ident]}")
    (SORTIE_EXEMPLES / MANIFESTE).write_text(json.dumps(manifeste, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[copier] {len(manifeste)} exemples -> {SORTIE_EXEMPLES}")


def _jeton() -> str:
    jeton = os.environ.get(JETON_ENV, "").strip()
    if not jeton and FICHIER_ENV.is_file():
        for ligne in FICHIER_ENV.read_text(encoding="utf-8").splitlines():
            cle, _, valeur = ligne.partition("=")
            if cle.strip() == JETON_ENV:
                jeton = valeur.strip().strip('"').strip("'")
    if not jeton:
        sys.exit(f"[ERREUR] {JETON_ENV} absent de l'environnement et de {FICHIER_ENV}")
    return jeton


def _appel(chemin: str, jeton: str, donnees: dict | None = None) -> dict:
    corps = urllib.parse.urlencode(donnees).encode("ascii") if donnees is not None else None
    requete = urllib.request.Request(f"{SERVICE_URL}{chemin}", data=corps, headers={JETON_ENTETE: jeton},
                                     method="POST" if corps is not None else "GET")
    try:
        with urllib.request.urlopen(requete, timeout=TIMEOUT_S) as reponse:
            return json.loads(reponse.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        sys.exit(f"[ERREUR] {chemin} : HTTP {e.code} {e.read().decode('utf-8', 'replace')[:200]}")
    except urllib.error.URLError as e:
        sys.exit(f"[ERREUR] service injoignable sur {SERVICE_URL} : {e.reason}")


def precalculer() -> None:
    jeton = _jeton()
    connus = {e["id"]: e["ecriture"] for e in _appel("/exemples", jeton)["exemples"]}
    manquants = [i for i in EXEMPLES if i not in connus]
    if manquants:
        sys.exit(f"[ERREUR] exemples inconnus du service (copier, puis redémarrer le service) : {manquants}")

    SORTIE_PRETS.mkdir(parents=True, exist_ok=True)
    index = []
    for ident in EXEMPLES:
        r = _appel(f"/exemples/{ident}/pseudonymiser", jeton, {"controle": str(CONTROLE).lower()})
        (SORTIE_PRETS / f"{ident}.png").write_bytes(base64.b64decode(r.pop("image_png_base64")))
        (SORTIE_PRETS / f"{ident}.json").write_text(json.dumps(r, ensure_ascii=False, indent=2), encoding="utf-8")
        alertes = r["controle"]["alertes"] if r.get("controle") else None
        index.append({"id": ident, "ecriture": connus[ident], "largeur": r["largeur"], "hauteur": r["hauteur"],
                      "entites": len(r["entites"]), "alertes": alertes, "total_s": r["temps"].get("total_s")})
        print(f"  {ident:<10} {connus[ident]:<9} entités {len(r['entites']):>3}  alertes {alertes}  "
              f"{r['temps'].get('total_s')} s")
    (SORTIE_PRETS / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[precalculer] {len(index)} exemples -> {SORTIE_PRETS}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Exemples de la démo publique KYC (K5a)")
    parser.add_argument("etape", choices=["copier", "precalculer"])
    {"copier": copier, "precalculer": precalculer}[parser.parse_args().etape]()
