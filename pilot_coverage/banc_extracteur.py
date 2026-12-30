"""Banc de l'Extracteur et du Parser (X4) sur les captures : texte de page recalculé depuis les .html et .html.gz.
Offres écartées (common.offre_sans_llm : description déjà obtenue par l'API France Travail) : ni analysées, ni
envoyées au LLM, comptées en fin de passe.
  python banc_extracteur.py --mesure               sans LLM : longueurs avant et après coupure, par capture et par
                                                   site ; encart entreprise LinkedIn gardé ou non
  python banc_extracteur.py                        Extracteur + Parser sur toutes les captures (choix normal de la
                                                   description : règles fiables d'abord)
  python banc_extracteur.py --llm-seul             description toujours prise par les ancres du LLM : mesure de
                                                   l'Extracteur ; les captures à règles fiables servent de référence
  python banc_extracteur.py --jour 2026-12-24 --limite 3
Complétude : part des captures à règles fiables dont la description LLM fait au moins SEUIL_COMPLETE fois celle des
règles. Sortie (passe complète) : output/banc_extracteur_<AAAA-MM-JJ_HH-MM>[_llm-seul].csv et un JSON par capture
dans le dossier du même nom (local, hors Git : données personnelles possibles)."""
import argparse
import csv
import statistics
import time
from collections import defaultdict
from datetime import datetime

import agents_extraction
import common
import extraction_sites
import fetch
import llm_client
from extraire_captures import captures, lire_html

# --- Paramètres configurables ---
LARGEUR_SITE = 24
SEUIL_COMPLETE = 0.8  # description LLM / description des règles fiables : au-dessus, description jugée complète
MARQUEURS_ENTREPRISE = {"linkedin.com": ["À propos de l’entreprise", "About the company"]}  # contrôle de --mesure
COLONNES_CSV = ["capture", "site", "longueur_page", "longueur_coupee", "longueur_envoyee", "plafond_atteint",
                "source_regles", "longueur_regles", "mode_ancres", "longueur_llm", "ratio_llm_regles",
                "source_description", "longueur_description", "a_verifier", "offre_expiree", "origine_expiree",
                "phrase_expiree", "entreprise_carte", "entreprise_llm", "duree_extracteur_s", "duree_parser_s",
                "tokens_entree_extracteur", "tokens_sortie_extracteur", "tokens_entree_parser", "tokens_sortie_parser",
                "erreurs"]


def _a_traiter(jour, limite, compteur):
    """Captures du banc sans les offres écartées (compteur['ecartees']) ; la limite porte sur les captures gardées."""
    n = 0
    for meta, chemin in captures(jour):
        if common.offre_sans_llm(meta.get("id_unique")):
            compteur["ecartees"] += 1
            continue
        if limite and n >= limite:
            break
        n += 1
        yield meta, chemin


def _analyse(meta, chemin):
    titre = meta.get("titre_carte") or meta.get("titre_onglet") or ""
    url = meta.get("url_finale", "")
    return url, fetch.analyser_html(lire_html(chemin), titre, url)


def _site(url):
    return common.hote(url)[:LARGEUR_SITE]


def _entreprise_gardee(texte, url):
    """'oui' / 'non' si le site a un marqueur d'encart entreprise, '' sinon."""
    for site, marqueurs in MARQUEURS_ENTREPRISE.items():
        if extraction_sites._du_site(common.hote(url), site):
            bas = extraction_sites._bas(texte)
            return "oui" if any(extraction_sites._bas(m) in bas for m in marqueurs) else "non"
    return ""


def mesurer(jour, limite):
    coupures, avertissements = extraction_sites.charger_coupures()
    for a in avertissements:
        print(f"[coupures] {a}")
    print(f"{'capture':<30} {'site':<{LARGEUR_SITE}} {'page':>7} {'coupée':>7} {'retiré':>7} {'plaf.':>5} {'entr.':>5}")
    par_site, compteur = defaultdict(list), {"ecartees": 0}
    for meta, chemin in _a_traiter(jour, limite, compteur):
        url, a = _analyse(meta, chemin)
        texte, retires = extraction_sites.couper_page(a["texte_page"], url, coupures)
        par_site[_site(url)].append(len(texte))
        print(f"{chemin.name.split('.')[0]:<30} {_site(url):<{LARGEUR_SITE}} {len(a['texte_page']):>7} {len(texte):>7} "
              f"{sum(c for _, c in retires):>7} {'oui' if len(texte) > common.PLAFOND_TEXTE_LLM else '':>5} "
              f"{_entreprise_gardee(texte, url):>5}")
    print(f"\nLongueur après coupure, par site (plafond actuel : {common.PLAFOND_TEXTE_LLM}) :")
    toutes = [x for v in par_site.values() for x in v]
    for site, longueurs in sorted(par_site.items()) + [("TOUS", toutes)]:
        if longueurs:
            print(f"  {site:<{LARGEUR_SITE}} n={len(longueurs):<3} min={min(longueurs):>6} "
                  f"médiane={int(statistics.median(longueurs)):>6} max={max(longueurs):>6}")
    print(f"Écartées (API France Travail) : {compteur['ecartees']}")


def _stat(stats, cle):
    return (stats or {}).get(cle)


def banc_complet(jour, limite, llm_seul):
    llm_client.verifier_modeles([(common.FOURNISSEUR_EXTRACTEUR, common.MODELE_EXTRACTEUR),
                                 (common.FOURNISSEUR_PARSER, common.MODELE_PARSER)])
    _, avertissements = extraction_sites.charger_coupures()
    for a in avertissements:
        print(f"[coupures] {a}")

    debut = time.perf_counter()
    # Modèle de l'Extracteur dans le nom de la passe (comparaison des modèles) ; _llm-seul reste en fin de nom
    suffixe = llm_client.suffixe_fichier(common.FOURNISSEUR_EXTRACTEUR, common.MODELE_EXTRACTEUR)
    nom_passe = f"banc_extracteur_{datetime.now():%Y-%m-%d_%H-%M}_{suffixe}{'_llm-seul' if llm_seul else ''}"
    dossier = common.DOSSIER_OUTPUT / nom_passe
    dossier.mkdir(parents=True, exist_ok=True)
    fichier_csv = common.DOSSIER_OUTPUT / f"{nom_passe}.csv"
    lignes, compteur = [], {"ecartees": 0}
    for meta, chemin in _a_traiter(jour, limite, compteur):
        nom = chemin.name.split(".")[0]
        url, a = _analyse(meta, chemin)
        r = agents_extraction.extraire(a["texte_page"], url, a["description"], a["source_description"], llm_seul,
                                       a["offre_expiree"])
        ext, se, sp = r["extracteur"] or {}, r["stats_extracteur"], r["stats_parser"]
        ligne = {
            "capture": nom, "site": _site(url), "longueur_page": r["longueur_page"],
            "longueur_coupee": r["longueur_coupee"], "longueur_envoyee": r["longueur_envoyee"],
            "plafond_atteint": r["plafond_atteint"], "source_regles": a["source_description"],
            "longueur_regles": a["longueur_description"], "mode_ancres": r["mode_ancres"],
            "longueur_llm": len(r["description_llm"]), "ratio_llm_regles": r["ratio_llm_regles"],
            "source_description": r["source_description"], "longueur_description": len(r["description"]),
            "a_verifier": " ".join(r["a_verifier"]), "offre_expiree": r["offre_expiree"],
            "origine_expiree": "+".join(r["origine_expiree"]), "phrase_expiree": r["phrase_expiree"] or "",
            "entreprise_carte": meta.get("entreprise_carte") or "", "entreprise_llm": ext.get("entreprise") or "",
            "duree_extracteur_s": _stat(se, "duree_s"), "duree_parser_s": _stat(sp, "duree_s"),
            "tokens_entree_extracteur": _stat(se, "tokens_entree"), "tokens_sortie_extracteur": _stat(se, "tokens_sortie"),
            "tokens_entree_parser": _stat(sp, "tokens_entree"), "tokens_sortie_parser": _stat(sp, "tokens_sortie"),
            "erreurs": " | ".join(r["erreurs"]),
        }
        lignes.append(ligne)
        common.ecrire_json(dossier / f"{nom}.json", {"capture": nom, "meta": meta, "regles": {
            "source_description": a["source_description"], "description": a["description"],
            "offre_expiree": a["offre_expiree"]}, "resultat": r})
        ratio = ligne["ratio_llm_regles"] if ligne["ratio_llm_regles"] is not None else "-"
        expiree = f"expirée({ligne['origine_expiree']})" if r["offre_expiree"] else ""
        print(f"{nom:<30} {ligne['site']:<{LARGEUR_SITE}} {a['source_description'] or '-':<11} "
              f"{ligne['mode_ancres'] or '-':<12} llm={ligne['longueur_llm']:>5} ratio={ratio:<5} "
              f"-> {ligne['source_description'] or '-':<12} {ligne['duree_extracteur_s']}+{ligne['duree_parser_s']} s "
              f"tok={ligne['tokens_entree_extracteur']} {expiree} {ligne['a_verifier']} {ligne['erreurs'][:80]}")

    with open(fichier_csv, "w", newline="", encoding="utf-8-sig") as f:
        ecrivain = csv.DictWriter(f, fieldnames=COLONNES_CSV, delimiter=";")
        ecrivain.writeheader()
        ecrivain.writerows(lignes)

    modes = defaultdict(int)
    for l in lignes:
        modes[l["mode_ancres"] or "aucun"] += 1
    a_verifier = sum(1 for l in lignes if l["a_verifier"])
    expirees = sum(1 for l in lignes if l["offre_expiree"])
    reference = [l for l in lignes if l["source_regles"] in agents_extraction.SOURCES_REGLES_FIABLES]
    completes = sum(1 for l in reference if (l["ratio_llm_regles"] or 0) >= SEUIL_COMPLETE)
    tokens = [l["tokens_entree_extracteur"] for l in lignes if l["tokens_entree_extracteur"]]
    print(f"\n{len(lignes)} captures | écartées (API France Travail) : {compteur['ecartees']} | ancres : {dict(modes)} | "
          f"expirées : {expirees} | à vérifier : {a_verifier}")
    print(f"Complétude de l'Extracteur (ratio >= {SEUIL_COMPLETE} sur règles fiables) : {completes} / {len(reference)}"
          f" | tokens envoyés à l'Extracteur : max {max(tokens) if tokens else '-'} (num_ctx {common.NUM_CTX})")
    print(f"-> {fichier_csv}")
    common.journaliser("banc_extracteur.py", debut, captures=len(lignes), ecartees=compteur["ecartees"],
                       llm_seul=llm_seul,
                       modele_extracteur=llm_client.libelle(common.FOURNISSEUR_EXTRACTEUR, common.MODELE_EXTRACTEUR),
                       modele_parser=llm_client.libelle(common.FOURNISSEUR_PARSER, common.MODELE_PARSER),
                       plafond=common.PLAFOND_TEXTE_LLM, num_ctx=common.NUM_CTX,
                       completude=f"{completes}/{len(reference)}", expirees=expirees, a_verifier=a_verifier)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mesure", action="store_true", help="longueurs seulement, sans LLM")
    parser.add_argument("--llm-seul", action="store_true", help="description toujours prise par les ancres du LLM")
    parser.add_argument("--jour", help="AAAA-MM-JJ (défaut : tous les jours)")
    parser.add_argument("--limite", type=int, default=0, help="nombre maximal de captures gardées (0 = toutes)")
    parser.add_argument("--fournisseur", choices=common.FOURNISSEURS,
                        help="fournisseur de l'Extracteur et du Parser (défaut : .env)")
    parser.add_argument("--modele", help="modèle de l'Extracteur et du Parser (défaut : .env ; LM Studio : "
                                         "identifiant de GET /v1/models)")
    args = parser.parse_args()
    if args.fournisseur:
        common.FOURNISSEUR_EXTRACTEUR = common.FOURNISSEUR_PARSER = args.fournisseur
    if args.modele:
        common.MODELE_EXTRACTEUR = common.MODELE_PARSER = args.modele
    if not common.DOSSIER_CAPTURES.is_dir():
        raise SystemExit(f"Aucune capture dans {common.DOSSIER_CAPTURES}")
    if args.mesure:
        mesurer(args.jour, args.limite)
    else:
        banc_complet(args.jour, args.limite, args.llm_seul)


if __name__ == "__main__":
    main()
