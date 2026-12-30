"""Agents locaux du pilote (X4), deux appels Ollama par offre :
  1. Extracteur, sur le texte de page coupé (regles/coupures/) et plafonné : ancres de début et de fin de la
     description (phrases citées), entreprise, présentation de l'entreprise, lieu, date, offre expirée ;
  2. choix de la description :
     - règles fiables (SOURCES_REGLES_FIABLES : règle de site ou JSON-LD) -> description des règles ; les ancres du
       LLM servent au contrôle (rapport de longueur) ;
     - sinon (bloc générique 'html' ou rien) -> découpe du texte de page par les ancres (texte exact) ;
       ancres vides (le LLM juge qu'il n'y a pas d'offre) -> pas de description, pas de Parser ;
       ancres introuvables -> repli sur la description des règles s'il y en a une ;
     - llm_seul=True (banc) -> toujours la découpe par les ancres, sans repli : mesure de l'Extracteur ;
  3. Parser, sur la description seule : les 12 champs de parsed_data (backend/app/services/job_crew/tasks.py).
Les schémas n'utilisent pas null (comme Top Offres) : "", 0 et "non_precise" valent « absent » et sont rendus en None.
  extraire(texte_page, url, description_regles, source_regles, llm_seul)   résultat complet d'une offre (dict)
"""
import bisect
import unicodedata

import common
import extraction_sites
import llm_client

# --- Paramètres configurables ---
SOURCES_REGLES_FIABLES = ("site_bloc", "site_titre", "site_bornes", "jsonld")  # source_description de fetch.analyser_html
RATIO_MIN = 0.5  # description LLM / description des règles : en dessous ou au-dessus -> à vérifier
RATIO_MAX = 2.0
LONGUEUR_MIN_DESCRIPTION_LLM = 200  # en dessous, la découpe par ancres est jugée en échec
MOTS_PREFIXE_ANCRE = 8  # repli : premiers (début) ou derniers (fin) mots de l'ancre si la phrase entière est introuvable
NUMERIQUES_PARSER = ("salary_min", "salary_max", "experience_years")
VALEUR_NON_PRECISE = "non_precise"

SYSTEME_EXTRACTEUR = (
    "Tu lis le texte brut d'une page web d'offre d'emploi (menus, boutons, encarts et autres offres peuvent s'y "
    "trouver). Tu réponds uniquement en JSON, selon le schéma imposé. Tu n'inventes rien : un champ absent de la "
    "page vaut \"\"."
)
CONSIGNE_EXTRACTEUR = (
    "La description de l'offre est l'ensemble du texte rédigé pour cette offre, toutes sections comprises : "
    "contexte, rôle, missions, profil recherché, compétences, avantages, rémunération, télétravail, déroulé des "
    "entretiens, mentions de diversité. Elle continue après la première section : ne t'arrête pas au premier titre "
    "ni à la première liste. Elle s'arrête là où commencent les éléments de la page : boutons (postuler, "
    "enregistrer), encart de présentation de l'entreprise, offres similaires ou suggérées, pied de page.\n\n"
    "Champs à remplir :\n"
    "- ancre_debut : la première phrase de la description, recopiée mot pour mot depuis la page, sans rien "
    "corriger ni reformuler\n"
    "- ancre_fin : la dernière phrase de la description (la dernière avant les éléments de la page), recopiée mot "
    "pour mot\n"
    "- si la page ne contient pas d'offre (offre retirée, page d'erreur, liste d'offres) : ancre_debut et "
    "ancre_fin valent \"\"\n"
    "- entreprise : nom de l'entreprise qui recrute\n"
    "- presentation_entreprise : présentation de l'entreprise telle qu'écrite sur la page (encart « À propos de "
    "l'entreprise » ou équivalent), résumée en 3 phrases au plus\n"
    "- lieu : lieu du poste tel qu'indiqué\n"
    "- date_publication : date ou ancienneté de publication telle qu'écrite (ex. « il y a 3 jours », « 12/12/2026 »)\n"
    "- offre_expiree : true si la page indique que l'offre est expirée, pourvue, retirée ou ne reçoit plus de "
    "candidatures, sinon false\n"
    "- phrase_expiree : si offre_expiree vaut true, la phrase de la page qui l'indique, recopiée mot pour mot ; sinon \"\""
)
SCHEMA_EXTRACTEUR = {
    "type": "object",
    "properties": {
        "ancre_debut": {"type": "string"},
        "ancre_fin": {"type": "string"},
        "entreprise": {"type": "string"},
        "presentation_entreprise": {"type": "string"},
        "lieu": {"type": "string"},
        "date_publication": {"type": "string"},
        "offre_expiree": {"type": "boolean"},
        "phrase_expiree": {"type": "string"},
    },
    "required": ["ancre_debut", "ancre_fin", "entreprise", "presentation_entreprise", "lieu", "date_publication",
                 "offre_expiree", "phrase_expiree"],
}

SYSTEME_PARSER = (
    "Tu analyses une offre d'emploi et tu en extrais des informations structurées. "
    "Tu réponds uniquement en JSON, selon le schéma imposé. Tu n'inventes rien : un texte absent vaut \"\", "
    "un nombre absent vaut 0, une liste absente vaut [], un choix non indiqué dans l'offre vaut 'non_precise'."
)
CONSIGNE_PARSER = (  # mêmes champs et mêmes définitions que le Parser de job_crew, plus la valeur 'non_precise'
    "Champs à extraire :\n"
    "- job_objective : objectif principal du poste en une phrase\n"
    "- soft_skills : qualités humaines, comportementales mentionnées le style de l'entreprise\n"
    "- salary_min : salaire minimum en euros\n"
    "- salary_max : salaire maximum en euros\n"
    "- salary_period : 'mensuel' ou 'annuel' ; 'non_precise' si aucun salaire n'est indiqué\n"
    "- experience_years : années d'expérience requises\n"
    "- experience_level : 'débutant', 'junior', 'confirmé', 'senior' ; 'non_precise' si l'offre ne le dit pas\n"
    "- tech_stack : technologies, langages, outils mentionnés\n"
    "- contract_type : type de contrat\n"
    "- remote : 'full', 'partial', 'none' selon les infos disponibles ; 'none' seulement si l'offre exclut le "
    "télétravail, 'non_precise' si elle n'en parle pas\n"
    "- key_responsibilities : principales responsabilités\n"
    "- benefits : avantages mentionnés"
)
_LISTE_TEXTES = {"type": "array", "items": {"type": "string"}}
SCHEMA_PARSER = {
    "type": "object",
    "properties": {
        "job_objective": {"type": "string"},
        "soft_skills": _LISTE_TEXTES,
        "salary_min": {"type": "number"},
        "salary_max": {"type": "number"},
        "salary_period": {"type": "string", "enum": [VALEUR_NON_PRECISE, "mensuel", "annuel"]},
        "experience_years": {"type": "integer"},
        "experience_level": {"type": "string",
                             "enum": [VALEUR_NON_PRECISE, "débutant", "junior", "confirmé", "senior"]},
        "tech_stack": _LISTE_TEXTES,
        "contract_type": {"type": "string"},
        "remote": {"type": "string", "enum": [VALEUR_NON_PRECISE, "full", "partial", "none"]},
        "key_responsibilities": _LISTE_TEXTES,
        "benefits": _LISTE_TEXTES,
    },
    "required": ["job_objective", "soft_skills", "salary_min", "salary_max", "salary_period", "experience_years",
                 "experience_level", "tech_stack", "contract_type", "remote", "key_responsibilities", "benefits"],
}

# Versions des consignes : empreinte du message système, de la consigne et du schéma, enregistrée avec chaque résultat
# par traiter_captures.py ; change dès que l'un des trois change (pas la construction du message ni les coupures)
VERSION_EXTRACTEUR = common.empreinte(SYSTEME_EXTRACTEUR, CONSIGNE_EXTRACTEUR, SCHEMA_EXTRACTEUR)
VERSION_PARSER = common.empreinte(SYSTEME_PARSER, CONSIGNE_PARSER, SCHEMA_PARSER)

_RANG_MODE = {"exacte": 0, "normalisee": 1, "prefixe": 2}


# --- Découpe par ancres ---

def _normaliser_positions(texte):
    """(texte normalisé, position d'origine de chaque caractère) : sans casse ni accents, apostrophes unifiées,
    espaces réduits. Sert à retrouver une ancre recopiée avec de petits écarts, puis à couper le texte d'origine."""
    sortie, positions, espace = [], [], True
    for i, c in enumerate(texte):
        if c.isspace():
            if not espace:
                sortie.append(" ")
                positions.append(i)
            espace = True
            continue
        espace = False
        for d in unicodedata.normalize("NFKD", c.replace("’", "'").replace("‘", "'")):
            if unicodedata.combining(d):
                continue
            for e in d.lower():
                sortie.append(e)
                positions.append(i)
    return "".join(sortie), positions


def _chercher(texte, ancre, depuis):
    """(début, fin, mode) de la première occurrence de l'ancre à partir de `depuis`, ou None. Recherche exacte avec
    \\n lu comme une espace (texte de page à retours à la ligne, positions inchangées)."""
    ancre = ancre.replace("\n", " ")
    i = texte.replace("\n", " ").find(ancre, depuis)
    if i >= 0:
        return i, i + len(ancre), "exacte"
    norm, positions = _normaliser_positions(texte)
    cible = _normaliser_positions(ancre)[0].strip()
    if not cible:
        return None
    k = norm.find(cible, bisect.bisect_left(positions, depuis))
    if k < 0:
        return None
    return positions[k], positions[k + len(cible) - 1] + 1, "normalisee"


def _localiser(texte, ancre, depuis, cote):
    """Ancre entière, puis (repli) ses premiers mots pour le début ou ses derniers mots pour la fin."""
    ancre = (ancre or "").strip()
    if not ancre:
        return None
    trouve = _chercher(texte, ancre, depuis)
    if trouve:
        return trouve
    mots = ancre.split()
    if len(mots) <= MOTS_PREFIXE_ANCRE:
        return None
    morceau = " ".join(mots[:MOTS_PREFIXE_ANCRE] if cote == "debut" else mots[-MOTS_PREFIXE_ANCRE:])
    trouve = _chercher(texte, morceau, depuis)
    return (trouve[0], trouve[1], "prefixe") if trouve else None


def decouper(texte, ancre_debut, ancre_fin):
    """(description, mode) : texte exact entre le début de ancre_debut et la fin de ancre_fin.
    mode : exacte / normalisee / prefixe (le moins bon des deux), sans_ancres (les deux vides),
    debut_absent / fin_absente (ancre introuvable dans le texte)."""
    if not (ancre_debut or "").strip() and not (ancre_fin or "").strip():
        return "", "sans_ancres"
    d = _localiser(texte, ancre_debut, 0, "debut")
    if not d:
        return "", "debut_absent"
    f = _localiser(texte, ancre_fin, d[0], "fin")
    if not f or f[1] <= d[0]:
        return "", "fin_absente"
    mode = max(d[2], f[2], key=_RANG_MODE.get)
    return texte[d[0]:f[1]].strip(), mode


# --- Appels ---

def _vers_none(donnees, numeriques=()):
    """"" et 'non_precise' -> None ; 0 -> None pour les champs numériques ; listes laissées telles quelles."""
    res = {}
    for cle, valeur in donnees.items():
        if isinstance(valeur, str):
            valeur = valeur.strip()
            valeur = None if not valeur or valeur == VALEUR_NON_PRECISE else valeur
        elif cle in numeriques and not valeur:
            valeur = None
        res[cle] = valeur
    return res


def appeler_extracteur(texte):
    utilisateur = f"{CONSIGNE_EXTRACTEUR}\n\nTEXTE DE LA PAGE :\n{texte}"
    return llm_client.generer_json_stats(common.MODELE_EXTRACTEUR, SYSTEME_EXTRACTEUR, utilisateur,
                                         SCHEMA_EXTRACTEUR, num_ctx=common.NUM_CTX,
                                         fournisseur=common.FOURNISSEUR_EXTRACTEUR)


def appeler_parser(description):
    utilisateur = f"{CONSIGNE_PARSER}\n\nOFFRE :\n{description}"
    return llm_client.generer_json_stats(common.MODELE_PARSER, SYSTEME_PARSER, utilisateur, SCHEMA_PARSER,
                                         num_ctx=common.NUM_CTX, fournisseur=common.FOURNISSEUR_PARSER)


def extraire(texte_page, url, description_regles="", source_regles="", llm_seul=False, motif_expiree=""):
    """Résultat complet d'une offre. Une erreur d'appel est consignée dans `erreurs`, sans lever d'exception.
    Offre expirée (motif des règles ou Extracteur) : marquée (offre_expiree, phrase_expiree, origine_expiree), le
    contenu reste extrait et analysé s'il est disponible."""
    res = {"url": url, "longueur_page": len(texte_page), "llm_seul": llm_seul, "erreurs": [], "a_verifier": [],
           "extracteur": None, "parser": None, "stats_extracteur": None, "stats_parser": None,
           "description_llm": "", "mode_ancres": "", "ratio_llm_regles": None,
           "description": "", "source_description": "", "source_regles": source_regles,
           "offre_expiree": bool(motif_expiree), "phrase_expiree": motif_expiree or None,
           "origine_expiree": ["regles"] if motif_expiree else []}

    texte, retires = extraction_sites.couper_page(texte_page, url)
    res["segments_retires"] = [{"debut": d, "caracteres": n} for d, n in retires]
    res["longueur_coupee"] = len(texte)
    res["plafond_atteint"] = len(texte) > common.PLAFOND_TEXTE_LLM
    texte = texte[:common.PLAFOND_TEXTE_LLM]
    res["longueur_envoyee"] = len(texte)

    try:
        brut, res["stats_extracteur"] = appeler_extracteur(texte)
        res["extracteur"] = _vers_none(brut)
        description_llm, res["mode_ancres"] = decouper(texte, brut.get("ancre_debut"), brut.get("ancre_fin"))
        if len(description_llm) >= LONGUEUR_MIN_DESCRIPTION_LLM:
            res["description_llm"] = description_llm
        if res["stats_extracteur"]["contexte_sature"]:
            res["a_verifier"].append("contexte_sature")
        if res["extracteur"].get("offre_expiree"):
            res["offre_expiree"] = True
            res["phrase_expiree"] = res["phrase_expiree"] or res["extracteur"].get("phrase_expiree")
            res["origine_expiree"].append("llm")
    except llm_client.LLMError as e:
        res["erreurs"].append(f"extracteur : {e}")

    if res["description_llm"] and description_regles:
        res["ratio_llm_regles"] = round(len(res["description_llm"]) / len(description_regles), 2)
        if not RATIO_MIN <= res["ratio_llm_regles"] <= RATIO_MAX:
            res["a_verifier"].append("ecart_regles")

    regles_fiables = bool(description_regles) and source_regles in SOURCES_REGLES_FIABLES
    if llm_seul:
        if res["description_llm"]:
            res["description"], res["source_description"] = res["description_llm"], "llm"
    elif regles_fiables:
        res["description"], res["source_description"] = description_regles, "regles"
    elif res["mode_ancres"] == "sans_ancres":
        res["a_verifier"].append("llm_sans_description")
    elif res["description_llm"]:
        res["description"], res["source_description"] = res["description_llm"], "llm"
    elif description_regles:
        res["description"], res["source_description"] = description_regles, "regles_repli"
        res["a_verifier"].append("repli_regles")

    if not res["description"]:
        if "llm_sans_description" not in res["a_verifier"]:
            res["a_verifier"].append("sans_description")
        return res

    try:
        brut, res["stats_parser"] = appeler_parser(res["description"])
        res["parser"] = _vers_none(brut, NUMERIQUES_PARSER)
        if res["stats_parser"]["contexte_sature"]:
            res["a_verifier"].append("contexte_sature_parser")
    except llm_client.LLMError as e:
        res["erreurs"].append(f"parser : {e}")
    return res


# --- Offres France Travail (lot B) ---
INFOS_FRANCE_TRAVAIL = (("contrat", "Contrat"), ("salaire", "Salaire"), ("experience", "Expérience"))


def depuis_france_travail(ft):
    """Résultat au format d'extraire() pour une offre France Travail : pas d'Extracteur (texte de page non
    exploitable) ; description lue dans BigQuery ou l'API (france_travail.description_ft) ; entreprise, présentation
    et lieu de France Travail dans le bloc extracteur ; Parser sur la description suivie du contrat, du salaire et de
    l'expérience indiqués par France Travail ; contract_type de France Travail prioritaire sur celui du Parser."""
    description = (ft.get("description") or "").strip()
    res = {"url": ft.get("url") or "", "longueur_page": 0, "llm_seul": False, "erreurs": [], "a_verifier": [],
           "extracteur": {"entreprise": ft.get("entreprise"),
                          "presentation_entreprise": ft.get("presentation_entreprise"), "lieu": ft.get("lieu"),
                          "date_publication": ft.get("date_publication"), "offre_expiree": False,
                          "phrase_expiree": None},
           "parser": None, "stats_extracteur": None, "stats_parser": None, "description_llm": "", "mode_ancres": "",
           "ratio_llm_regles": None, "description": description,
           "source_description": f"france_travail_{ft.get('statut')}" if description else "", "source_regles": "",
           "offre_expiree": False, "phrase_expiree": None, "origine_expiree": [], "segments_retires": [],
           "longueur_coupee": 0, "plafond_atteint": False, "longueur_envoyee": 0}
    if not description:
        res["a_verifier"].append("sans_description")
        return res

    infos = [f"- {libelle} : {ft[cle]}" for cle, libelle in INFOS_FRANCE_TRAVAIL if ft.get(cle)]
    texte = description + ("\n\nInformations France Travail :\n" + "\n".join(infos) if infos else "")
    try:
        brut, res["stats_parser"] = appeler_parser(texte)
        res["parser"] = _vers_none(brut, NUMERIQUES_PARSER)
        if ft.get("contrat"):
            res["parser"]["contract_type"] = ft["contrat"]
        if res["stats_parser"]["contexte_sature"]:
            res["a_verifier"].append("contexte_sature_parser")
    except llm_client.LLMError as e:
        res["erreurs"].append(f"parser : {e}")
    return res
