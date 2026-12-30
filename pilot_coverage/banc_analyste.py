"""Banc de l'Analyste (X4) sur les résultats d'un banc de l'Extracteur (output/banc_extracteur_<...>/*.json) : on
règle l'Analyste sans relancer l'extraction. Profil figé : input/profil.json (python exporter_profil.py).
Une même offre capturée plusieurs fois (même id_unique) n'est analysée qu'une fois : la capture la plus récente.
  python banc_analyste.py                                   dernier banc complet de l'Extracteur (hors _llm-seul)
  python banc_analyste.py --source banc_extracteur_2026-12-24_17-36 --limite 3
Sortie : output/banc_analyste_<AAAA-MM-JJ_HH-MM>.csv et un JSON par offre dans le dossier du même nom (local, hors
Git : données personnelles possibles). Colonne `mon_avis` laissée vide, à remplir à la main (fort / moyen / faible)
pour comparer à la recommandation ; `liste_top_offres` : liste de l'offre dans input/offers_sample.csv si présente ;
`angle`, `a_mettre_en_avant`, `points_a_preparer` : orientation de la candidature."""
import argparse
import csv
import statistics
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

import agents_analyse
import common
import llm_client

# --- Paramètres configurables ---
PREFIXE_SOURCE = "banc_extracteur_"
SUFFIXE_EXCLU = "_llm-seul"  # descriptions forcées par les ancres du LLM : pas la description retenue en usage normal
SEPARATEUR_LISTE = " | "
COLONNES_CSV = ["capture", "site", "titre_carte", "entreprise", "offre_expiree", "statut", "match_score",
                "recommendation", "recommandation_attendue", "a_surveiller", "liste_top_offres", "mon_avis",
                "angle", "a_mettre_en_avant", "points_a_preparer",
                "strengths", "gaps", "differentiators", "a_verifier", "longueur_description", "duree_s",
                "tokens_entree", "tokens_sortie", "version_profil", "modele", "erreurs"]


def dossier_source(nom):
    """Dossier du banc de l'Extracteur : celui nommé, sinon le plus récent hors _llm-seul."""
    if nom:
        chemin = Path(nom) if Path(nom).is_absolute() else common.DOSSIER_OUTPUT / nom
        if not chemin.is_dir():
            raise SystemExit(f"Dossier introuvable : {chemin}")
        return chemin
    candidats = sorted(d for d in common.DOSSIER_OUTPUT.glob(f"{PREFIXE_SOURCE}*")
                       if d.is_dir() and not d.name.endswith(SUFFIXE_EXCLU))
    if not candidats:
        raise SystemExit(f"Aucun banc de l'Extracteur dans {common.DOSSIER_OUTPUT} (lancer banc_extracteur.py)")
    return candidats[-1]


def lire_offres(dossier):
    """(une entrée par offre, la capture la plus récente ; nombre de doublons écartés)."""
    par_offre = {}
    nb_lus = 0
    for chemin in sorted(dossier.glob("*.json")):
        entree = common.lire_json(chemin)
        if not entree or "resultat" not in entree:
            continue
        meta = entree.get("meta") or {}
        if common.offre_sans_llm(meta.get("id_unique")):
            continue
        nb_lus += 1
        cle = meta.get("id_unique") or entree["capture"]
        garde = par_offre.get(cle)
        if garde is None or (meta.get("date_capture") or "") >= (garde["meta"].get("date_capture") or ""):
            par_offre[cle] = entree
    offres = sorted(par_offre.values(), key=lambda e: e["capture"])
    return offres, nb_lus - len(offres)


def lire_listes():
    """id_unique -> liste du Top du jour (input/offers_sample.csv), vide si le fichier manque."""
    if not common.FICHIER_ECHANTILLON.exists():
        return {}
    with open(common.FICHIER_ECHANTILLON, newline="", encoding="utf-8") as f:
        return {l["id_unique"]: l.get("liste") or "" for l in csv.DictReader(f)}


def _joindre(valeurs):
    return SEPARATEUR_LISTE.join(valeurs or [])


def main(argv=None):
    """argv : arguments de la ligne de commande (None : sys.argv) ; comparer_modeles.py appelle main avec les siens."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", help="dossier du banc de l'Extracteur (nom dans output/ ou chemin complet)")
    parser.add_argument("--limite", type=int, default=0, help="nombre maximal d'offres analysées (0 = toutes)")
    parser.add_argument("--fournisseur", choices=common.FOURNISSEURS, help="fournisseur de l'Analyste (défaut : .env)")
    parser.add_argument("--modele", help="modèle de l'Analyste (défaut : .env ; LM Studio : identifiant de "
                                         "GET /v1/models)")
    args = parser.parse_args(argv)
    if args.fournisseur:
        common.FOURNISSEUR_ANALYSTE = args.fournisseur
    if args.modele:
        common.MODELE_ANALYSTE = args.modele

    llm_client.verifier_modeles([(common.FOURNISSEUR_ANALYSTE, common.MODELE_ANALYSTE)])
    profil = agents_analyse.charger_profil()
    source = dossier_source(args.source)
    offres, doublons = lire_offres(source)
    if args.limite:
        offres = offres[:args.limite]
    listes = lire_listes()
    libelle_modele = llm_client.libelle(common.FOURNISSEUR_ANALYSTE, common.MODELE_ANALYSTE)
    print(f"Source : {source.name} | {len(offres)} offres | doublons écartés : {doublons} | "
          f"profil {profil['version_profil']} ({profil.get('nb_experiences')} expériences, "
          f"{len(profil.get('cibles') or [])} cibles) | modèle {libelle_modele}\n")

    debut = time.perf_counter()
    nom_passe = (f"banc_analyste_{datetime.now():%Y-%m-%d_%H-%M}_"
                 f"{llm_client.suffixe_fichier(common.FOURNISSEUR_ANALYSTE, common.MODELE_ANALYSTE)}")
    dossier = common.DOSSIER_OUTPUT / nom_passe
    dossier.mkdir(parents=True, exist_ok=True)
    fichier_csv = common.DOSSIER_OUTPUT / f"{nom_passe}.csv"
    lignes = []
    for entree in offres:
        meta, r = entree.get("meta") or {}, entree["resultat"]
        titre = meta.get("titre_carte") or meta.get("titre_onglet") or ""
        a = agents_analyse.analyser(r, titre, profil)
        an, st = a["analysis"] or {}, a["stats"] or {}
        orientation = an.get("orientation") or {}
        score = an.get("match_score")
        ligne = {
            "capture": entree["capture"], "site": common.hote(meta.get("url_finale", "")), "titre_carte": titre,
            "entreprise": (r.get("extracteur") or {}).get("entreprise") or meta.get("entreprise_carte") or "",
            "offre_expiree": a["offre_expiree"], "statut": a["statut"], "match_score": score,
            "recommendation": an.get("recommendation") or "",
            "recommandation_attendue": agents_analyse.recommandation_attendue(score) if isinstance(score, int) else "",
            "a_surveiller": a["a_surveiller"], "liste_top_offres": listes.get(meta.get("id_unique"), ""),
            "mon_avis": "", "angle": orientation.get("angle") or "",
            "a_mettre_en_avant": _joindre(orientation.get("a_mettre_en_avant")),
            "points_a_preparer": _joindre(orientation.get("points_a_preparer")),
            "strengths": _joindre(an.get("strengths")), "gaps": _joindre(an.get("gaps")),
            "differentiators": _joindre(an.get("differentiators")), "a_verifier": " ".join(a["a_verifier"]),
            "longueur_description": len(r.get("description") or ""), "duree_s": st.get("duree_s"),
            "tokens_entree": st.get("tokens_entree"), "tokens_sortie": st.get("tokens_sortie"),
            "version_profil": a["version_profil"], "modele": a["modele"], "erreurs": " | ".join(a["erreurs"]),
        }
        lignes.append(ligne)
        common.ecrire_json(dossier / f"{entree['capture']}.json",
                           {"capture": entree["capture"], "source": source.name, "meta": meta, "analyste": a})
        surveiller = "à surveiller" if a["a_surveiller"] else ("expirée" if a["offre_expiree"] else "")
        print(f"{entree['capture']:<30} {ligne['site'][:22]:<22} {a['statut']:<16} score={score if score is not None else '-':<4} "
              f"{ligne['recommendation'] or '-':<8} {ligne['duree_s'] or '-'} s tok={ligne['tokens_entree'] or '-'}"
              f"/{ligne['tokens_sortie'] or '-'} {surveiller} {ligne['a_verifier']} {ligne['erreurs'][:80]}")

    with open(fichier_csv, "w", newline="", encoding="utf-8-sig") as f:
        ecrivain = csv.DictWriter(f, fieldnames=COLONNES_CSV, delimiter=";")
        ecrivain.writeheader()
        ecrivain.writerows(lignes)

    statuts = Counter(l["statut"] for l in lignes)
    recos = Counter(l["recommendation"] for l in lignes if l["recommendation"])
    a_verifier = sum(1 for l in lignes if l["a_verifier"])
    a_surveiller = sum(1 for l in lignes if l["a_surveiller"])
    durees = [l["duree_s"] for l in lignes if l["duree_s"]]
    tokens = [l["tokens_entree"] for l in lignes if l["tokens_entree"]]
    print(f"\n{len(lignes)} offres | statuts : {dict(statuts)} | recommandations : {dict(recos)} | "
          f"à surveiller (expirées pertinentes) : {a_surveiller} | à vérifier : {a_verifier}")
    print(f"Durée médiane : {statistics.median(durees) if durees else '-'} s | tokens envoyés : max "
          f"{max(tokens) if tokens else '-'} (num_ctx {common.NUM_CTX})")
    print(f"-> {fichier_csv}")
    common.journaliser("banc_analyste.py", debut, source=source.name, offres=len(lignes), doublons=doublons,
                       modele_analyste=common.MODELE_ANALYSTE, version_profil=profil["version_profil"],
                       num_ctx=common.NUM_CTX, statuts=dict(statuts), a_surveiller=a_surveiller,
                       a_verifier=a_verifier)


if __name__ == "__main__":
    main()
