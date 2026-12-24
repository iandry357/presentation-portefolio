"""Banc hors ligne (X2) : relance l'extraction sur les captures (captures/<jour>/*.json + HTML) et affiche, par
capture, le site, la source de la description, sa longueur, la cohérence du titre et la durée. N'écrit rien.
  python extraire_captures.py                    toutes les captures
  python extraire_captures.py --jour 2026-12-22  un seul jour
  python extraire_captures.py --apercu 300       début de chaque description et titre de la page"""
import argparse
import gzip
import time
from collections import Counter

import common
import fetch

# --- Paramètres configurables ---
LARGEUR_SITE = 24
MARQUE_SUSPECT = "  <- a verifier"


def lire_html(chemin):
    if chemin.suffix == ".gz":
        return gzip.decompress(chemin.read_bytes()).decode("utf-8")
    return chemin.read_text(encoding="utf-8")


def captures(jour=None):
    """(métadonnées, chemin du HTML) de chaque capture dont le HTML existe encore."""
    if jour:
        dossiers = [common.DOSSIER_CAPTURES / jour]
    else:
        dossiers = sorted(d for d in common.DOSSIER_CAPTURES.iterdir() if d.is_dir())
    for dossier in dossiers:
        for chemin_meta in sorted(dossier.glob("*.json")):
            meta = common.lire_json(chemin_meta)
            if not meta or not meta.get("fichier_html"):
                continue
            chemin_html = dossier / meta["fichier_html"]
            if chemin_html.is_file():
                yield meta, chemin_html


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--jour", help="AAAA-MM-JJ (défaut : tous les jours)")
    parser.add_argument("--apercu", type=int, default=0, help="caractères de description affichés par capture")
    args = parser.parse_args()
    if not common.DOSSIER_CAPTURES.is_dir():
        raise SystemExit(f"Aucune capture dans {common.DOSSIER_CAPTURES}")

    debut = time.perf_counter()
    sources, suspectes, expirees, n = Counter(), 0, 0, 0
    print(f"{'capture':<30} {'site':<{LARGEUR_SITE}} {'rattach.':<12} {'source':<11} {'long.':>6} {'page':>6} "
          f"{'titre':>5} {'s':>5} {'exp.':>4}")
    for meta, chemin in captures(args.jour):
        t0 = time.perf_counter()
        titre = meta.get("titre_carte") or meta.get("titre_onglet") or ""
        a = fetch.analyser_html(lire_html(chemin), titre, meta.get("url_finale", ""))
        duree = time.perf_counter() - t0
        site = common.hote(meta.get("url_finale", ""))[:LARGEUR_SITE]
        suspect = a["longueur_description"] < common.MIN_DESCRIPTION or not a["titre_coherent"]
        suspectes += suspect
        expirees += bool(a["offre_expiree"])
        sources[a["source_description"] or "vide"] += 1
        n += 1
        print(f"{chemin.name.split('.')[0]:<30} {site:<{LARGEUR_SITE}} {meta.get('rattachement', ''):<12} "
              f"{a['source_description'] or '-':<11} {a['longueur_description']:>6} {len(a['texte_page']):>6} "
              f"{a['score_titre']:>5.2f} {duree:>5.1f} {'oui' if a['offre_expiree'] else '':>4}"
              f"{MARQUE_SUSPECT if suspect else ''}")
        if args.apercu:
            if a["offre_expiree"]:
                print(f"    expirée : « {a['offre_expiree']} »")
            print(f"    titre page : {a['titre_page']}")
            print(f"    {a['description'][:args.apercu]}")

    print(f"\n{n} captures | sources : {dict(sources)} | à vérifier : {suspectes} | expirées : {expirees} | "
          f"{time.perf_counter() - debut:.1f} s")


if __name__ == "__main__":
    main()