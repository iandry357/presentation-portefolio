"""État des offres du pilote, par id_unique, recalculé à chaque appel à partir des fichiers locaux :
  - capture : dernière capture de l'offre (captures/<jour>/*.json, écrit par service_capture.py) ; offre France
              Travail : statut de la description lue au clic (bloc france_travail, détail dans <nom>.ft.json) ;
  - analyse : résultat de traiter_captures.py (output/descriptions/<jour>/*.json, clé `cle` = id_unique) ;
  - avis    : ton avis (output/avis.json) en deux temps, « aveugle » (popup, à la capture) et « corrige » (page d'avis,
              après l'analyse) ; recommandation, score, commentaire, date, et copie de l'analyse au moment de l'avis.
Utilisé par service_capture.py (badges, page d'avis, suivi) et report.py (X5). Local, hors Git (données personnelles).
  etat(ids)                        statut de chaque id_unique demandé (badges)
  liste_offres()                   toutes les offres capturées, résumé (page d'avis)
  fiche(id_unique)                 description, analyse, orientation et avis d'une offre (page d'avis)
  enregistrer_avis(...)            écrit un avis ; ValueError si une valeur est invalide"""
import threading
from datetime import datetime

import common

# --- Paramètres configurables ---
FICHIER_AVIS = common.DOSSIER_OUTPUT / "avis.json"
TEMPS_AVIS = ("aveugle", "corrige")
RECOMMANDATIONS = ("forte", "moyenne", "faible")  # mêmes valeurs que l'Analyste (agents_analyse.RECOMMANDATIONS)
LONGUEUR_MAX_COMMENTAIRE = 2000
STATUTS_ANALYSE_FINAUX = ("ok", "sans_description", "expiree_ignoree")  # comme traiter_captures.STATUTS_FINAUX

_verrou_avis = threading.Lock()  # routes FastAPI synchrones : exécutées en parallèle dans un pool de threads


def _nom_capture(meta):
    """Nom de la capture tel que traiter_captures.py l'enregistre (nom du HTML sans extension)."""
    return (meta.get("fichier_html") or "").split(".")[0]


def index_captures():
    """id_unique -> {meta (dernière capture), jour, nb_captures}. Captures sans id_unique ignorées."""
    index = {}
    if not common.DOSSIER_CAPTURES.is_dir():
        return index
    for dossier in sorted(d for d in common.DOSSIER_CAPTURES.iterdir() if d.is_dir()):
        for chemin in sorted(dossier.glob("*.json")):
            if chemin.name.endswith(".ft.json"):  # description France Travail, pas une capture
                continue
            meta = common.lire_json(chemin)
            if not meta or not meta.get("id_unique"):
                continue
            ident = meta["id_unique"]
            rang = (meta.get("date_capture") or "", _nom_capture(meta))
            garde = index.get(ident)
            nb = (garde["nb_captures"] if garde else 0) + 1
            if garde is None or rang >= garde["rang"]:
                index[ident] = {"meta": meta, "jour": dossier.name, "rang": rang, "nb_captures": nb}
            else:
                garde["nb_captures"] = nb
    return index


def index_analyses():
    """id_unique -> entrée JSON de traiter_captures.py (la plus récente si plusieurs)."""
    index = {}
    if not common.DOSSIER_DESCRIPTIONS.is_dir():
        return index
    for chemin in sorted(common.DOSSIER_DESCRIPTIONS.glob("*/*.json")):
        entree = common.lire_json(chemin)
        if not entree or not entree.get("cle"):
            continue
        garde = index.get(entree["cle"])
        if garde is None or (entree.get("date_traitement") or "") >= (garde.get("date_traitement") or ""):
            index[entree["cle"]] = entree
    return index


def lire_avis():
    return common.lire_json(FICHIER_AVIS, {}) or {}


def _resume_capture(c):
    meta = c["meta"]
    x = meta.get("extraction") or {}
    return {
        "jour": c["jour"], "date": meta.get("date_capture"), "nom": _nom_capture(meta), "nb_captures": c["nb_captures"],
        "site": common.hote(meta.get("url_finale", "")), "rattachement": meta.get("rattachement"),
        "statut_extraction": x.get("statut"), "source_description": x.get("source_description"),
        "longueur_description": x.get("longueur_description"), "offre_expiree": x.get("offre_expiree") or None,
        "a_verifier": bool(x.get("a_verifier")),
        # France Travail : bigquery / api / indisponible / injoignable ; None pour les autres offres
        "france_travail": (meta.get("france_travail") or {}).get("statut"),
    }


def _resume_analyse(entree, nom_derniere_capture):
    a = entree.get("analyste") or {}
    an = a.get("analysis") or {}
    ext = entree.get("extraction") or {}
    return {
        "statut": entree.get("statut"), "capture": entree.get("capture"), "date": entree.get("date_traitement"),
        "match_score": an.get("match_score"), "recommendation": an.get("recommendation"),
        "offre_expiree": ext.get("offre_expiree") or None, "a_surveiller": bool(a.get("a_surveiller")),
        "a_verifier": list(ext.get("a_verifier") or []) + list(a.get("a_verifier") or []),
        "a_rescorer": bool(nom_derniere_capture) and entree.get("capture") != nom_derniere_capture,
        "version_profil": entree.get("version_profil"),
    }


def _etat_un(ident, captures, analyses, avis):
    c = captures.get(ident)
    if c is None and ident not in analyses and ident not in avis:
        return None
    capture = _resume_capture(c) if c else None
    analyse = _resume_analyse(analyses[ident], capture and capture["nom"]) if ident in analyses else None
    expiree = (capture or {}).get("offre_expiree") or (analyse or {}).get("offre_expiree")
    return {
        "id_unique": ident,
        "capture": capture,
        "analyse": analyse,
        "avis": avis.get(ident),
        "offre_expiree": expiree or None,
    }


def etat(ids):
    """id_unique -> état, pour les ids qui ont au moins une capture, une analyse ou un avis."""
    captures, analyses, avis = index_captures(), index_analyses(), lire_avis()
    resultat = {}
    for ident in dict.fromkeys(i for i in ids if i):
        e = _etat_un(ident, captures, analyses, avis)
        if e is not None:
            resultat[ident] = e
    return resultat


def liste_offres():
    """Toutes les offres capturées (ou avec un avis), la plus récente d'abord, avec titre et entreprise de la carte."""
    captures, analyses, avis = index_captures(), index_analyses(), lire_avis()
    offres = []
    for ident in dict.fromkeys([*captures, *avis]):
        e = _etat_un(ident, captures, analyses, avis)
        if e is None:
            continue
        meta = (captures.get(ident) or {}).get("meta") or (analyses.get(ident) or {}).get("meta") or {}
        ext = ((analyses.get(ident) or {}).get("extraction") or {}).get("extracteur") or {}
        e["titre"] = meta.get("titre_carte") or meta.get("titre_onglet") or ""
        e["entreprise"] = ext.get("entreprise") or meta.get("entreprise_carte") or ""
        offres.append(e)
    offres.sort(key=lambda o: ((o["capture"] or {}).get("date") or "", o["id_unique"]), reverse=True)
    return offres


def _description_capture(c):
    """(description, source) de la capture, à défaut d'analyse : description France Travail (<nom>.ft.json) pour une
    offre France Travail, sinon description extraite au clic (captures/<jour>/<nom>.txt)."""
    meta = c["meta"]
    if meta.get("fichier_ft"):
        ft = common.lire_json(common.DOSSIER_CAPTURES / c["jour"] / meta["fichier_ft"]) or {}
        if ft.get("description"):
            return ft["description"], f"france_travail_{ft.get('statut')}"
    fichier = meta.get("fichier_texte")
    if not fichier:
        return "", None
    chemin = common.DOSSIER_CAPTURES / c["jour"] / fichier
    return (chemin.read_text(encoding="utf-8"), None) if chemin.is_file() else ("", None)


def fiche(ident):
    """Tout ce qu'affiche la page d'avis pour une offre, ou None si l'offre est inconnue."""
    captures, analyses, avis = index_captures(), index_analyses(), lire_avis()
    e = _etat_un(ident, captures, analyses, avis)
    if e is None:
        return None
    c, entree = captures.get(ident), analyses.get(ident) or {}
    meta = (c or {}).get("meta") or entree.get("meta") or {}
    ext = entree.get("extraction") or {}
    description, source_capture = _description_capture(c) if c else ("", None)
    e.update(
        titre=meta.get("titre_carte") or meta.get("titre_onglet") or "",
        entreprise=(ext.get("extracteur") or {}).get("entreprise") or meta.get("entreprise_carte") or "",
        url=meta.get("url_finale"),
        extracteur=ext.get("extracteur"),
        parser=ext.get("parser"),
        description=ext.get("description") or description,
        source_description=(ext.get("source_description") or source_capture
                            or (e["capture"] or {}).get("source_description")),
        analysis=(entree.get("analyste") or {}).get("analysis"),
    )
    return e


def _copie_analyse(entree):
    if not entree or entree.get("statut") not in STATUTS_ANALYSE_FINAUX:
        return None
    an = (entree.get("analyste") or {}).get("analysis") or {}
    return {"capture": entree.get("capture"), "match_score": an.get("match_score"),
            "recommendation": an.get("recommendation"), "version_profil": entree.get("version_profil"),
            # None : analyse antérieure au versionnage des consignes
            "version_consigne": (entree.get("versions_consignes") or {}).get("analyste")}


def enregistrer_avis(ident, temps, recommandation, score, commentaire=""):
    """Écrit l'avis `temps` (aveugle / corrige) de l'offre ; renvoie l'avis complet de l'offre."""
    if not ident:
        raise ValueError("id_unique absent")
    if temps not in TEMPS_AVIS:
        raise ValueError(f"temps inconnu : {temps}")
    if recommandation not in RECOMMANDATIONS:
        raise ValueError(f"recommandation inconnue : {recommandation}")
    if not isinstance(score, int) or isinstance(score, bool) or not 0 <= score <= 100:
        raise ValueError("score attendu : entier de 0 à 100")
    commentaire = (commentaire or "").strip()
    if len(commentaire) > LONGUEUR_MAX_COMMENTAIRE:
        raise ValueError(f"commentaire de plus de {LONGUEUR_MAX_COMMENTAIRE} caractères")

    copie = _copie_analyse(index_analyses().get(ident))
    with _verrou_avis:
        tous = lire_avis()
        avis = tous.get(ident) or {}
        avis[temps] = {"recommandation": recommandation, "score": score, "commentaire": commentaire,
                       "date": f"{datetime.now():%Y-%m-%d %H:%M:%S}", "analyse_au_moment": copie}
        tous[ident] = avis
        common.DOSSIER_OUTPUT.mkdir(parents=True, exist_ok=True)
        common.ecrire_json(FICHIER_AVIS, tous)
    return avis
