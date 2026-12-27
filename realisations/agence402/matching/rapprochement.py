"""
Rapprochement postes × profil par LLM local (Ollama), sortie contrainte par un schéma JSON.
Un appel par poste : statut de chaque critère numéroté (« Votre profil » P1…, « Les plus » A1…) avec une preuve
recopiée du profil ou des faits du candidat et une justification, puis synthèse (points forts, écarts, angle de
candidature, un conseil par étape du processus) ; les fondateurs (entreprise.json du jour) sont fournis au LLM.
Règles : balises HTML retirées du profil ; critère d'années d'expérience écarté (années hors stages et années de
recherche calculées à part, pour information) ; preuves contrôlées par ancrage tolérant aux accents perdus du
profil ; « couvert » rétrogradé en « partiel » si la preuve est absente, non ancrée, ou sans terme significatif commun
avec le critère ; années de recherche communes avec les fondateurs (sans LLM) ; score et niveau calculés à partir
des statuts retenus (config.VALEURS_STATUT, POIDS_*, SEUILS_NIVEAU).
Cache : rien n'est recalculé si la version du profil, le modèle, les consignes et les fondateurs sont inchangés, sauf
les postes dont l'empreinte a changé (dernier rapprochement.json d'un jour <= <jour> ; le supprimer pour forcer).
Entrée : data/extraction/<jour>/postes.json et entreprise.json, data/profil.json ;
sortie : data/extraction/<jour>/rapprochement.json.
"""
import hashlib
import html
import json
import logging
import re
import time
from datetime import date, datetime, timezone
from typing import Dict, List, Optional, Set, Tuple

from pipeline import config
from pipeline.llm_client import charger_modele, generer_json
from pipeline.validators import ancrage

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────
# Schéma JSON (sortie contrainte)
# ─────────────────────────────────────────
TEXTE = {"type": "string"}
STATUTS_LLM = ["couvert", "partiel", "absent"]
EVALUATION = {
    "type": "object",
    "properties": {"id": TEXTE, "statut": {"type": "string", "enum": STATUTS_LLM}, "preuve": TEXTE,
                   "justification": TEXTE},
    "required": ["id", "statut", "preuve", "justification"],
}
SCHEMA = {
    "type": "object",
    "properties": {
        "evaluations": {"type": "array", "items": EVALUATION},
        "points_forts": {"type": "array", "items": TEXTE},
        "ecarts": {"type": "array", "items": TEXTE},
        "angle_candidature": TEXTE,
        "preparation": {"type": "array", "items": {
            "type": "object", "properties": {"id": TEXTE, "conseil": TEXTE}, "required": ["id", "conseil"]}},
    },
    "required": ["evaluations", "points_forts", "ecarts", "angle_candidature", "preparation"],
}

SYSTEME = """Tu évalues l'adéquation entre le profil d'un candidat et une offre d'emploi, au format JSON imposé.
Règles :
- Évalue chaque critère numéroté (P1, P2… puis A1, A2…), une entrée par critère avec son id :
  « couvert » si le profil ou les faits du candidat démontrent l'élément demandé, « partiel » s'ils le démontrent en
  partie ou par une expérience voisine, « absent » sinon.
- La preuve doit démontrer l'élément demandé lui-même : un intitulé de poste, un nom de client ou une liste de
  technologies qui ne cite pas cet élément ne prouve rien.
- Si le critère cite plusieurs éléments (par exemple Python et PyTorch), « couvert » exige qu'ils soient tous
  démontrés ; sinon « partiel ».
- preuve : un seul extrait recopié mot pour mot du profil ou des faits du candidat, sans reformulation ; chaîne vide
  si le critère est absent.
- justification : une phrase qui dit en quoi la preuve démontre le critère, ou ce qui manque.
- N'invente aucune expérience, aucun diplôme, aucune certification, aucun chiffre.
- points_forts et ecarts : 3 à 5 phrases courtes chacun, fondées sur le profil et l'offre.
- angle_candidature : 2 à 3 phrases sur ce que le candidat peut mettre en avant pour ce poste et cette entreprise ;
  quand le poste ou l'entreprise valorise la recherche, mets en avant le parcours de recherche du candidat face à
  celui des fondateurs.
- preparation : un conseil concret par étape du processus de recrutement (E1, E2…), avec son id."""

# Mots trop généraux pour établir la pertinence d'une preuve (comparés après normalisation sans accents)
MOTS_VIDES = [
    "dans", "pour", "avec", "sans", "entre", "votre", "vous", "nous", "leur", "leurs", "ainsi", "comme", "tout",
    "toute", "tous", "plus", "moins", "bonne", "bonnes", "base", "bases", "capacité", "intérêt", "pratique",
    "maîtrise", "connaissance", "expérience", "compréhension", "aisance", "équivalent", "claire", "notamment",
    "mise", "cette", "chez", "autre", "autres", "depuis", "projet", "projets",
]
MOTS_VIDES_NORM = {ancrage.normaliser(m, ascii_seul=True) for m in MOTS_VIDES}
RE_TERME = re.compile(r"[a-z0-9]+")

RE_BALISE = re.compile(r"<[^>]+>")
RE_ESPACES_LIGNE = re.compile(r"[ \t]+")
RE_BLOC = re.compile(r"(?=\[EXPERIENCE\] )")
RE_EXPERIENCE = re.compile(
    r"\[EXPERIENCE\] (?P<titre>[^\n]+)\nPériode : (?P<debut>\d{4}-\d{2}-\d{2}) à (?P<fin>\d{4}-\d{2}-\d{2}|aujourd'hui)"
)
RE_CRITERE_EXPERIENCE = re.compile(config.MOTIF_CRITERE_EXPERIENCE, re.IGNORECASE)
RE_STAGE = re.compile(config.MOTIF_STAGE, re.IGNORECASE)
RE_RECHERCHE = re.compile(config.MOTIF_RECHERCHE, re.IGNORECASE)
RE_RECHERCHE_FONDATEURS = re.compile(config.MOTIF_RECHERCHE_FONDATEURS, re.IGNORECASE)
RE_ANNEES_FAIT = re.compile(r"\s*\((\d{4})(?:\s*[-–]\s*(\d{4}))?\)\s*$")    # « … (2018-2019) » en fin de fait
RE_ANNEES_PERIODE = re.compile(r"^\s*(\d{4})(?:\s*[-–]\s*(\d{4}))?\s*$")    # « 2020 », « 2021 – 2025 »
NOM_FICHIER = "rapprochement.json"


# ─────────────────────────────────────────
# Règles
# ─────────────────────────────────────────
def _sans_html(texte: str) -> str:
    """Balises HTML remplacées par un espace, entités décodées, espaces réduits ligne par ligne."""
    texte = html.unescape(RE_BALISE.sub(" ", texte))
    return "\n".join(RE_ESPACES_LIGNE.sub(" ", ligne).strip() for ligne in texte.splitlines())


def _annees(periodes: List[Tuple[date, date]]) -> float:
    """Durée de l'union des périodes, en années."""
    jours, borne = 0, None
    for debut, fin in sorted(periodes):
        if borne and debut < borne:
            debut = borne
        if fin > debut:
            jours += (fin - debut).days
            borne = fin if not borne or fin > borne else borne
    return round(jours / 365.25, 1)


def _experience(texte_profil: str, jour: str) -> Dict:
    """Années hors stages et années de recherche (stages compris), « aujourd'hui » = <jour>."""
    hors_stages, recherche, detail = [], [], []
    for bloc in RE_BLOC.split(texte_profil):
        m = RE_EXPERIENCE.match(bloc)
        if not m:
            continue
        stage = bool(RE_STAGE.search(m["titre"]))
        de_recherche = bool(RE_RECHERCHE.search(bloc))
        debut = date.fromisoformat(m["debut"])
        fin = date.fromisoformat(jour) if m["fin"] == "aujourd'hui" else date.fromisoformat(m["fin"])
        detail.append({"titre": m["titre"].strip(), "debut": m["debut"], "fin": m["fin"], "stage": stage,
                       "recherche": de_recherche})
        if not stage:
            hors_stages.append((debut, fin))
        if de_recherche:
            recherche.append((debut, fin))
    return {"annees_hors_stages": _annees(hors_stages), "annees_recherche": _annees(recherche),
            "experiences": detail}


def _plage(debut: str, fin: Optional[str]) -> range:
    return range(int(debut), int(fin or debut) + 1)


def _annees_communes(faits_recherche: List[str], fondateurs: List[Dict]) -> Dict:
    """Années où le candidat et un fondateur faisaient de la recherche (faits « Recherche : » × parcours)."""
    candidat: Dict[int, List[str]] = {}
    for fait in faits_recherche:
        m = RE_ANNEES_FAIT.search(fait)
        if not m:
            continue
        libelle = fait[len(config.PREFIXE_FAIT_RECHERCHE):m.start()].strip()
        for annee in _plage(m[1], m[2]):
            candidat.setdefault(annee, []).append(libelle)

    cote_fondateurs: Dict[int, List[Dict]] = {}
    for f in fondateurs:
        for etape in f.get("parcours", []):
            m = RE_ANNEES_PERIODE.match(etape.get("periode", ""))
            if not m or not RE_RECHERCHE_FONDATEURS.search(etape.get("etape", "")):
                continue
            for annee in _plage(m[1], m[2]):
                cote_fondateurs.setdefault(annee, []).append(
                    {"nom": f.get("nom", ""), "etape": etape["etape"], "periode": etape["periode"]})

    communes = [{"annee": a, "candidat": candidat[a], "fondateurs": cote_fondateurs[a]}
                for a in sorted(set(candidat) & set(cote_fondateurs))]
    lignes = [f"{c['annee']} : vous, {' ; '.join(c['candidat'])} — "
              + " ; ".join(f"{f['nom']}, {f['etape']} ({f['periode']})" for f in c["fondateurs"])
              for c in communes]
    return {"annees_communes": communes, "texte": "\n".join(lignes)}


def _termes(texte: str) -> Set[str]:
    """Racines des termes significatifs, sans accents (profil et critères comparables)."""
    norm = ancrage.normaliser(texte, ascii_seul=True)
    return {t[:config.LONGUEUR_RACINE] for t in RE_TERME.findall(norm)
            if len(t) >= config.LONGUEUR_MIN_TERME and t not in MOTS_VIDES_NORM}


def _niveau(score: int) -> str:
    return next(nom for seuil, nom in config.SEUILS_NIVEAU if score >= seuil)


def _moyenne(criteres: List[Dict]) -> Optional[float]:
    comptes = [c for c in criteres if c["statut"] != "hors_score"]
    if not comptes:
        return None
    return sum(config.VALEURS_STATUT[c["statut_retenu"]] for c in comptes) / len(comptes)


def _score(criteres_profil: List[Dict], criteres_atouts: List[Dict]) -> Tuple[int, Optional[float], Optional[float]]:
    sp, sa = _moyenne(criteres_profil), _moyenne(criteres_atouts)
    parts = [(config.POIDS_PROFIL, sp), (config.POIDS_ATOUTS, sa)]
    poids = sum(p for p, s in parts if s is not None)
    score = round(100 * sum(p * s for p, s in parts if s is not None) / poids) if poids else 0
    return score, sp, sa


def _empreinte(contenu) -> str:
    return hashlib.sha256(json.dumps(contenu, ensure_ascii=False).encode("utf-8")).hexdigest()[:12]


def _empreinte_consignes() -> str:
    return _empreinte([SYSTEME, SCHEMA, config.CONTEXTE_CANDIDAT, config.MOTIF_CRITERE_EXPERIENCE])


def _cache(jour: str, cle: Tuple) -> Optional[Dict]:
    """Dernier rapprochement.json d'un jour <= <jour>, s'il a la même clé (profil, modèle, consignes, fondateurs)."""
    fichiers = sorted(f for f in config.EXTRACTION_DIR.glob(f"*/{NOM_FICHIER}") if f.parent.name <= jour)
    if not fichiers:
        return None
    precedent = json.loads(fichiers[-1].read_text(encoding="utf-8"))
    cle_precedente = (precedent.get("version_profil"), precedent.get("modele"), precedent.get("version_consignes"),
                      precedent.get("empreinte_fondateurs"))
    return precedent if cle_precedente == cle else None


def _texte_fondateurs(fondateurs: List[Dict]) -> str:
    lignes = []
    for f in fondateurs:
        parcours = " ; ".join(f"{p.get('periode', '')} {p.get('etape', '')}".strip() for p in f.get("parcours", []))
        lignes.append(f"- {f.get('nom', '')} ({f.get('formation', '')}) : {f.get('resume', '')} Parcours : {parcours}")
    return "\n".join(lignes)


# ─────────────────────────────────────────
# Appel
# ─────────────────────────────────────────
def _message(poste: Dict, criteres: List[Tuple[str, str]], etapes: List[Tuple[str, str]], texte_profil: str,
             fondateurs: str) -> str:
    lignes = [
        f"=== Offre : {poste['titre']} (Agence 402) ===",
        poste["introduction"],
        "Missions :", *[f"- {m}" for m in poste["missions"]],
        "Pourquoi ce poste :", *[f"- {p}" for p in poste["pourquoi"]],
        "Critères à évaluer :", *[f"{i} : {c}" for i, c in criteres],
        "Étapes du processus de recrutement :", *[f"{i} : {e}" for i, e in etapes],
        "",
        "=== Fondateurs de l'Agence 402 ===",
        fondateurs or "(non disponibles)",
        "",
        "=== Profil du candidat ===",
        texte_profil,
        "",
        "=== Faits du candidat (formation, langues, recherche, réalisations du portfolio) ===",
        *[f"- {r}" for r in config.CONTEXTE_CANDIDAT],
    ]
    return "\n".join(lignes)


def _evaluer(poste: Dict, texte_profil: str, fondateurs: str, source_norm: str, controle: Dict) -> Dict:
    """Un appel LLM pour un poste, puis règles : critères rattachés par id, ancrage et pertinence des preuves."""
    criteres, hors_score = [], []
    for prefixe, section in (("P", "profil"), ("A", "atouts")):
        for n, critere in enumerate(poste[section], start=1):
            if RE_CRITERE_EXPERIENCE.search(critere):
                hors_score.append((section, critere))
            else:
                criteres.append((f"{prefixe}{n}", critere, section))
    etapes = [(f"E{n}", e) for n, e in enumerate(poste["processus"], start=1)]

    debut = time.perf_counter()
    brut = generer_json(config.MODELE_RAPPROCHEMENT, SYSTEME,
                        _message(poste, [(i, c) for i, c, _ in criteres], etapes, texte_profil, fondateurs), SCHEMA,
                        num_ctx=config.NUM_CTX)
    duree = round(time.perf_counter() - debut, 1)

    par_id = {e.get("id", "").strip(): e for e in brut.get("evaluations", [])}
    resultat = {"profil": [], "atouts": []}
    for section, critere in hors_score:
        resultat[section].append({"critere": critere, "statut": "hors_score", "statut_retenu": "hors_score",
                                  "preuve": "", "justification": ""})
    for identifiant, critere, section in criteres:
        evaluation = par_id.get(identifiant)
        if not evaluation:
            logger.warning(f"   {poste['id_poste']} {identifiant} non évalué par le LLM")
            resultat[section].append({"critere": critere, "statut": "non_evalue", "statut_retenu": "non_evalue",
                                      "preuve": "", "justification": ""})
            continue
        statut, preuve = evaluation["statut"], (evaluation.get("preuve") or "").strip()
        retenu = statut
        if preuve:
            controle["preuves"] += 1
            if ancrage.contient(source_norm, preuve, ascii_seul=True):
                controle["ancrees"] += 1
            else:
                controle["retirees"].append(preuve)
                logger.warning(f"   preuve retirée ({poste['id_poste']} {identifiant}) : « {preuve[:100]} »")
                preuve = ""
        if statut == "couvert" and not preuve:
            retenu = "partiel"
        elif statut == "couvert" and not (_termes(preuve) & _termes(critere)):
            retenu = "partiel"
            controle["non_pertinentes"].append({"id_poste": poste["id_poste"], "id": identifiant,
                                                "critere": critere, "preuve": preuve})
            logger.warning(f"   preuve sans terme commun ({poste['id_poste']} {identifiant}) : "
                           f"« {critere[:60]} » <- « {preuve[:60]} »")
        resultat[section].append({"critere": critere, "statut": statut, "statut_retenu": retenu, "preuve": preuve,
                                  "justification": (evaluation.get("justification") or "").strip()})

    conseils = {c.get("id", "").strip(): c.get("conseil", "") for c in brut.get("preparation", [])}
    return {
        "criteres_profil": resultat["profil"],
        "criteres_atouts": resultat["atouts"],
        "points_forts": brut.get("points_forts", []),
        "ecarts": brut.get("ecarts", []),
        "angle_candidature": brut.get("angle_candidature", ""),
        "preparation": [{"etape": e, "conseil": conseils.get(i, "")} for i, e in etapes],
        "duree_s": duree,
    }


# ─────────────────────────────────────────
# Étape
# ─────────────────────────────────────────
def rapprocher(jour: str) -> Dict:
    """Rapproche chaque poste du <jour> du profil figé et écrit rapprochement.json."""
    debut_etape = time.perf_counter()
    dossier = config.EXTRACTION_DIR / jour
    postes = json.loads((dossier / "postes.json").read_text(encoding="utf-8"))
    profil = json.loads(config.FICHIER_PROFIL.read_text(encoding="utf-8"))
    texte_profil = _sans_html(profil["texte_profil"])
    version_profil = profil["version_profil"]

    chemin_entreprise = dossier / "entreprise.json"
    fondateurs_liste = []
    if chemin_entreprise.exists():
        fondateurs_liste = json.loads(chemin_entreprise.read_text(encoding="utf-8")).get("identite", {}).get(
            "fondateurs", [])
    if not fondateurs_liste:
        logger.warning(f"⚠️  Fondateurs absents ({chemin_entreprise}) : pas d'années communes")
    fondateurs = _texte_fondateurs(fondateurs_liste)
    faits_recherche = [f for f in config.CONTEXTE_CANDIDAT if f.startswith(config.PREFIXE_FAIT_RECHERCHE)]
    proximite = _annees_communes(faits_recherche, fondateurs_liste)
    for ligne in proximite["texte"].splitlines():
        logger.info(f"🔬 {ligne}")

    consignes = _empreinte_consignes()
    empreinte_fondateurs = _empreinte(fondateurs_liste)
    precedent = _cache(jour, (version_profil, config.MODELE_RAPPROCHEMENT, consignes, empreinte_fondateurs))
    cache = {p["id_poste"]: p for p in (precedent or {}).get("postes", [])}

    source_norm = ancrage.normaliser(texte_profil + "\n" + "\n".join(config.CONTEXTE_CANDIDAT), ascii_seul=True)
    experience = _experience(texte_profil, jour)

    a_calculer = [p for p in postes if cache.get(p["id_poste"], {}).get("empreinte") != p["empreinte"]]
    chargement = round(charger_modele(config.MODELE_RAPPROCHEMENT, config.NUM_CTX), 1) if a_calculer else 0.0
    controle = {"preuves": 0, "ancrees": 0, "retirees": [], "non_pertinentes": []}

    resultats = []
    for poste in postes:
        anterieur = cache.get(poste["id_poste"])
        if anterieur and anterieur.get("empreinte") == poste["empreinte"]:
            evaluation = {k: anterieur[k] for k in ("criteres_profil", "criteres_atouts", "points_forts", "ecarts",
                                                    "angle_candidature", "preparation")}
            evaluation["duree_s"], depuis_cache = 0.0, True
        else:
            evaluation = _evaluer(poste, texte_profil, fondateurs, source_norm, controle)
            depuis_cache = False
        score, sp, sa = _score(evaluation["criteres_profil"], evaluation["criteres_atouts"])
        resultats.append({
            "id_poste": poste["id_poste"],
            "titre": poste["titre"],
            "empreinte": poste["empreinte"],
            "score": score,
            "niveau": _niveau(score),
            "score_profil": round(sp, 3) if sp is not None else None,
            "score_atouts": round(sa, 3) if sa is not None else None,
            "experience": {"exigence": poste["experience"], "annees_hors_stages": experience["annees_hors_stages"],
                           "annees_recherche": experience["annees_recherche"]},
            **evaluation,
            "depuis_cache": depuis_cache,
        })
        suffixe = " [cache]" if depuis_cache else f" ({evaluation['duree_s']} s)"
        logger.info(f"🎯 {poste['titre']} : {score}/100 ({_niveau(score)}){suffixe}")

    duree_llm = round(sum(r["duree_s"] for r in resultats), 1)
    sortie_doc = {
        "jour": jour,
        "modele": config.MODELE_RAPPROCHEMENT,
        "version_profil": version_profil,
        "version_consignes": consignes,
        "empreinte_fondateurs": empreinte_fondateurs,
        "genere_le": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "experience": experience,
        "recherche": {"faits": faits_recherche, "fondateurs": fondateurs_liste},
        "proximite": proximite,
        "postes": resultats,
        "controle": controle,
        "durees": {"chargement_modele_s": chargement, "llm_s": duree_llm,
                   "etape_s": round(time.perf_counter() - debut_etape, 1), "nb_appels": len(a_calculer)},
    }
    logger.info(f"📊 Preuves ancrées : {controle['ancrees']}/{controle['preuves']}, "
                f"{len(controle['non_pertinentes'])} sans terme commun ; "
                f"{len(a_calculer)} postes calculés, {len(postes) - len(a_calculer)} repris du cache ; "
                f"expérience hors stages : {experience['annees_hors_stages']} ans, "
                f"recherche : {experience['annees_recherche']} ans, "
                f"{len(proximite['annees_communes'])} années communes avec les fondateurs")

    dossier.mkdir(parents=True, exist_ok=True)
    (dossier / NOM_FICHIER).write_text(json.dumps(sortie_doc, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info(f"✅ Rapprochement -> {dossier / NOM_FICHIER}")
    return sortie_doc
