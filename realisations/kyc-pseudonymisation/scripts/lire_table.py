"""
Réidentification hors ligne (K4b) : déchiffre et affiche la table de correspondance d'un dossier.
Usage local uniquement (aucune route d'API) ; la sortie contient des données personnelles en clair.

Clé lue dans KYC_CLE_TABLE, tables dans KYC_TABLES_DIR (défaut : data/tables/).
  docker compose run --rm -e KYC_CLE_TABLE explore python scripts/lire_table.py --dossier <identifiant>
  docker compose run --rm -e KYC_CLE_TABLE explore python scripts/lire_table.py --dossier <identifiant> --json
"""
import argparse
import json
import sys

from ml.pseudonymisation import ErreurTable, charger, chemin_table, cle_depuis_env

# ===================== Paramètres =====================
SEPARATEUR_VARIANTES = " | "
# ======================================================


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dossier", required=True, help="identifiant du dossier")
    parser.add_argument("--repertoire", default=None, help="dossier des tables (défaut : KYC_TABLES_DIR ou data/tables)")
    parser.add_argument("--json", action="store_true", help="table brute en JSON")
    args = parser.parse_args()

    try:
        table = charger(args.dossier, cle_depuis_env(), args.repertoire)
    except ErreurTable as e:
        print(f"Erreur : {e}", file=sys.stderr)
        return 1
    if table is None:
        print(f"Aucune table : {chemin_table(args.dossier, args.repertoire)}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(table, ensure_ascii=False, indent=2))
        return 0
    print(f"Dossier {args.dossier} — table v{table['version']}, taxonomie v{table['taxonomie']}, "
          f"{len(table['entrees'])} pseudonymes")
    largeur = max((len(e["pseudonyme"]) for e in table["entrees"]), default=0)
    for e in sorted(table["entrees"], key=lambda e: (e["code"], int(e["pseudonyme"].rsplit("_", 1)[-1])
                                                     if e["pseudonyme"].rsplit("_", 1)[-1].isdigit() else 0)):
        print(f"{e['pseudonyme']:<{largeur}}  {e['famille']:<11}  {SEPARATEUR_VARIANTES.join(e['variantes'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
