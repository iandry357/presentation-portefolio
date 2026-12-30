"""Agent Analyste du pilote (X4) : compatibilité entre le profil et une offre, un appel Ollama par offre.
Entrée : le résultat de agents_extraction.extraire (description, champs du Parser, entreprise, lieu), le titre de la
carte et le profil figé (input/profil.json, écrit par exporter_profil.py). Sortie :
  - les 5 champs de `analysis` de job_crew (backend/app/services/job_crew/tasks.py) ;
  - `orientation` (angle de candidature, éléments à mettre en avant, points à préparer), destinée plus tard à
    l'Analyste et au Rédacteur de job_crew comme pré-analyse locale ; la fiche `summary` reste à job_crew.
Contrôles faits par le code, sans rien corriger : score hors bornes, recommandation incohérente avec le score, listes
vides sur une description longue, orientation vide, description courte, contexte saturé -> `a_verifier`.
Offres expirées analysées aussi (ANALYSER_EXPIREES) : une offre expirée et pertinente est marquée `a_surveiller`
(republication possible, rapprochement en X3).
  charger_profil()                       profil figé (dict) ; SystemExit s'il manque
  analyser(resultat, titre, profil)      résultat de l'Analyste pour une offre (dict)
"""
import common
import llm_client

# --- Paramètres configurables ---
ANALYSER_EXPIREES = True  # False : les offres expirées ne passent pas par l'Analyste
RECOMMANDATIONS = ("forte", "moyenne", "faible")
RECOMMANDATIONS_A_SURVEILLER = ("forte", "moyenne")  # offre expirée + l'une de ces recommandations -> a_surveiller
SEUIL_FORTE = 70  # score >= SEUIL_FORTE attendu pour 'forte' (aligné sur SEUIL_HAUT de Top Offres)
SEUIL_MOYENNE = 45  # SEUIL_MOYENNE <= score < SEUIL_FORTE attendu pour 'moyenne' (SEUIL_BAS de Top Offres)
PLAFOND_DESCRIPTION = 12000  # caractères de description envoyés à l'Analyste
LONGUEUR_DESCRIPTION_LONGUE = 1500  # au-delà, une liste strengths / gaps vide est signalée
LONGUEUR_DESCRIPTION_COURTE = 1000  # en dessous, l'analyse repose sur trop peu de texte -> description_courte
LISTES_CONTROLEES = ("strengths", "gaps")
CHAMPS_ORIENTATION = ("angle", "a_mettre_en_avant", "points_a_preparer")

SYSTEME_ANALYSTE = (
    "Tu es un consultant en recrutement. Tu évalues objectivement l'adéquation entre le profil d'un candidat et une "
    "offre d'emploi, puis tu l'aides à orienter sa candidature. Tu réponds uniquement en JSON, selon le schéma "
    "imposé, en français. Tu t'appuies seulement sur le profil et l'offre fournis : tu n'inventes ni compétence du "
    "candidat ni exigence de l'offre."
)
CONSIGNE_ANALYSTE = (  # champs de l'Analyste de job_crew + orientation ; barème aligné sur les seuils de Top Offres
    "Analyse la compatibilité entre le profil du candidat et l'offre. Critères : métier et missions, niveau "
    "d'expérience demandé, compétences techniques, secteur, conditions (contrat, lieu, télétravail).\n\n"
    "Champs à remplir :\n"
    f"- match_score : entier de 0 à 100. Barème : {SEUIL_FORTE} à 100 = le poste correspond au profil, écarts "
    f"mineurs ; {SEUIL_MOYENNE} à {SEUIL_FORTE - 1} = adéquation partielle, écarts réels ; 0 à {SEUIL_MOYENNE - 1} = "
    "poste éloigné du profil\n"
    "- strengths : points forts du profil pour ce poste, chacun rattaché à une expérience ou une technologie du "
    "profil (3 à 5 éléments, phrases courtes)\n"
    "- gaps : exigences de l'offre absentes ou faibles dans le profil (3 à 5 éléments, phrases courtes ; liste vide "
    "seulement s'il n'y en a aucune)\n"
    "- differentiators : éléments du profil qui le distinguent d'autres candidats pour ce poste (1 à 3 éléments)\n"
    f"- recommendation : 'forte' si match_score >= {SEUIL_FORTE}, 'moyenne' de {SEUIL_MOYENNE} à {SEUIL_FORTE - 1}, "
    "'faible' en dessous\n"
    "- orientation : comment orienter la candidature pour ce poste\n"
    "  - angle : 2 à 3 phrases, la façon de se présenter pour ce poste (le fil conducteur du CV et de la lettre)\n"
    "  - a_mettre_en_avant : 2 à 4 éléments, chacun nommant une expérience ou une technologie précise du profil et "
    "l'exigence de l'offre à laquelle elle répond\n"
    "  - points_a_preparer : 2 à 4 écarts sur lesquels le recruteur interrogera le candidat, chacun avec la façon "
    "d'y répondre à partir du profil"
)
_LISTE_TEXTES = {"type": "array", "items": {"type": "string"}}
SCHEMA_ANALYSTE = {
    "type": "object",
    "properties": {
        "match_score": {"type": "integer"},
        "strengths": _LISTE_TEXTES,
        "gaps": _LISTE_TEXTES,
        "differentiators": _LISTE_TEXTES,
        "recommendation": {"type": "string", "enum": list(RECOMMANDATIONS)},
        "orientation": {
            "type": "object",
            "properties": {
                "angle": {"type": "string"},
                "a_mettre_en_avant": _LISTE_TEXTES,
                "points_a_preparer": _LISTE_TEXTES,
            },
            "required": list(CHAMPS_ORIENTATION),
        },
    },
    "required": ["match_score", "strengths", "gaps", "differentiators", "recommendation", "orientation"],
}

# Version de la consigne : empreinte du message système, de la consigne (seuils compris) et du schéma, enregistrée
# avec chaque analyse par traiter_captures.py ; ne couvre pas construire_message
VERSION_ANALYSTE = common.empreinte(SYSTEME_ANALYSTE, CONSIGNE_ANALYSTE, SCHEMA_ANALYSTE)

# Libellés des champs du Parser dans le message (ordre d'affichage)
LIBELLES_PARSER = {
    "job_objective": "Objectif du poste",
    "contract_type": "Contrat",
    "experience_level": "Niveau d'expérience",
    "experience_years": "Années d'expérience",
    "salary_min": "Salaire minimum",
    "salary_max": "Salaire maximum",
    "salary_period": "Période du salaire",
    "remote": "Télétravail",
    "tech_stack": "Technologies",
    "key_responsibilities": "Responsabilités",
    "soft_skills": "Qualités attendues",
    "benefits": "Avantages",
}


def charger_profil():
    """Profil figé écrit par exporter_profil.py ; arrêt s'il manque ou s'il est vide."""
    profil = common.lire_json(common.FICHIER_PROFIL)
    if not profil or not profil.get("texte_profil"):
        raise SystemExit(f"Profil absent ou vide : {common.FICHIER_PROFIL} (lancer d'abord python exporter_profil.py)")
    return profil


def recommandation_attendue(score):
    if score >= SEUIL_FORTE:
        return "forte"
    return "moyenne" if score >= SEUIL_MOYENNE else "faible"


def _formater_cibles(cibles):
    return "\n".join(f"- {c['intitule']} ({c['niveau']}) : {c['description']}" for c in cibles)


def _formater_parser(parser):
    lignes = []
    for cle, libelle in LIBELLES_PARSER.items():
        valeur = (parser or {}).get(cle)
        if valeur in (None, "", []):
            continue
        if isinstance(valeur, list):
            valeur = ", ".join(str(v) for v in valeur)
        lignes.append(f"- {libelle} : {valeur}")
    return "\n".join(lignes) or "- (aucun champ extrait)"


def construire_message(resultat, titre, profil):
    ext = resultat.get("extracteur") or {}
    offre = [
        f"Titre : {titre or 'inconnu'}",
        f"Entreprise : {ext.get('entreprise') or 'inconnue'}",
        f"Présentation de l'entreprise : {ext.get('presentation_entreprise') or 'non indiquée'}",
        f"Lieu : {ext.get('lieu') or 'inconnu'}",
        f"Champs extraits :\n{_formater_parser(resultat.get('parser'))}",
        f"Description :\n{resultat['description'][:PLAFOND_DESCRIPTION]}",
    ]
    cibles = _formater_cibles(profil.get("cibles") or [])
    return (
        f"{CONSIGNE_ANALYSTE}\n\n"
        f"PROFIL DU CANDIDAT\n{profil['texte_profil']}\n\n"
        + (f"CIBLES DE POSTES DU CANDIDAT\n{cibles}\n\n" if cibles else "")
        + "OFFRE\n" + "\n".join(offre)
    )


def _nettoyer(valeur):
    """Listes : éléments texte non vides, sans espaces superflus ; dictionnaires nettoyés récursivement."""
    if isinstance(valeur, list):
        return [v.strip() for v in valeur if isinstance(v, str) and v.strip()]
    if isinstance(valeur, dict):
        return {k: _nettoyer(v) for k, v in valeur.items()}
    if isinstance(valeur, str):
        return valeur.strip()
    return valeur


def _controler(analysis, longueur_description):
    """Codes « à vérifier » ; rien n'est corrigé."""
    codes = []
    score = analysis.get("match_score")
    if not isinstance(score, int) or not 0 <= score <= 100:
        codes.append("score_hors_bornes")
    elif analysis.get("recommendation") != recommandation_attendue(score):
        codes.append("recommandation_incoherente")
    if longueur_description >= LONGUEUR_DESCRIPTION_LONGUE:
        codes.extend(f"{cle}_vide" for cle in LISTES_CONTROLEES if not analysis.get(cle))
    orientation = analysis.get("orientation") or {}
    if any(not orientation.get(cle) for cle in CHAMPS_ORIENTATION):
        codes.append("orientation_vide")
    if longueur_description < LONGUEUR_DESCRIPTION_COURTE:
        codes.append("description_courte")
    return codes


def analyser(resultat, titre, profil):
    """Résultat de l'Analyste pour une offre ; une erreur d'appel est consignée dans `erreurs`, sans exception.
    statut : ok / sans_description / expiree_ignoree / erreur."""
    res = {"statut": "", "analysis": None, "stats": None, "a_verifier": [], "erreurs": [], "a_surveiller": False,
           "offre_expiree": bool(resultat.get("offre_expiree")), "version_profil": profil.get("version_profil"),
           "modele": llm_client.libelle(common.FOURNISSEUR_ANALYSTE, common.MODELE_ANALYSTE)}
    if not resultat.get("description"):
        res["statut"] = "sans_description"
        return res
    if res["offre_expiree"] and not ANALYSER_EXPIREES:
        res["statut"] = "expiree_ignoree"
        return res
    try:
        analysis, res["stats"] = llm_client.generer_json_stats(
            common.MODELE_ANALYSTE, SYSTEME_ANALYSTE, construire_message(resultat, titre, profil), SCHEMA_ANALYSTE,
            num_ctx=common.NUM_CTX, fournisseur=common.FOURNISSEUR_ANALYSTE)
    except llm_client.LLMError as e:
        res["statut"] = "erreur"
        res["erreurs"].append(f"analyste : {e}")
        return res
    analysis = _nettoyer(analysis)
    res["analysis"] = analysis
    res["statut"] = "ok"
    res["a_verifier"] = _controler(analysis, len(resultat["description"]))
    if res["stats"]["contexte_sature"]:
        res["a_verifier"].append("contexte_sature")
    res["a_surveiller"] = res["offre_expiree"] and analysis.get("recommendation") in RECOMMANDATIONS_A_SURVEILLER
    return res
