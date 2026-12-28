"""
Fiche entreprise par LLM local (Ollama) : un appel par groupe de pages, sortie contrainte par un schéma JSON.
Textes recopiés mot pour mot, puis contrôlés par validators/ancrage.py ; fusion des cas clients par règles ;
résumé d'activité généré (seul champ non ancré : ses nombres doivent figurer dans les pages sources).
Entrée : data/pages/<jour>/ ; sortie : data/extraction/<jour>/entreprise.json.
"""
import json
import logging
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from pipeline import config
from pipeline.llm_client import charger_modele, generer_json
from pipeline.validators import ancrage

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────
# Schémas JSON (sortie contrainte)
# ─────────────────────────────────────────
TEXTE = {"type": "string"}


def _objet(**proprietes) -> Dict:
    return {"type": "object", "properties": proprietes, "required": list(proprietes)}


def _liste(element: Dict) -> Dict:
    return {"type": "array", "items": element}


TITRE_DESCRIPTION = _objet(titre=TEXTE, description=TEXTE)

SCHEMA_IDENTITE = _objet(
    accroche=TEXTE,
    problematique=_liste(TITRE_DESCRIPTION),
    reponse=TEXTE,
    secteurs_mis_en_avant=_liste(_objet(nom=TEXTE, accroche=TEXTE, usages=_liste(TEXTE))),
    fondateurs=_liste(_objet(nom=TEXTE, formation=TEXTE, resume=TEXTE,
                             parcours=_liste(_objet(periode=TEXTE, etape=TEXTE)))),
    historique=_liste(_objet(date=TEXTE, evenement=TEXTE)),
    garanties=_liste(TEXTE),
    normes=_liste(TEXTE),
)
SCHEMA_OFFRE = _objet(
    numero=TEXTE, nom=TEXTE, titre=TEXTE, chapeau=TEXTE,
    etapes=_liste(TITRE_DESCRIPTION),
    points_forts=_liste(TITRE_DESCRIPTION),
    cas_usage=_liste(TITRE_DESCRIPTION),
    livrables=_liste(TEXTE),
    formats=_liste(TEXTE),
    materiel=_liste(TEXTE),
    chiffres=_liste(_objet(valeur=TEXTE, libelle=TEXTE)),
    cas_clients=_liste(_objet(client=TEXTE, resultat=TEXTE, description=TEXTE, actions=_liste(TEXTE),
                              environnement=_liste(TEXTE))),
)
SCHEMA_SECTEURS = _objet(
    secteurs=_liste(TEXTE),
    cas_clients=_liste(_objet(client=TEXTE, type_organisation=TEXTE, mission=TEXTE, resultat=TEXTE,
                              confidentiel={"type": "boolean"})),
)
SCHEMA_OUTILS = _objet(
    outils=_liste(_objet(nom=TEXTE, description=TEXTE, etapes=_liste(TITRE_DESCRIPTION),
                         limites=_liste(TEXTE), garanties=_liste(TEXTE))),
)
SCHEMA_RECRUTEMENT = _objet(accroche=TEXTE, arguments=_liste(TITRE_DESCRIPTION))
SCHEMA_RESUME = _objet(resume_activite=TEXTE)

# ─────────────────────────────────────────
# Consignes
# ─────────────────────────────────────────
SYSTEME_EXTRACTION = """Tu extrais des informations d'une ou plusieurs pages du site d'une entreprise, au format JSON imposé.
Règles :
- Recopie les textes mot pour mot depuis la page : aucune reformulation, aucune traduction, aucun ajout.
- N'invente rien : une information absente de la page donne une chaîne vide ou une liste vide.
- Les marqueurs « # », « ## », « - » en début de ligne signalent titres et listes : ne les recopie pas.
- Ne recopie pas les numéros d'ordre seuls (« 01 », « 2. ») dans les titres ou les descriptions."""

CONSIGNES = {
    "identite": "Pages d'accueil et « Qui sommes-nous ». Extrais : l'accroche (titre principal), les points de la "
                "problématique (titre, description), la réponse proposée, les secteurs mis en avant (nom, accroche, "
                "usages), les fondateurs (nom, formation, résumé, parcours daté), les jalons de l'historique (date, "
                "événement), les garanties de l'environnement de production et les normes citées.",
    "offre": "Page d'une offre. Remplis chaque champ ainsi :\n"
             "- numero, nom : ligne « Offre 0X / Nom » ;\n"
             "- titre : titre principal (#) ; chapeau : la phrase qui suit le titre ;\n"
             "- etapes : étapes de la démarche numérotées « 1. », « 2. » (titre, description) ;\n"
             "- points_forts : bénéfices numérotés « 01 », « 02 », « 03 » placés sous le titre (titre, description) ;\n"
             "- cas_usage : blocs de la section « Cas d'usage » (titre, description), sans le titre de la section ;\n"
             "- livrables : éléments de la ligne « Livrables » ; formats : éléments de la ligne « Formats » ;\n"
             "- materiel : matériel informatique proposé (stations, cartes graphiques), un élément par modèle ; "
             "un lien d'accès (« Espace … ») n'est pas du matériel ;\n"
             "- chiffres : chiffres clés hors cas client (valeur avec son signe ou son unité, libellé) ;\n"
             "- cas_clients : chaque encadré de cas client : client, resultat (la phrase chiffrée), description, "
             "actions (uniquement la liste « Les actions menées »), environnement (la liste « Environnement de "
             "déploiement », sans ce libellé).\n"
             "Un champ sans contenu correspondant reste vide. Ignore le bloc « Nos autres offres ».",
    "secteurs": "Page « Secteurs & missions ». Extrais la liste des secteurs, puis chaque cas client (client, mission, "
                "résultat). Pour une mission confidentielle : client = « Mission confidentielle », type_organisation = "
                "le type d'organisation indiqué, confidentiel = true ; sinon type_organisation vide et confidentiel = "
                "false. Ignore « Voir l'offre ».",
    "outils": "Page des outils. Extrais chaque outil : nom (titre de l'outil), description, étapes d'utilisation "
              "(titre, description), limites (uniquement ce qui n'est pas traité et les mises en garde) et garanties "
              "(ce qui protège l'utilisateur : traitement local, aucune connexion). Une phrase ne va que dans un seul "
              "de ces deux champs. Ignore les libellés d'interface (boutons, champs, aperçu).",
    "recrutement": "Page « Nous rejoindre ». Extrais l'accroche (paragraphe d'introduction) et les arguments du bloc "
                   "« Travailler à l'Agence 402 » (titre, description). Ignore la liste des offres d'emploi.",
}

NOM_ENTREPRISE = "Agence 402"
SYSTEME_RESUME = f"""Tu rédiges en français 2 à 3 phrases factuelles qui décrivent l'activité de l'entreprise {NOM_ENTREPRISE},
uniquement à partir des données JSON fournies. Nomme l'entreprise, cite ses offres, ses secteurs et deux ou trois clients
non confidentiels. Pas de superlatif ; aucun nom ni chiffre absent des données, hormis le nom de l'entreprise."""

# Produit annoncé dans l'historique : « Lancement de 402 Sentinelle™ · à venir »
RE_PRODUIT_A_VENIR = re.compile(r"Lancement de (?P<nom>.+?)\s*·\s*à venir", re.IGNORECASE)
RE_NOMBRE = re.compile(r"\d+(?:[.,]\d+)?")


# ─────────────────────────────────────────
# Appels
# ─────────────────────────────────────────
def _texte_pages(dossier: Path, pages: List[Dict]) -> str:
    return "\n\n".join(
        f"=== Page : {p['url']} ===\n" + (dossier / f"{p['fichier']}.txt").read_text(encoding="utf-8")
        for p in pages
    )


def _appeler(nom: str, consigne: str, schema: Dict, pages: List[Dict], dossier: Path, controle: Dict) -> Dict:
    """Un appel LLM sur un groupe de pages, puis contrôle d'ancrage sur le texte de ces pages."""
    if not pages:
        raise RuntimeError(f"{nom} : aucune page de ce type dans la collecte")
    texte = _texte_pages(dossier, pages)
    debut = time.perf_counter()
    brut = generer_json(config.MODELE_EXTRACTION, SYSTEME_EXTRACTION, f"{consigne}\n\n{texte}", schema,
                        num_ctx=config.NUM_CTX)
    duree = round(time.perf_counter() - debut, 1)
    propre, stats = ancrage.controler(brut, texte)
    stats["duree_s"] = duree
    stats["caracteres_entree"] = len(texte)
    controle[nom] = stats
    logger.info(f"🔎 {nom} : {stats['ancrees']}/{stats['valeurs']} valeurs ancrées ({duree} s)")
    for valeur in stats["retirees"]:
        logger.warning(f"   retirée : « {valeur[:100]} »")
    return propre


# ─────────────────────────────────────────
# Règles après le LLM
# ─────────────────────────────────────────
def _fusionner_cas(groupes: List[Tuple[str, Optional[str], List[Dict]]]) -> List[Dict]:
    """
    Cas clients fusionnés par client (par type d'organisation pour une mission confidentielle).
    client, mission, description : la valeur la plus complète l'emporte ; type_organisation : seulement pour un cas
    confidentiel ; résultats, actions, environnement, offres et sources : cumulés sans doublon.
    """
    fusion: Dict[str, Dict] = {}
    for url, offre, cas_liste in groupes:
        for cas in cas_liste:
            confidentiel = bool(cas.get("confidentiel"))
            cle = ancrage.normaliser(cas.get("type_organisation", "") if confidentiel else cas.get("client", ""))
            if not cle:
                continue
            cible = fusion.setdefault(cle, {
                "client": "", "type_organisation": "", "confidentiel": False, "mission": "", "description": "",
                "resultats": [], "actions": [], "environnement": [], "offres": [], "sources": [],
            })
            for champ in ("client", "mission", "description"):
                valeur = cas.get(champ) or ""
                if len(valeur) > len(cible[champ]):
                    cible[champ] = valeur
            if confidentiel and len(cas.get("type_organisation") or "") > len(cible["type_organisation"]):
                cible["type_organisation"] = cas["type_organisation"]
            cible["confidentiel"] = cible["confidentiel"] or confidentiel
            resultat = cas.get("resultat") or ""
            if resultat and ancrage.normaliser(resultat) not in {ancrage.normaliser(r) for r in cible["resultats"]}:
                cible["resultats"].append(resultat)
            for champ in ("actions", "environnement"):
                cible[champ] += [v for v in cas.get(champ, []) if v not in cible[champ]]
            if offre and offre not in cible["offres"]:
                cible["offres"].append(offre)
            if url not in cible["sources"]:
                cible["sources"].append(url)
    return list(fusion.values())


def _produits_a_venir(historique: List[Dict], url: str) -> List[Dict]:
    produits = []
    for jalon in historique:
        trouve = RE_PRODUIT_A_VENIR.search(jalon.get("evenement", ""))
        if trouve:
            produits.append({"nom": trouve.group("nom").strip(), "statut": "à venir",
                             "date": jalon.get("date", ""), "source": url})
    return produits


def _resume(fiche: Dict, textes_sources: str, controle: Dict) -> str:
    """Résumé généré ; écarté s'il cite un nombre absent des pages sources."""
    donnees = json.dumps({k: fiche[k] for k in ("identite", "offres", "secteurs", "cas_clients")}, ensure_ascii=False)
    debut = time.perf_counter()
    resume = generer_json(config.MODELE_EXTRACTION, SYSTEME_RESUME, donnees, SCHEMA_RESUME,
                          num_ctx=config.NUM_CTX)["resume_activite"].strip()
    duree = round(time.perf_counter() - debut, 1)
    nombres_sources = set(RE_NOMBRE.findall(textes_sources))
    inconnus = [n for n in RE_NOMBRE.findall(resume) if n not in nombres_sources]
    controle["resume"] = {"duree_s": duree, "caracteres_entree": len(donnees), "ecarte": bool(inconnus),
                          "nombres_inconnus": inconnus}
    if inconnus:
        logger.warning(f"⚠️  Résumé écarté ({duree} s) : nombres absents des pages {inconnus} — « {resume[:150]} »")
        return ""
    logger.info(f"📝 Résumé ({duree} s) : {resume}")
    return resume


# ─────────────────────────────────────────
# Étape
# ─────────────────────────────────────────
def extraire(jour: str) -> Dict:
    """Construit la fiche entreprise à partir des pages collectées le <jour> et écrit entreprise.json."""
    debut_etape = time.perf_counter()
    chargement = round(charger_modele(config.MODELE_EXTRACTION, config.NUM_CTX), 1)   # hors durées des appels
    dossier = config.PAGES_DIR / jour
    pages = json.loads((dossier / "index.json").read_text(encoding="utf-8"))
    par_type: Dict[str, List[Dict]] = {}
    for page in pages:
        par_type.setdefault(page["type_page"], []).append(page)
    controle: Dict[str, Dict] = {}

    # 1. Identité (accueil + équipe)
    pages_identite = par_type.get("accueil", []) + par_type.get("equipe", [])
    identite = _appeler("identite", CONSIGNES["identite"], SCHEMA_IDENTITE, pages_identite, dossier, controle)

    # 2 à 5. Offres, une page par appel
    offres = []
    for page in par_type.get("offre", []):
        offre = _appeler(f"offre:{page['fichier']}", CONSIGNES["offre"], SCHEMA_OFFRE, [page], dossier, controle)
        offre["url_source"] = page["url"]
        offres.append(offre)

    # 6 à 8. Secteurs, outils, recrutement
    secteurs = _appeler("secteurs", CONSIGNES["secteurs"], SCHEMA_SECTEURS, par_type.get("secteurs", []),
                        dossier, controle)
    outils = _appeler("outils", CONSIGNES["outils"], SCHEMA_OUTILS, par_type.get("outils", []), dossier, controle)
    recrutement = _appeler("recrutement", CONSIGNES["recrutement"], SCHEMA_RECRUTEMENT,
                           par_type.get("recrutement", []), dossier, controle)

    # Règles : fusion des cas clients, secteurs, produits annoncés
    url_secteurs = par_type["secteurs"][0]["url"]
    groupes = [(o["url_source"], o.get("nom") or None, o.pop("cas_clients", [])) for o in offres]
    groupes.append((url_secteurs, None, secteurs.get("cas_clients", [])))
    url_equipe = (par_type.get("equipe") or pages_identite)[0]["url"]

    fiche = {
        "jour": jour,
        "modele": config.MODELE_EXTRACTION,
        "genere_le": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sources": [p["url"] for p in pages if p["type_page"] != "poste"],
        "identite": identite,
        "offres": offres,
        "secteurs": {"liste": secteurs.get("secteurs", []),
                     "mis_en_avant": identite.pop("secteurs_mis_en_avant", [])},
        "cas_clients": _fusionner_cas(groupes),
        "outils": outils.get("outils", []),
        "produits": _produits_a_venir(identite.get("historique", []), url_equipe),
        "recrutement": recrutement,
        "controle": controle,
    }

    # 9. Résumé d'activité (généré)
    textes_sources = _texte_pages(dossier, [p for p in pages if p["type_page"] != "poste"])
    fiche["resume_activite"] = _resume(fiche, textes_sources, controle)

    total = sum(s.get("valeurs", 0) for s in controle.values())
    ancrees = sum(s.get("ancrees", 0) for s in controle.values())
    duree_llm = round(sum(s["duree_s"] for s in controle.values()), 1)
    fiche["durees"] = {"chargement_modele_s": chargement, "llm_s": duree_llm,
                       "etape_s": round(time.perf_counter() - debut_etape, 1), "nb_appels": len(controle)}
    logger.info(f"📊 Ancrage global : {ancrees}/{total} ({ancrees / total:.1%}) ; "
                f"{len(offres)} offres, {len(fiche['cas_clients'])} cas clients, {len(fiche['outils'])} outils")
    logger.info(f"⏱️  LLM : {duree_llm} s sur {len(controle)} appels ; étape : {fiche['durees']['etape_s']} s")

    sortie = config.EXTRACTION_DIR / jour
    sortie.mkdir(parents=True, exist_ok=True)
    (sortie / "entreprise.json").write_text(json.dumps(fiche, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info(f"✅ Fiche entreprise -> {sortie / 'entreprise.json'}")
    return fiche
