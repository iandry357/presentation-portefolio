"""Tableau de suivi d'usage du pilote (X5, cahier §9), recalculé à partir des fichiers locaux, sans journalisation
supplémentaire :
  - captures/<jour>/*.json          usage par jour, rattachement, extraction par site ;
  - output/lots/*/offers_sample.csv offres du jour (couverture) ; input/offers_sample.csv si pas encore archivé ;
  - output/executions.log           passages de traiter_captures.py (durée, statuts) ;
  - descriptions_*.csv              durées par offre (output/ et output/lots/*/) ;
  - output/avis.json + analyses     accord entre ton avis et l'Analyste (etat_offres.py).
Avis à l'aveugle comparé à l'analyse actuelle de l'offre ; avis corrigé comparé à l'analyse vue au moment de l'avis.
  python report.py                  tableau en console
calculer() est servi tel quel par la route /suivi du service (page suivi.html de l'extension)."""
import ast
import csv
import re
import statistics
from collections import defaultdict
from datetime import datetime, timedelta

import common
import etat_offres

# --- Paramètres configurables ---
DEBUT_SUIVI = "2026-12-22"  # début de la capture manuelle (X1) ; lots du pilote de recherche en ligne exclus
DOSSIER_LOTS = common.DOSSIER_OUTPUT / "lots"
SCRIPT_RUN = "traiter_captures.py"
TOLERANCE_PASSAGE_S = 120  # rapprochement d'une ligne du journal et du CSV du passage (nom du CSV à la minute)
NB_ECARTS = 5
RECOMMANDATIONS = etat_offres.RECOMMANDATIONS
RATTACHEMENTS = ("onglet", "choix_manuel", "aucun")
SOURCES = ("regle_site", "jsonld", "bloc_principal", "echec")
COLONNES_POURCENT = {"taux", "accord", "couverture_moyenne", "accord_aveugle", "accord_corrige"}

MOTIF_JOURNAL = re.compile(r"^(\S+ \S+) \| (\S+) \| (\d+) s \| (.*)$")


# --- Lecture ---

def _captures():
    """[(jour, meta)] de toutes les captures depuis DEBUT_SUIVI, dans l'ordre de capture."""
    liste = []
    if not common.DOSSIER_CAPTURES.is_dir():
        return liste
    for dossier in sorted(d for d in common.DOSSIER_CAPTURES.iterdir() if d.is_dir() and d.name >= DEBUT_SUIVI):
        for chemin in sorted(dossier.glob("*.json")):
            if chemin.name.endswith(".ft.json"):  # description France Travail (lot B), pas une capture
                continue
            meta = common.lire_json(chemin)
            if meta:
                liste.append((dossier.name, meta))
    liste.sort(key=lambda x: (x[1].get("date_capture") or "", x[0]))
    return liste


def _ids_echantillon(chemin):
    try:
        with open(chemin, encoding="utf-8", newline="") as f:
            return {ligne["id_unique"] for ligne in csv.DictReader(f) if ligne.get("id_unique")}
    except FileNotFoundError:
        return set()


def echantillons_par_jour():
    """jour -> id_unique des offres du jour : offers_sample.csv du dernier lot du jour ; input/offers_sample.csv pour
    le jour de sa dernière écriture, s'il n'est pas encore archivé."""
    par_jour = {}
    if DOSSIER_LOTS.is_dir():
        for lot in sorted(d for d in DOSSIER_LOTS.iterdir() if d.is_dir()):
            jour = lot.name[:10]
            if jour < DEBUT_SUIVI:
                continue
            ids = _ids_echantillon(lot / common.FICHIER_ECHANTILLON.name)
            if ids:
                par_jour[jour] = ids  # lots triés : le dernier lot du jour l'emporte
    if common.FICHIER_ECHANTILLON.is_file():
        jour = f"{datetime.fromtimestamp(common.FICHIER_ECHANTILLON.stat().st_mtime):%Y-%m-%d}"
        if jour >= DEBUT_SUIVI and jour not in par_jour:
            par_jour[jour] = _ids_echantillon(common.FICHIER_ECHANTILLON)
    return par_jour


def _passages_csv():
    """début du passage (datetime) -> lignes du CSV descriptions_<AAAA-MM-JJ_HH-MM>.csv (output/ et lots, sans doublon)."""
    fichiers = {}
    for chemin in [*common.DOSSIER_OUTPUT.glob("descriptions_*.csv"), *DOSSIER_LOTS.glob("*/descriptions_*.csv")]:
        fichiers.setdefault(chemin.name, chemin)
    passages = {}
    for nom, chemin in fichiers.items():
        try:
            debut = datetime.strptime(nom[len("descriptions_"):-len(".csv")], "%Y-%m-%d_%H-%M")
        except ValueError:
            continue
        with open(chemin, encoding="utf-8-sig", newline="") as f:
            passages[debut] = list(csv.DictReader(f, delimiter=";"))
    return passages


# --- Calculs ---

def _mediane(valeurs):
    valeurs = [v for v in valeurs if v is not None]
    return round(statistics.median(valeurs), 1) if valeurs else None


def _flottant(texte):
    try:
        return float(texte)
    except (TypeError, ValueError):
        return None


def usage_par_jour(captures):
    """Une ligne par jour avec au moins une capture, le plus récent d'abord."""
    jours, vus = {}, set()
    for jour, meta in captures:
        j = jours.setdefault(jour, {"jour": jour, "captures": 0, "offres": set(), "recaptures": 0,
                                    **{r: 0 for r in RATTACHEMENTS}})
        j["captures"] += 1
        rattachement = meta.get("rattachement")
        j[rattachement if rattachement in RATTACHEMENTS else "aucun"] += 1
        ident = meta.get("id_unique")
        if ident:
            j["recaptures"] += ident in vus
            vus.add(ident)
            j["offres"].add(ident)
    return [dict(j, offres=len(j["offres"])) for j in sorted(jours.values(), key=lambda x: x["jour"], reverse=True)]


def _famille_source(extraction):
    if extraction.get("statut") != "ok":
        return "echec"
    source = extraction.get("source_description") or ""
    if source.startswith("site_"):
        return "regle_site"
    return "jsonld" if source == "jsonld" else "bloc_principal"


def extraction_par_site(captures):
    """Une ligne par site (hôte de l'URL finale), le plus capturé d'abord."""
    sites = {}
    for _, meta in captures:
        x = meta.get("extraction") or {}
        site = common.hote(meta.get("url_finale", "")) or "(inconnu)"
        s = sites.setdefault(site, {"site": site, "captures": 0, "expirees": 0, "a_verifier": 0, "longueurs": [],
                                    **{src: 0 for src in SOURCES}})
        s["captures"] += 1
        s[_famille_source(x)] += 1
        s["expirees"] += bool(x.get("offre_expiree"))
        s["a_verifier"] += bool(x.get("a_verifier"))
        if x.get("longueur_description"):
            s["longueurs"].append(x["longueur_description"])
    lignes = []
    for s in sites.values():
        longueurs = s.pop("longueurs")
        s["longueur_mediane"] = int(statistics.median(longueurs)) if longueurs else None
        lignes.append(s)
    return sorted(lignes, key=lambda s: (-s["captures"], s["site"]))


def couverture_par_jour(captures):
    """Offres du jour capturées ce jour-là. Jour sans offres du jour connues : taux absent."""
    ids_jour = defaultdict(set)
    for jour, meta in captures:
        if meta.get("id_unique"):
            ids_jour[jour].add(meta["id_unique"])
    echantillons = echantillons_par_jour()
    lignes = []
    for jour in sorted(set(ids_jour) | set(echantillons), reverse=True):
        offres, capturees = echantillons.get(jour), ids_jour.get(jour, set())
        if offres:
            dans = len(capturees & offres)
            lignes.append({"jour": jour, "offres_du_jour": len(offres), "capturees": dans,
                           "hors_liste": len(capturees - offres), "taux": round(dans / len(offres), 3)})
        else:
            lignes.append({"jour": jour, "offres_du_jour": None, "capturees": len(capturees), "hors_liste": None,
                           "taux": None})
    return lignes


def runs():
    """Passages de traiter_captures.py depuis DEBUT_SUIVI, le plus récent d'abord, avec les durées médianes par offre
    lues dans le CSV du passage."""
    try:
        lignes = common.FICHIER_JOURNAL.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return []
    passages = _passages_csv()
    resultat = []
    for ligne in lignes:
        m = MOTIF_JOURNAL.match(ligne)
        if not m or m.group(2) != SCRIPT_RUN:
            continue
        fin = datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S")
        if f"{fin:%Y-%m-%d}" < DEBUT_SUIVI:
            continue
        duree, details = int(m.group(3)), m.group(4)
        debut = fin - timedelta(seconds=duree)
        traitees = re.search(r"\btraitees=(\d+)", details)
        statuts = re.search(r"\bstatuts=(\{[^}]*\})", details)
        try:
            statuts = ast.literal_eval(statuts.group(1)) if statuts else {}
        except (ValueError, SyntaxError):
            statuts = {}
        lignes_csv = next((l for d, l in passages.items() if abs((d - debut).total_seconds()) <= TOLERANCE_PASSAGE_S),
                          [])
        resultat.append({
            "fin": m.group(1), "duree_s": duree, "traitees": int(traitees.group(1)) if traitees else None,
            "statuts": statuts, "interrompu": "interrompu=True" in details,
            "mediane_extraction_s": _mediane(_flottant(l.get("duree_extraction_s")) for l in lignes_csv),
            "mediane_analyste_s": _mediane(_flottant(l.get("duree_analyste_s")) for l in lignes_csv),
        })
    return sorted(resultat, key=lambda r: r["fin"], reverse=True)


def _analyse_actuelle(entree):
    if not entree or entree.get("statut") != "ok":
        return None
    an = (entree.get("analyste") or {}).get("analysis") or {}
    return {"match_score": an.get("match_score"), "recommendation": an.get("recommendation")}


def _comparaison(donnes, paires):
    """paires : [(mon avis, analyse {match_score, recommendation})]. Écart = mon score - score de l'Analyste."""
    croise = {mien: {sien: 0 for sien in RECOMMANDATIONS} for mien in RECOMMANDATIONS}
    comparables, accords, ecarts = 0, 0, []
    for avis, analyse in paires:
        if avis.get("recommandation") in RECOMMANDATIONS and analyse.get("recommendation") in RECOMMANDATIONS:
            comparables += 1
            croise[avis["recommandation"]][analyse["recommendation"]] += 1
            accords += avis["recommandation"] == analyse["recommendation"]
        if analyse.get("match_score") is not None:
            ecarts.append(avis["score"] - analyse["match_score"])
    return {
        "donnes": donnes, "compares": comparables,
        "accord": round(accords / comparables, 3) if comparables else None,
        "ecart_median": statistics.median(ecarts) if ecarts else None,
        "ecart_absolu_moyen": round(statistics.mean(abs(e) for e in ecarts), 1) if ecarts else None,
        "croise": croise,
    }


def avis_contre_analyste():
    analyses, tous, captures = etat_offres.index_analyses(), etat_offres.lire_avis(), etat_offres.index_captures()
    aveugles, corriges, ecarts = [], [], []
    for ident, avis in tous.items():
        actuelle = _analyse_actuelle(analyses.get(ident))
        aveugle, corrige = avis.get("aveugle"), avis.get("corrige")
        au_moment = (corrige or {}).get("analyse_au_moment")
        if aveugle and actuelle:
            aveugles.append((aveugle, actuelle))
        if corrige and au_moment:
            corriges.append((corrige, au_moment))
        # Écart retenu pour la liste : avis corrigé s'il est comparable, sinon avis à l'aveugle
        temps, mien, sien = (("corrige", corrige, au_moment) if corrige and au_moment
                             else ("aveugle", aveugle, actuelle) if aveugle and actuelle else (None, None, None))
        if temps and sien.get("match_score") is not None:
            meta = (captures.get(ident) or {}).get("meta") or {}
            ecarts.append({
                "id_unique": ident, "temps": temps,
                "titre": meta.get("titre_carte") or meta.get("titre_onglet") or "",
                "entreprise": meta.get("entreprise_carte") or "",
                "mon_score": mien["score"], "ma_recommandation": mien.get("recommandation"),
                "score_analyste": sien["match_score"], "recommandation_analyste": sien.get("recommendation"),
                "ecart": mien["score"] - sien["match_score"],
            })
    ecarts.sort(key=lambda e: (-abs(e["ecart"]), e["id_unique"]))
    return {
        "offres_avec_avis": len(tous),
        "aveugle": _comparaison(sum(1 for a in tous.values() if a.get("aveugle")), aveugles),
        "corrige": _comparaison(sum(1 for a in tous.values() if a.get("corrige")), corriges),
        "plus_gros_ecarts": ecarts[:NB_ECARTS],
    }


def calculer():
    """Tout le tableau de suivi (dictionnaire sérialisable en JSON)."""
    captures = _captures()
    usage = usage_par_jour(captures)
    couverture = couverture_par_jour(captures)
    avis = avis_contre_analyste()
    taux = [c["taux"] for c in couverture if c["taux"] is not None]
    return {
        "calcule_le": f"{datetime.now():%Y-%m-%d %H:%M:%S}",
        "synthese": {
            "debut_suivi": DEBUT_SUIVI,
            "jours_utilisation": len(usage),
            "captures": len(captures),
            "offres_distinctes": len({m["id_unique"] for _, m in captures if m.get("id_unique")}),
            "couverture_moyenne": round(statistics.mean(taux), 3) if taux else None,
            "accord_aveugle": avis["aveugle"]["accord"],
            "accord_corrige": avis["corrige"]["accord"],
        },
        "usage_par_jour": usage,
        "extraction_par_site": extraction_par_site(captures),
        "couverture_par_jour": couverture,
        "runs": runs(),
        "avis": avis,
    }


# --- Console ---

def _fmt(valeur, pourcent=False):
    if valeur is None:
        return "—"
    if pourcent:
        return f"{valeur * 100:.1f} %"
    if isinstance(valeur, bool):
        return "oui" if valeur else ""
    if isinstance(valeur, dict):
        return ", ".join(f"{k} {n}" for k, n in valeur.items())
    return str(valeur)


def _tableau(titre, colonnes, lignes):
    """colonnes : [(clé, libellé)] ; première colonne alignée à gauche, les autres à droite."""
    print(f"\n{titre}")
    if not lignes:
        print("  (aucune donnée)")
        return
    entetes = [libelle for _, libelle in colonnes]
    cellules = [[_fmt(ligne.get(cle), cle in COLONNES_POURCENT) for cle, _ in colonnes] for ligne in lignes]
    largeurs = [max(len(x) for x in colonne) for colonne in zip(entetes, *cellules)]
    for rang in [entetes, *cellules]:
        print("  " + "  ".join(x.ljust(w) if i == 0 else x.rjust(w) for i, (x, w) in enumerate(zip(rang, largeurs))))


def afficher(suivi):
    s = suivi["synthese"]
    print(f"SUIVI D'USAGE DU PILOTE (depuis le {s['debut_suivi']}, calculé le {suivi['calcule_le']})")
    print(f"  Jours d'utilisation : {s['jours_utilisation']} | captures : {s['captures']} | offres distinctes : "
          f"{s['offres_distinctes']} | couverture moyenne : {_fmt(s['couverture_moyenne'], True)} | accord à "
          f"l'aveugle : {_fmt(s['accord_aveugle'], True)} | accord corrigé : {_fmt(s['accord_corrige'], True)}")

    _tableau("1. Usage par jour", [("jour", "Jour"), ("captures", "Captures"), ("offres", "Offres"),
                                   ("onglet", "Onglet"), ("choix_manuel", "Choix manuel"), ("aucun", "Sans"),
                                   ("recaptures", "Recaptures")], suivi["usage_par_jour"])
    _tableau("2. Extraction par site", [("site", "Site"), ("captures", "Captures"), ("regle_site", "Règle"),
                                        ("jsonld", "JSON-LD"), ("bloc_principal", "Bloc"), ("echec", "Échec"),
                                        ("expirees", "Expirées"), ("a_verifier", "À vérifier"),
                                        ("longueur_mediane", "Long. méd.")], suivi["extraction_par_site"])
    _tableau("3. Couverture par jour", [("jour", "Jour"), ("offres_du_jour", "Offres du jour"),
                                        ("capturees", "Capturées"), ("hors_liste", "Hors liste"), ("taux", "Taux")],
             suivi["couverture_par_jour"])
    _tableau("4. Runs (traiter_captures.py)", [("fin", "Fin"), ("duree_s", "Durée (s)"), ("traitees", "Traitées"),
                                               ("statuts", "Statuts"), ("mediane_extraction_s", "Extr. méd. (s)"),
                                               ("mediane_analyste_s", "Anal. méd. (s)"), ("interrompu", "Interrompu")],
             suivi["runs"])

    a = suivi["avis"]
    lignes = [{"temps": libelle, **a[temps]} for temps, libelle in (("aveugle", "À l'aveugle"), ("corrige", "Corrigé"))]
    _tableau(f"5. Avis contre l'Analyste ({a['offres_avec_avis']} offres avec avis)",
             [("temps", "Avis"), ("donnes", "Donnés"), ("compares", "Comparés"), ("accord", "Accord"),
              ("ecart_median", "Écart méd."), ("ecart_absolu_moyen", "Écart abs. moy.")], lignes)
    for temps, libelle in (("aveugle", "à l'aveugle"), ("corrige", "corrigé")):
        croise = a[temps]["croise"]
        _tableau(f"   Recommandation : mon avis {libelle} (lignes) × Analyste (colonnes)",
                 [("mien", "Mon avis"), *[(r, r) for r in RECOMMANDATIONS]],
                 [{"mien": mien, **croise[mien]} for mien in RECOMMANDATIONS])
    _tableau(f"   {NB_ECARTS} plus gros écarts de score", [("titre", "Offre"), ("entreprise", "Entreprise"),
                                                         ("temps", "Avis"), ("mon_score", "Moi"),
                                                         ("score_analyste", "Analyste"), ("ecart", "Écart")],
             a["plus_gros_ecarts"])


def main():
    afficher(calculer())


if __name__ == "__main__":
    main()
