"""Comparaison des modèles des agents locaux (backlog 10) : plan de configurations (input/plan_comparaison.json),
bancs lancés pour chacune, suivi cumulé et rapport comparatif.
  python comparer_modeles.py --lancer                                    configurations actives du plan
  python comparer_modeles.py --lancer --configs qwen36-35b-a3b,gpt-oss-20b-low
  python comparer_modeles.py --rapport                                   dernière passe réussie de chaque configuration
  python comparer_modeles.py --rapport --toutes                          toutes les passes du suivi
Pour chaque configuration : modèles déchargés (Ollama et LM Studio : VRAM libérée) ; LM Studio : modèle chargé par
l'API avec le contexte et les options du plan ; Ollama : contexte fixé par NUM_CTX ; banc de l'Extracteur sur les
captures du jour du plan ; banc de l'Analyste sur le banc de l'Extracteur de la configuration de référence (mêmes
descriptions pour tous). Réglages LM Studio absents de l'API de chargement (experts sur le processeur, raisonnement) :
à faire à la main, consignés dans `notes`.
Passe d'un banc repérée par le dossier créé pendant l'appel (nom à la minute près) : deux passes du même modèle dans
la même minute partageraient leur dossier.
Accord avec mon avis : avis corrigé, sinon à l'aveugle (output/avis.json), par id_unique ; biais = score de l'Analyste
moins mon score (positif : l'Analyste note plus haut).
Sorties : output/comparaison/suivi.json (cumulé), output/comparaison/rapport_<AAAA-MM-JJ_HH-MM>.csv et .md (local,
hors Git : données personnelles possibles dans les passes)."""
import argparse
import csv
import json
import statistics
import time
from collections import Counter
from datetime import datetime

import agents_extraction
import banc_analyste
import banc_extracteur
import common
import etat_offres
import llm_client

# --- Paramètres configurables ---
FICHIER_PLAN = common.DOSSIER_INPUT / "plan_comparaison.json"
DOSSIER_COMPARAISON = common.DOSSIER_OUTPUT / "comparaison"
FICHIER_SUIVI = DOSSIER_COMPARAISON / "suivi.json"
SEUIL_COMPLETE = banc_extracteur.SEUIL_COMPLETE
ETAPES = ("extracteur", "analyste")
PREFIXE_EXTRACTEUR = "banc_extracteur_"
PREFIXE_ANALYSTE = "banc_analyste_"
# Valeurs de common modifiées pour chaque configuration, remises à leur valeur de départ avant la suivante
VARIABLES_CONFIGURATION = ("FOURNISSEUR_EXTRACTEUR", "FOURNISSEUR_PARSER", "FOURNISSEUR_ANALYSTE", "MODELE_EXTRACTEUR",
                           "MODELE_PARSER", "MODELE_ANALYSTE", "NUM_CTX")
COLONNES_RAPPORT = [
    "nom", "date", "modele", "contexte", "chargement", "requete", "notes", "duree_chargement_s", "erreur",
    "passe_extracteur", "ext_n", "ext_erreurs", "ext_json_invalides", "ancres_exactes", "ancres_normalisees",
    "ancres_prefixe", "ancres_absentes", "sans_ancres", "completude", "expirees", "ext_a_verifier",
    "duree_extracteur_med_s", "duree_parser_med_s", "tokens_extracteur_max", "contextes_satures", "reponses_coupees",
    "passe_analyste", "source_analyste", "an_n", "an_ok", "an_erreurs", "forte", "moyenne", "faible", "score_med",
    "score_min", "score_max", "duree_analyste_med_s", "tokens_analyste_max", "avis_n", "ecart_abs_moyen",
    "biais_moyen", "accord_reco",
]
# Colonnes du tableau console et Markdown : (titre, clé)
COLONNES_RESUME = [
    ("configuration", "nom"), ("ancres ex/norm/abs", "ancres"), ("complétude", "completude"),
    ("err ext", "ext_erreurs"), ("durée ext+parser", "durees_ext"), ("f/m/f", "recos"), ("score méd", "score_med"),
    ("avis", "avis_n"), ("écart abs", "ecart_abs_moyen"), ("biais", "biais_moyen"), ("accord reco", "accord_reco"),
    ("durée an.", "duree_analyste_med_s"), ("err an.", "an_erreurs"),
]
# Clés de load_config (LM Studio) masquées à l'affichage du chargement ; gardées dans le suivi
CLES_CHARGEMENT_MASQUEES = ("prompt_template",)
PREFIXES_CHARGEMENT_MASQUES = ("speculative_",)

_VALEURS_DEPART = {nom: getattr(common, nom) for nom in VARIABLES_CONFIGURATION}


# --- Plan et suivi ---

def charger_plan(chemin=FICHIER_PLAN):
    """Plan contrôlé ; SystemExit avec la cause si le fichier manque ou est mal formé."""
    try:
        plan = json.loads(chemin.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise SystemExit(f"Plan introuvable : {chemin}") from None
    except json.JSONDecodeError as e:
        raise SystemExit(f"{chemin} mal formé, ligne {e.lineno}, colonne {e.colno} : {e.msg}") from None
    configurations = plan.get("configurations") if isinstance(plan, dict) else None
    if not isinstance(configurations, list) or not configurations:
        raise SystemExit(f"{chemin} : liste 'configurations' absente ou vide")
    if not plan.get("jour"):
        raise SystemExit(f"{chemin} : 'jour' absent")
    noms = []
    for i, c in enumerate(configurations, 1):
        manquants = [k for k in ("nom", "fournisseur", "modele") if not c.get(k)]
        if manquants:
            raise SystemExit(f"{chemin} : configuration n° {i}, champ(s) manquant(s) : {', '.join(manquants)}")
        if c["fournisseur"] not in common.FOURNISSEURS:
            raise SystemExit(f"{chemin} : {c['nom']}, fournisseur inconnu : {c['fournisseur']}")
        inconnues = [e for e in c.get("etapes") or [] if e not in ETAPES]
        if inconnues:
            raise SystemExit(f"{chemin} : {c['nom']}, étape(s) inconnue(s) : {', '.join(inconnues)}")
        noms.append(c["nom"])
    doublons = [n for n, k in Counter(noms).items() if k > 1]
    if doublons:
        raise SystemExit(f"{chemin} : nom(s) en double : {', '.join(doublons)}")
    if plan.get("reference") and plan["reference"] not in noms:
        raise SystemExit(f"{chemin} : référence inconnue : {plan['reference']}")
    return plan


def lire_suivi():
    return common.lire_json(FICHIER_SUIVI, []) or []


def ecrire_suivi(suivi):
    DOSSIER_COMPARAISON.mkdir(parents=True, exist_ok=True)
    common.ecrire_json(FICHIER_SUIVI, suivi)


def _passes(prefixe):
    return {d.name for d in common.DOSSIER_OUTPUT.glob(f"{prefixe}*") if d.is_dir()}


def _nouvelle_passe(prefixe, avant):
    nouvelles = sorted(_passes(prefixe) - avant)
    return nouvelles[-1] if nouvelles else None


def _derniere_passe_reference(suivi, reference, jour):
    for entree in reversed(suivi):
        if (entree.get("nom") == reference and entree.get("jour") == jour and entree.get("passe_extracteur")
                and not entree.get("erreur")):
            return entree["passe_extracteur"]
    return None


# --- Lancement ---

def appliquer(config):
    """Fournisseur, modèle et contexte de la configuration pour les trois agents ; paramètres de requête."""
    for nom, valeur in _VALEURS_DEPART.items():
        setattr(common, nom, valeur)
    fournisseur, modele = config["fournisseur"], config["modele"]
    common.FOURNISSEUR_EXTRACTEUR = common.FOURNISSEUR_PARSER = common.FOURNISSEUR_ANALYSTE = fournisseur
    common.MODELE_EXTRACTEUR = common.MODELE_PARSER = common.MODELE_ANALYSTE = modele
    if config.get("contexte"):
        common.NUM_CTX = int(config["contexte"])
    llm_client.PARAMETRES_REQUETE_OPENAI.clear()
    if fournisseur == "openai":
        llm_client.PARAMETRES_REQUETE_OPENAI.update(config.get("requete") or {})
    elif config.get("requete") or config.get("chargement"):
        print("[comparaison] 'requete' et 'chargement' ignorés pour Ollama")


def _config_affichee(load_config):
    """load_config sans le gabarit de prompt ni les réglages de décodage spéculatif (affichage console)."""
    return {k: v for k, v in (load_config or {}).items()
            if k not in CLES_CHARGEMENT_MASQUEES and not k.startswith(PREFIXES_CHARGEMENT_MASQUES)}
    
def preparer(config):
    """VRAM libérée (Ollama et LM Studio), puis modèle chargé dans LM Studio si besoin ; réponse du chargement."""
    dechargees = llm_client.ollama_decharger_tout() + llm_client.lmstudio_decharger_tout()
    if dechargees:
        print(f"[comparaison] déchargés : {', '.join(dechargees)}")
    if config["fournisseur"] != "openai":
        return None
    print(f"[comparaison] chargement de {config['modele']} dans LM Studio (contexte {config.get('contexte') or 'défaut'})…")
    reponse = llm_client.lmstudio_charger(config["modele"], config.get("contexte"), config.get("chargement"))
    print(f"[comparaison] chargé en {reponse.get('load_time_seconds')} s : "
          f"{_config_affichee(reponse.get('load_config'))}")
    return reponse


def lancer(plan, filtre):
    configurations = [c for c in plan["configurations"] if c.get("actif", True) and (not filtre or c["nom"] in filtre)]
    inconnus = set(filtre or []) - {c["nom"] for c in plan["configurations"]}
    if inconnus:
        raise SystemExit(f"Configuration(s) absente(s) du plan : {', '.join(sorted(inconnus))}")
    if not configurations:
        raise SystemExit("Aucune configuration active à lancer")
    reference = plan.get("reference")
    configurations.sort(key=lambda c: c["nom"] != reference)  # référence d'abord : sa passe sert aux Analystes
    jour, limite = plan["jour"], int(plan.get("limite") or 0)
    suivi = lire_suivi()
    source_reference = None
    print(f"Plan : {len(configurations)} configuration(s) | captures du {jour} | limite {limite or 'aucune'} | "
          f"référence {reference or '-'}")

    for config in configurations:
        libelle = llm_client.libelle(config["fournisseur"], config["modele"])
        print(f"\n=== {config['nom']} ({libelle}) ===")
        entree = {"date": f"{datetime.now():%Y-%m-%d %H:%M:%S}", "nom": config["nom"], "configuration": config,
                  "jour": jour, "limite": limite, "chargement": None, "passe_extracteur": None, "passe_analyste": None,
                  "source_analyste": None, "duree_s": None, "erreur": None}
        debut = time.perf_counter()
        interrompu = False
        try:
            appliquer(config)
            reponse = preparer(config)
            if reponse:
                entree["chargement"] = {k: reponse.get(k) for k in ("instance_id", "load_time_seconds", "load_config")}
            etapes = config.get("etapes") or list(ETAPES)
            if "extracteur" in etapes:
                avant = _passes(PREFIXE_EXTRACTEUR)
                banc_extracteur.banc_complet(jour, limite, False)
                entree["passe_extracteur"] = _nouvelle_passe(PREFIXE_EXTRACTEUR, avant)
                if config["nom"] == reference:
                    source_reference = entree["passe_extracteur"]
            if "analyste" in etapes:
                source = (source_reference or (reference and _derniere_passe_reference(suivi, reference, jour))
                          or entree["passe_extracteur"])
                if not source:
                    raise ValueError("aucun banc de l'Extracteur à analyser (référence ni passe de la configuration)")
                if source == entree["passe_extracteur"] and config["nom"] != reference:
                    print("[comparaison] pas de banc de référence pour ce jour : Analyste sur le banc de cette "
                          "configuration (comparaison de l'Analyste non équitable)")
                entree["source_analyste"] = source
                avant = _passes(PREFIXE_ANALYSTE)
                banc_analyste.main(["--source", source, "--fournisseur", config["fournisseur"],
                                    "--modele", config["modele"]])
                entree["passe_analyste"] = _nouvelle_passe(PREFIXE_ANALYSTE, avant)
        except KeyboardInterrupt:
            entree["erreur"] = "interrompu"
            interrompu = True
        except (Exception, SystemExit) as e:  # SystemExit : modèle absent, serveur injoignable (verifier_modeles)
            entree["erreur"] = f"{type(e).__name__} : {e}"
            print(f"[comparaison] {config['nom']} en erreur : {entree['erreur']}")
        entree["duree_s"] = round(time.perf_counter() - debut)
        suivi.append(entree)
        ecrire_suivi(suivi)
        if interrompu:
            print("\nInterruption : configurations déjà passées gardées dans le suivi.")
            break

    llm_client.lmstudio_decharger_tout()
    print(f"\nSuivi -> {FICHIER_SUIVI}")


# --- Rapport ---

def _mediane(valeurs):
    valeurs = [v for v in valeurs if isinstance(v, (int, float))]
    return round(statistics.median(valeurs), 1) if valeurs else None


def _maximum(valeurs):
    valeurs = [v for v in valeurs if isinstance(v, (int, float))]
    return max(valeurs) if valeurs else None


def _lire_passe(passe):
    dossier = common.DOSSIER_OUTPUT / (passe or "")
    if not passe or not dossier.is_dir():
        return []
    return [e for e in (common.lire_json(p) for p in sorted(dossier.glob("*.json"))) if e]


def mesures_extracteur(passe):
    resultats = [e["resultat"] for e in _lire_passe(passe) if e.get("resultat")]
    if not resultats:
        return {}
    modes = Counter(r.get("mode_ancres") or "aucun" for r in resultats)
    reference = [r for r in resultats if r.get("source_regles") in agents_extraction.SOURCES_REGLES_FIABLES]
    completes = sum(1 for r in reference if (r.get("ratio_llm_regles") or 0) >= SEUIL_COMPLETE)
    stats_ext = [r.get("stats_extracteur") or {} for r in resultats]
    stats_parser = [r.get("stats_parser") or {} for r in resultats]
    toutes = stats_ext + stats_parser
    return {
        "ext_n": len(resultats),
        "ext_erreurs": sum(1 for r in resultats if r.get("erreurs")),
        "ext_json_invalides": sum(1 for r in resultats for e in r.get("erreurs") or [] if "non JSON" in e),
        "ancres_exactes": modes["exacte"], "ancres_normalisees": modes["normalisee"],
        "ancres_prefixe": modes["prefixe"], "ancres_absentes": modes["debut_absent"] + modes["fin_absente"],
        "sans_ancres": modes["sans_ancres"], "completude": f"{completes}/{len(reference)}",
        "expirees": sum(1 for r in resultats if r.get("offre_expiree")),
        "ext_a_verifier": sum(1 for r in resultats if r.get("a_verifier")),
        "duree_extracteur_med_s": _mediane(s.get("duree_s") for s in stats_ext),
        "duree_parser_med_s": _mediane(s.get("duree_s") for s in stats_parser),
        "tokens_extracteur_max": _maximum(s.get("tokens_entree") for s in stats_ext),
        "contextes_satures": sum(1 for s in toutes if s.get("contexte_sature")),
        "reponses_coupees": sum(1 for s in toutes if s.get("fin") == "length"),
    }


def mesures_analyste(passe, avis):
    entrees = [e for e in _lire_passe(passe) if e.get("analyste")]
    if not entrees:
        return {}
    analyses = [((e.get("meta") or {}).get("id_unique"), e["analyste"]) for e in entrees]
    contenus = [a.get("analysis") or {} for _, a in analyses]
    recos = Counter(c.get("recommendation") for c in contenus if c.get("recommendation"))
    scores = [c.get("match_score") for c in contenus if isinstance(c.get("match_score"), int)]
    ecarts, accords = [], []
    for ident, a in analyses:
        contenu = a.get("analysis") or {}
        avis_offre = avis.get(ident) or {}
        mien = avis_offre.get("corrige") or avis_offre.get("aveugle")
        if not mien or not isinstance(contenu.get("match_score"), int) or not isinstance(mien.get("score"), int):
            continue
        ecarts.append(contenu["match_score"] - mien["score"])
        accords.append(contenu.get("recommendation") == mien.get("recommandation"))
    return {
        "an_n": len(analyses), "an_ok": sum(1 for _, a in analyses if a.get("statut") == "ok"),
        "an_erreurs": sum(1 for _, a in analyses if a.get("statut") == "erreur"),
        "forte": recos["forte"], "moyenne": recos["moyenne"], "faible": recos["faible"],
        "score_med": _mediane(scores), "score_min": min(scores) if scores else None,
        "score_max": max(scores) if scores else None,
        "duree_analyste_med_s": _mediane((a.get("stats") or {}).get("duree_s") for _, a in analyses),
        "tokens_analyste_max": _maximum((a.get("stats") or {}).get("tokens_entree") for _, a in analyses),
        "avis_n": len(ecarts),
        "ecart_abs_moyen": round(statistics.mean(abs(e) for e in ecarts), 1) if ecarts else None,
        "biais_moyen": round(statistics.mean(ecarts), 1) if ecarts else None,
        "accord_reco": f"{sum(accords)}/{len(accords)}" if accords else None,
    }


def _entrees_rapport(suivi, toutes):
    if toutes:
        return suivi
    dernieres = {}
    for entree in suivi:  # dernière passe réussie par configuration ; sinon la dernière tentée
        garde = dernieres.get(entree["nom"])
        if garde is None or not entree.get("erreur") or garde.get("erreur"):
            dernieres[entree["nom"]] = entree
    return list(dernieres.values())


def _ligne(entree, avis):
    config = entree.get("configuration") or {}
    ligne = {
        "nom": entree["nom"], "date": entree.get("date"),
        "modele": llm_client.libelle(config.get("fournisseur"), config.get("modele")),
        "contexte": config.get("contexte"), "chargement": json.dumps(config.get("chargement") or {}, ensure_ascii=False),
        "requete": json.dumps(config.get("requete") or {}, ensure_ascii=False), "notes": config.get("notes") or "",
        "duree_chargement_s": (entree.get("chargement") or {}).get("load_time_seconds"),
        "erreur": entree.get("erreur") or "", "passe_extracteur": entree.get("passe_extracteur") or "",
        "passe_analyste": entree.get("passe_analyste") or "", "source_analyste": entree.get("source_analyste") or "",
    }
    ligne.update(mesures_extracteur(entree.get("passe_extracteur")))
    ligne.update(mesures_analyste(entree.get("passe_analyste"), avis))
    return ligne


def _resume(ligne):
    """Valeurs du tableau console et Markdown."""
    def v(cle):
        valeur = ligne.get(cle)
        return "-" if valeur is None or valeur == "" else str(valeur)
    composees = {
        "ancres": f"{v('ancres_exactes')}/{v('ancres_normalisees')}/{v('ancres_absentes')}",
        "durees_ext": f"{v('duree_extracteur_med_s')}+{v('duree_parser_med_s')} s",
        "recos": f"{v('forte')}/{v('moyenne')}/{v('faible')}",
    }
    return [composees.get(cle) or v(cle) for _, cle in COLONNES_RESUME]


def rapport(toutes):
    suivi = lire_suivi()
    if not suivi:
        raise SystemExit(f"Suivi vide : {FICHIER_SUIVI} (lancer d'abord --lancer)")
    avis = etat_offres.lire_avis()
    lignes = [_ligne(e, avis) for e in _entrees_rapport(suivi, toutes)]

    titres = [t for t, _ in COLONNES_RESUME]
    valeurs = [_resume(l) for l in lignes]
    largeurs = [max(len(t), *(len(r[i]) for r in valeurs)) for i, t in enumerate(titres)]
    print("  ".join(t.ljust(w) for t, w in zip(titres, largeurs)))
    for r in valeurs:
        print("  ".join(c.ljust(w) for c, w in zip(r, largeurs)))
    for l in lignes:
        if l["erreur"]:
            print(f"[erreur] {l['nom']} ({l['date']}) : {l['erreur'][:160]}")
    print("\nAncres : exactes / normalisées / absentes ; f/m/f : forte / moyenne / faible ; biais : Analyste moins "
          "mon avis (positif : l'Analyste note plus haut)")

    DOSSIER_COMPARAISON.mkdir(parents=True, exist_ok=True)
    horodatage = f"{datetime.now():%Y-%m-%d_%H-%M}"
    fichier_csv = DOSSIER_COMPARAISON / f"rapport_{horodatage}.csv"
    with open(fichier_csv, "w", newline="", encoding="utf-8-sig") as f:
        ecrivain = csv.DictWriter(f, fieldnames=COLONNES_RAPPORT, delimiter=";", extrasaction="ignore")
        ecrivain.writeheader()
        ecrivain.writerows(lignes)
    fichier_md = DOSSIER_COMPARAISON / f"rapport_{horodatage}.md"
    md = [f"# Comparaison des modèles ({horodatage})", "", "| " + " | ".join(titres) + " |",
          "|" + "|".join("---" for _ in titres) + "|"]
    md += ["| " + " | ".join(r) + " |" for r in valeurs]
    md += ["", "Ancres : exactes / normalisées / absentes ; f/m/f : forte / moyenne / faible ; biais : Analyste "
           "moins mon avis (positif : l'Analyste note plus haut).", ""]
    md += [f"- **{l['nom']}** : {l['modele']}, contexte {l['contexte']}, chargement {l['chargement']}, requête "
           f"{l['requete']} ; {l['notes']}" for l in lignes]
    fichier_md.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"-> {fichier_csv}\n-> {fichier_md}")


def main():
    parser = argparse.ArgumentParser()
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--lancer", action="store_true", help="lancer les configurations actives du plan")
    action.add_argument("--rapport", action="store_true", help="tableau comparatif du suivi")
    parser.add_argument("--configs", help="noms de configurations séparés par des virgules (avec --lancer)")
    parser.add_argument("--toutes", action="store_true", help="toutes les passes du suivi (avec --rapport)")
    parser.add_argument("--plan", help=f"fichier du plan (défaut : {FICHIER_PLAN})")
    args = parser.parse_args()
    if args.lancer:
        plan = charger_plan(common.RACINE / args.plan if args.plan else FICHIER_PLAN)
        filtre = {n.strip() for n in args.configs.split(",") if n.strip()} if args.configs else None
        lancer(plan, filtre)
        print()
        rapport(False)
    else:
        rapport(args.toutes)


if __name__ == "__main__":
    main()
