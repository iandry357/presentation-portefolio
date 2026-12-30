"""Run quotidien sur les captures (X3) : règles (fetch.analyser_html), Extracteur + Parser (agents_extraction),
Analyste (agents_analyse), pour chaque capture non encore traitée. Lancé par run_all.bat.
Règles :
  - offres France Travail (france_travail_api_* et email_france_travail_*, lot B) : pas d'Extracteur ; description
    lue dans <nom>.ft.json (écrit au clic), sinon nouvel essai BigQuery puis API (france_travail.py) ; Parser puis
    Analyste ; sans description : statut description_indisponible, non final, retenté à chaque passage ;
  - une seule capture par id_unique (la plus récente ; sans id_unique, la capture est sa propre clé) ;
  - reprise incrémentale : une offre au statut final (STATUTS_FINAUX) pour la même capture est sautée ; une offre en
    erreur est retraitée ; une recapture remplace le résultat précédent (ancien JSON supprimé) ;
  - captures sans source (antérieures à l'attribut data-source) : source du mart lue par une seule requête BigQuery
    et écrite dans le .json de la capture (source_origine = "bigquery").
  python traiter_captures.py                        tous les jours, captures non traitées
  python traiter_captures.py --jour 2026-12-24      un seul jour (après dédoublonnage sur tous les jours)
  python traiter_captures.py --forcer --limite 3    retraiter, au plus 3 offres
Sortie : output/descriptions/<jour>/<capture>.json (une offre) et output/descriptions_<AAAA-MM-JJ_HH-MM>.csv (offres
traitées pendant le passage, archivé par recap.py) ; local, hors Git (données personnelles)."""
import argparse
import csv
import time
from collections import Counter
from datetime import datetime

from google.cloud import bigquery

import agents_analyse
import agents_extraction
import common
import fetch
import france_travail
import llm_client
from banc_analyste import lire_listes
from extraire_captures import captures, lire_html

# --- Paramètres configurables ---
STATUTS_FINAUX = ("ok", "sans_description", "expiree_ignoree")  # description_indisponible : non final (retenté)
STATUT_FT_INDISPONIBLE = "description_indisponible"
SEPARATEUR_LISTE = " | "
LARGEUR_SITE = 22
COLONNES_CSV = ["capture", "jour", "site", "source", "titre_carte", "entreprise", "liste_top_offres", "statut",
                "source_description", "longueur_description", "offre_expiree", "a_surveiller", "match_score",
                "recommendation", "version_analyste", "angle", "a_mettre_en_avant", "points_a_preparer", "strengths",
                "gaps", "differentiators", "a_verifier", "duree_extraction_s", "duree_analyste_s", "remplace",
                "erreurs"]


def _nom(chemin):
    return chemin.name.split(".")[0]


def _cle(meta, nom):
    return meta.get("id_unique") or f"capture:{nom}"


def selectionner(jour):
    """(captures retenues [(clé, meta, chemin)], nombre de doublons écartés).
    Dédoublonnage sur tous les jours ; le filtre --jour s'applique ensuite."""
    par_cle, lues = {}, 0
    for meta, chemin in captures():
        lues += 1
        cle = _cle(meta, _nom(chemin))
        rang = (meta.get("date_capture") or "", _nom(chemin))
        garde = par_cle.get(cle)
        if garde is None or rang >= garde[0]:
            par_cle[cle] = (rang, meta, chemin)
    retenues = [(cle, meta, chemin) for cle, (_, meta, chemin) in par_cle.items()
                if not jour or chemin.parent.name == jour]
    retenues.sort(key=lambda x: (x[2].parent.name, _nom(x[2])))
    return retenues, lues - len(par_cle)


def completer_sources(retenues):
    """Captures retenues sans source (antérieures au lot A) : source lue dans le mart par une seule requête BigQuery,
    écrite dans le .json de la capture et dans la meta en mémoire. (complétées, introuvables) ; une erreur BigQuery
    n'arrête pas le run (captures laissées sans source, nouvel essai au prochain passage)."""
    manquantes = [(meta, chemin) for _, meta, chemin in retenues if meta.get("id_unique") and not meta.get("source")]
    if not manquantes:
        return 0, 0
    ids = sorted({meta["id_unique"] for meta, _ in manquantes})
    if not common.GCP_PROJECT_ID:
        print("[source] GCP_PROJECT_ID absent : captures sans source laissées telles quelles")
        return 0, len(ids)
    requete = f"""
        SELECT id_unique, ANY_VALUE(source) AS source
        FROM `{common.GCP_PROJECT_ID}.{common.TABLE_PRINCIPALE}`
        WHERE id_unique IN UNNEST(@ids) AND source IS NOT NULL
        GROUP BY id_unique
    """
    config = bigquery.QueryJobConfig(maximum_bytes_billed=common.MAX_OCTETS_REQUETE,
                                     query_parameters=[bigquery.ArrayQueryParameter("ids", "STRING", ids)])
    try:
        client = bigquery.Client(project=common.GCP_PROJECT_ID)
        sources = {ligne["id_unique"]: ligne["source"] for ligne in client.query(requete, job_config=config).result()}
    except Exception as e:
        print(f"[source] BigQuery en erreur, captures sans source laissées telles quelles : {type(e).__name__} : {e}")
        return 0, len(ids)
    completees = 0
    for meta, chemin in manquantes:
        source = sources.get(meta["id_unique"])
        if not source:
            continue
        meta["source"] = source
        meta["source_origine"] = "bigquery"
        common.ecrire_json(chemin.parent / f"{_nom(chemin)}.json", meta)
        completees += 1
    return completees, len(ids) - len(sources)


def resultats_existants():
    """clé -> liste de (chemin du JSON, contenu) déjà présents dans output/descriptions/."""
    index = {}
    if not common.DOSSIER_DESCRIPTIONS.is_dir():
        return index
    for chemin in sorted(common.DOSSIER_DESCRIPTIONS.glob("*/*.json")):
        entree = common.lire_json(chemin)
        if entree and entree.get("cle"):
            index.setdefault(entree["cle"], []).append((chemin, entree))
    return index


def _deja_traitee(existants, nom):
    return any(e.get("capture") == nom and e.get("statut") in STATUTS_FINAUX for _, e in existants)


def _joindre(valeurs):
    return SEPARATEUR_LISTE.join(valeurs or [])


def description_ft(meta, chemin):
    """Résultat France Travail de la capture (<nom>.ft.json). S'il manque ou si la description n'avait pas été
    obtenue : nouvel essai BigQuery puis API, fichier réécrit et résumé mis à jour dans le .json de la capture."""
    fichier = chemin.parent / f"{_nom(chemin)}.ft.json"
    ft = common.lire_json(fichier)
    if ft and ft.get("statut") in france_travail.STATUTS_OBTENUS:
        return ft
    ft = france_travail.description_ft(common.ft_id(meta.get("id_unique")))
    common.ecrire_json(fichier, ft)
    meta.update(fichier_ft=fichier.name, france_travail=france_travail.resume(ft))
    common.ecrire_json(chemin.parent / f"{_nom(chemin)}.json", meta)
    return ft


def traiter(cle, meta, chemin, profil):
    """(entrée JSON complète, durée extraction, durée analyste) pour une capture."""
    titre = meta.get("titre_carte") or meta.get("titre_onglet") or ""
    url = meta.get("url_finale", "")
    t0 = time.perf_counter()
    ft = description_ft(meta, chemin) if common.ft_id(meta.get("id_unique")) else None
    # Offre absente de la collecte et de l'API (offre partenaire non déposée) : repli sur la page capturée, comme
    # les autres sites ; statut final ensuite (pas de retraitement si l'API répond plus tard). Panne (injoignable) :
    # pas de repli, description_indisponible retentée au passage suivant.
    repli_page = ft is not None and ft.get("statut") == "indisponible"
    sans_extracteur = ft is not None and not repli_page
    if sans_extracteur:
        regles = {"source_description": "", "description": "", "offre_expiree": None}
        r = agents_extraction.depuis_france_travail(ft)
    else:
        regles = fetch.analyser_html(lire_html(chemin), titre, url)
        r = agents_extraction.extraire(regles["texte_page"], url, regles["description"],
                                       regles["source_description"], motif_expiree=regles["offre_expiree"])
        if repli_page:
            r["a_verifier"].append("repli_page_ft")
    t1 = time.perf_counter()
    if sans_extracteur and ft.get("statut") not in france_travail.STATUTS_OBTENUS:
        a = {"statut": STATUT_FT_INDISPONIBLE, "analysis": None, "stats": None, "a_verifier": [],
             "erreurs": [], "a_surveiller": False, "offre_expiree": False}
    else:
        a = agents_analyse.analyser(r, titre, profil)
    t2 = time.perf_counter()
    statut = "erreur" if r["erreurs"] or a["statut"] == "erreur" else a["statut"]
    entree = {
        "capture": _nom(chemin), "jour": chemin.parent.name, "cle": cle, "statut": statut,
        "date_traitement": f"{datetime.now():%Y-%m-%d %H:%M:%S}",
        "modeles": {"extracteur": None if sans_extracteur else llm_client.libelle(common.FOURNISSEUR_EXTRACTEUR,
                                                                                   common.MODELE_EXTRACTEUR),
                    "parser": llm_client.libelle(common.FOURNISSEUR_PARSER, common.MODELE_PARSER),
                    "analyste": llm_client.libelle(common.FOURNISSEUR_ANALYSTE, common.MODELE_ANALYSTE)},
        "versions_consignes": {"extracteur": None if sans_extracteur else agents_extraction.VERSION_EXTRACTEUR,
                               "parser": agents_extraction.VERSION_PARSER,
                               "analyste": agents_analyse.VERSION_ANALYSTE},
        "version_profil": profil.get("version_profil"), "meta": meta,
        "france_travail": france_travail.resume(ft) if ft is not None else None,
        "regles": {"source_description": regles["source_description"], "description": regles["description"],
                   "offre_expiree": regles["offre_expiree"]},
        "extraction": r, "analyste": a,
    }
    return entree, round(t1 - t0, 1), round(t2 - t1, 1)


def ligne_csv(entree, listes, duree_ext, duree_an, remplace):
    meta, r, a = entree["meta"], entree["extraction"], entree["analyste"]
    an = a["analysis"] or {}
    orientation = an.get("orientation") or {}
    return {
        "capture": entree["capture"], "jour": entree["jour"], "site": common.hote(meta.get("url_finale", "")),
        "source": meta.get("source") or "",
        "titre_carte": meta.get("titre_carte") or meta.get("titre_onglet") or "",
        "entreprise": (r.get("extracteur") or {}).get("entreprise") or meta.get("entreprise_carte") or "",
        "liste_top_offres": listes.get(meta.get("id_unique"), ""), "statut": entree["statut"],
        "source_description": r.get("source_description") or "", "longueur_description": len(r.get("description") or ""),
        "offre_expiree": r.get("offre_expiree"), "a_surveiller": a["a_surveiller"],
        "match_score": an.get("match_score"), "recommendation": an.get("recommendation") or "",
        "version_analyste": (entree.get("versions_consignes") or {}).get("analyste") or "",
        "angle": orientation.get("angle") or "", "a_mettre_en_avant": _joindre(orientation.get("a_mettre_en_avant")),
        "points_a_preparer": _joindre(orientation.get("points_a_preparer")),
        "strengths": _joindre(an.get("strengths")), "gaps": _joindre(an.get("gaps")),
        "differentiators": _joindre(an.get("differentiators")),
        "a_verifier": " ".join(r.get("a_verifier", []) + a["a_verifier"]),
        "duree_extraction_s": duree_ext, "duree_analyste_s": duree_an, "remplace": remplace,
        "erreurs": " | ".join(r.get("erreurs", []) + a["erreurs"]),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--jour", help="AAAA-MM-JJ (défaut : tous les jours)")
    parser.add_argument("--forcer", action="store_true", help="retraiter les offres déjà traitées")
    parser.add_argument("--limite", type=int, default=0, help="nombre maximal d'offres traitées (0 = toutes)")
    args = parser.parse_args()
    if not common.DOSSIER_CAPTURES.is_dir():
        raise SystemExit(f"Aucune capture dans {common.DOSSIER_CAPTURES}")

    llm_client.verifier_modeles([(common.FOURNISSEUR_EXTRACTEUR, common.MODELE_EXTRACTEUR),
                                 (common.FOURNISSEUR_PARSER, common.MODELE_PARSER),
                                 (common.FOURNISSEUR_ANALYSTE, common.MODELE_ANALYSTE)])
    profil = agents_analyse.charger_profil()
    _, avertissements = agents_extraction.extraction_sites.charger_coupures()
    for a in avertissements:
        print(f"[coupures] {a}")

    debut = time.perf_counter()
    retenues, doublons = selectionner(args.jour)
    nb_france_travail = sum(1 for _, meta, _ in retenues if common.ft_id(meta.get("id_unique")))
    sources_completees, sources_introuvables = completer_sources(retenues)
    if sources_completees or sources_introuvables:
        print(f"[source] complétées depuis BigQuery : {sources_completees} | introuvables : {sources_introuvables}")
    index = resultats_existants()
    a_traiter = [(cle, meta, chemin) for cle, meta, chemin in retenues
                 if args.forcer or not _deja_traitee(index.get(cle, []), _nom(chemin))]
    sautees = len(retenues) - len(a_traiter)
    if args.limite:
        a_traiter = a_traiter[:args.limite]
    listes = lire_listes()
    print(f"{len(retenues)} offres retenues | à traiter : {len(a_traiter)} | déjà traitées : {sautees} | "
          f"doublons écartés : {doublons} | dont France Travail : {nb_france_travail} | "
          f"profil {profil['version_profil']}\n")

    nom_passe = f"descriptions_{datetime.now():%Y-%m-%d_%H-%M}"
    lignes, remplacees, interrompu = [], 0, False
    try:
        for i, (cle, meta, chemin) in enumerate(a_traiter, 1):
            entree, duree_ext, duree_an = traiter(cle, meta, chemin, profil)
            dossier = common.DOSSIER_DESCRIPTIONS / entree["jour"]
            dossier.mkdir(parents=True, exist_ok=True)
            cible = dossier / f"{entree['capture']}.json"
            common.ecrire_json(cible, entree)
            anciens = [p for p, _ in index.get(cle, []) if p != cible]
            for p in anciens:
                p.unlink(missing_ok=True)
            remplacees += bool(anciens)
            ligne = ligne_csv(entree, listes, duree_ext, duree_an, bool(anciens))
            lignes.append(ligne)
            marque = "à surveiller" if ligne["a_surveiller"] else ("expirée" if ligne["offre_expiree"] else "")
            score = ligne["match_score"] if ligne["match_score"] is not None else "-"
            print(f"[{i}/{len(a_traiter)}] {entree['capture']:<30} {ligne['site'][:LARGEUR_SITE]:<{LARGEUR_SITE}} "
                  f"{entree['statut']:<16} score={score:<4} {ligne['recommendation'] or '-':<8} "
                  f"{duree_ext}+{duree_an} s {marque} {'(remplace)' if anciens else ''} {ligne['a_verifier']} "
                  f"{ligne['erreurs'][:80]}")
    except KeyboardInterrupt:
        interrompu = True
        print("\nInterruption : offres déjà traitées conservées, reprise au prochain lancement.")

    if lignes:
        fichier_csv = common.DOSSIER_OUTPUT / f"{nom_passe}.csv"
        with open(fichier_csv, "w", newline="", encoding="utf-8-sig") as f:
            ecrivain = csv.DictWriter(f, fieldnames=COLONNES_CSV, delimiter=";")
            ecrivain.writeheader()
            ecrivain.writerows(lignes)
        print(f"-> {fichier_csv}")

    statuts = Counter(l["statut"] for l in lignes)
    recos = Counter(l["recommendation"] for l in lignes if l["recommendation"])
    a_surveiller = sum(1 for l in lignes if l["a_surveiller"])
    a_verifier = sum(1 for l in lignes if l["a_verifier"])
    print(f"\n{len(lignes)} offres traitées | statuts : {dict(statuts)} | recommandations : {dict(recos)} | "
          f"à surveiller : {a_surveiller} | à vérifier : {a_verifier} | remplacées : {remplacees}")
    common.journaliser("traiter_captures.py", debut, jour=args.jour or "tous", traitees=len(lignes),
                       deja_traitees=sautees, doublons=doublons, france_travail=nb_france_travail,
                       remplacees=remplacees, sources_completees=sources_completees,
                       sources_introuvables=sources_introuvables, statuts=dict(statuts), a_surveiller=a_surveiller,
                       a_verifier=a_verifier, version_profil=profil["version_profil"], interrompu=interrompu)


if __name__ == "__main__":
    main()
