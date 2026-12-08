"""
Purge des données locales dérivées (cahier section 2, « Aides d'annotation », 2026-12-08) : tout fichier des dossiers
CIBLES de data/ vit DUREE_VIE_JOURS jours après sa dernière modification, puis il est supprimé. Ces fichiers contiennent
le texte des formulaires (aides d'annotation, jeux au format unique, caches OCR et de détection, rendus, diagnostics) ;
tous sont régénérables (pipeline/ puis bancs), les décisions d'annotation restent versionnées dans pipeline/annotations/.
Jamais touchés : jeu source, modèles, tables chiffrées (EXCLUS).

Par défaut : simulation (fichiers expirés et prochaine échéance par dossier). --appliquer : suppression effective,
puis dossiers devenus vides. Bibliothèque standard seulement.
  docker compose run --rm explore python scripts/purger_donnees.py
  docker compose run --rm explore python scripts/purger_donnees.py --detail
  docker compose run --rm explore python scripts/purger_donnees.py --appliquer
"""
import argparse
import sys
import time
from datetime import datetime
from pathlib import Path

# ===================== Paramètres =====================
DUREE_VIE_JOURS = 183
DATA_DIR = Path(__file__).resolve().parent.parent / "data"
CIBLES = ["annotation_aide", "annotations", "ocr", "predictions", "rendus", "reports"]
EXCLUS = ["raw", "modeles", "inspection_paddlex", "tables"]
APERCU_MAX = 10          # fichiers expirés affichés par dossier sans --detail
# ======================================================

SECONDES_PAR_JOUR = 86_400


def _date(horodatage: float) -> str:
    return datetime.fromtimestamp(horodatage).strftime("%Y-%m-%d")


def _taille(octets: int) -> str:
    for unite in ("o", "Ko", "Mo", "Go"):
        if octets < 1024 or unite == "Go":
            return f"{octets:.0f} {unite}" if unite == "o" else f"{octets:.1f} {unite}"
        octets /= 1024
    return f"{octets} o"


def _verifier_parametres() -> None:
    communs = set(CIBLES) & set(EXCLUS)
    if communs:
        raise SystemExit(f"Paramètres incohérents : {sorted(communs)} à la fois dans CIBLES et EXCLUS")
    for nom in CIBLES:
        if not nom or "/" in nom or "\\" in nom or nom in (".", ".."):
            raise SystemExit(f"Cible invalide : {nom!r} (nom de dossier direct de data/ attendu)")


def _autorise(chemin: Path, racine: Path) -> bool:
    """Fichier ordinaire (pas un lien), sous data/<cible>/, hors dossiers exclus."""
    if chemin.is_symlink() or not chemin.is_file():
        return False
    try:
        relatif = chemin.resolve().relative_to(DATA_DIR.resolve())
    except ValueError:
        return False
    parties = relatif.parts
    return (len(parties) >= 2 and parties[0] == racine.name and parties[0] in CIBLES
            and not any(p in EXCLUS for p in parties))


def _supprimer_dossiers_vides(racine: Path) -> int:
    supprimes = 0
    for dossier in sorted((d for d in racine.rglob("*") if d.is_dir() and not d.is_symlink()),
                          key=lambda d: len(d.parts), reverse=True):
        try:
            dossier.rmdir()
            supprimes += 1
        except OSError:
            pass
    return supprimes


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--appliquer", action="store_true", help="supprimer réellement (défaut : simulation)")
    parser.add_argument("--detail", action="store_true", help="lister tous les fichiers expirés")
    args = parser.parse_args()

    _verifier_parametres()
    if not DATA_DIR.is_dir():
        print(f"Dossier de données introuvable : {DATA_DIR}", file=sys.stderr)
        return 1

    maintenant = time.time()
    duree = DUREE_VIE_JOURS * SECONDES_PAR_JOUR
    mode = "SUPPRESSION" if args.appliquer else "SIMULATION"
    print(f"=== Purge des données dérivées ({mode}) — durée de vie {DUREE_VIE_JOURS} jours, "
          f"date du jour {_date(maintenant)} ===")
    print(f"Données : {DATA_DIR}")
    print(f"Jamais touchés : {', '.join(EXCLUS)}\n")

    total_expires, total_octets, total_erreurs = 0, 0, 0
    for nom in CIBLES:
        racine = DATA_DIR / nom
        if not racine.is_dir():
            print(f"[{nom}] absent")
            continue
        fichiers = [f for f in racine.rglob("*") if _autorise(f, racine)]
        expires, prochaine = [], None
        for f in fichiers:
            echeance = f.stat().st_mtime + duree
            if echeance <= maintenant:
                expires.append((f, f.stat().st_mtime, f.stat().st_size))
            elif prochaine is None or echeance < prochaine:
                prochaine = echeance
        octets = sum(t for _, _, t in expires)
        suite = f", prochaine échéance {_date(prochaine)}" if prochaine is not None else ""
        print(f"[{nom}] {len(fichiers)} fichiers, {len(expires)} expirés ({_taille(octets)}){suite}")

        expires.sort(key=lambda e: e[1])
        for f, mtime, _ in (expires if args.detail else expires[:APERCU_MAX]):
            print(f"    {f.relative_to(DATA_DIR).as_posix()}  (modifié le {_date(mtime)})")
        if not args.detail and len(expires) > APERCU_MAX:
            print(f"    … {len(expires) - APERCU_MAX} autres (--detail pour tout lister)")

        if args.appliquer and expires:
            for f, _, _ in expires:
                try:
                    f.unlink()
                except OSError as e:
                    total_erreurs += 1
                    print(f"    ERREUR {f.relative_to(DATA_DIR).as_posix()} : {e}", file=sys.stderr)
            vides = _supprimer_dossiers_vides(racine)
            if vides:
                print(f"    {vides} dossiers vides supprimés")
        total_expires += len(expires)
        total_octets += octets

    verbe = "supprimés" if args.appliquer else "à supprimer"
    print(f"\nTotal : {total_expires} fichiers {verbe} ({_taille(total_octets)})"
          + (f", {total_erreurs} erreurs" if total_erreurs else ""))
    if not args.appliquer and total_expires:
        print("Relancer avec --appliquer pour supprimer.")
    return 1 if total_erreurs else 0


if __name__ == "__main__":
    sys.exit(main())
