"""
K1 — Annotation assistée par un LLM local (LM Studio, API compatible OpenAI) : annotateur indépendant du
système évalué (GLiNER + règles), croisé avec les règles par mots-clés, désaccords revus à la main.

Étapes (relançables ; les réponses du LLM sont mises en cache, seules les manquantes sont demandées) :
  cles        statut / code de chaque clé XFUND (lots de TAILLE_LOT clés, avec exemples de valeurs)
              -> data/annotation_aide/cles_llm.jsonl
  ecriture    manuscrit / imprime / mixte de chaque formulaire du split de contrôle (image)
              -> data/annotation_aide/ecriture_llm.jsonl
  fusion      règle vs LLM -> pipeline/annotations/cles_xfund_v1.csv et ecriture_formulaires_v1.csv
              accord règle / LLM = accepté (propose_par « accord ») ; règle vide + LLM confiance haute = « llm » ;
              sinon statut vide et propose_par « a_revoir » (détail : data/annotation_aide/cles_revue.csv).
              Les lignes « revu » (tranchées à la main) ne sont jamais modifiées.
  echantillon tirage (graine fixe) de clés acceptées à contrôler -> data/annotation_aide/echantillon_controle.csv
  tout        les quatre dans l'ordre

Prérequis : LM Studio, onglet Model Server : serveur démarré + « Serve on Local Network », modèle chargé.
Usage (depuis realisations\\kyc-pseudonymisation) :
  docker compose -f pipeline\\docker-compose.yml run --rm pipeline python scripts/annoter_llm.py --etape cles
  (autre port : -e LMSTUDIO_URL=http://host.docker.internal:XXXX/v1 après « run »)
"""
import argparse
import base64
import io
import json
import os
import random
import re
import sys
import time
import urllib.request
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from aide_annotation_xfund import COLS_CLES, COLS_FORMULAIRES, proposer, valeurs  # noqa: E402

from pipeline.collectors import xfund  # noqa: E402
from pipeline.config import (AIDE_DIR, CLES_CSV, ECRITURE_FORMULAIRES_CSV, ECRITURES,  # noqa: E402
                             REVUE_CLES_CSV, SEED, TAXONOMIE_FICHIER, XFUND_SPLIT_CONTROLE)
from pipeline.transformation.taxonomie import charger_taxonomie, normaliser_cle  # noqa: E402
from pipeline.transformation.xfund import ecrire_csv, lire_csv  # noqa: E402

# ===================== Paramètres =====================
LLM_URL = os.environ.get("LMSTUDIO_URL", "http://host.docker.internal:1234/v1")
LLM_MODELE = os.environ.get("LMSTUDIO_MODELE", "google/gemma-4-26b-a4b-qat")
LLM_TEMPERATURE = 0
LLM_MAX_TOKENS = 16000           # marge pour le raisonnement (« Think ») des modèles qui en produisent
LLM_TIMEOUT_S = 900
SUIVI_INTERVALLE_S = 1.0         # rafraîchissement du compteur en direct
AFFICHER_DECISIONS = True        # détail des décisions du LLM après chaque lot
LLM_ESSAIS = 2
TAILLE_LOT = 20
NB_EXEMPLES_VALEURS = 2
LONGUEUR_MAX_EXEMPLE = 60
IMAGE_COTE_MAX = 1600            # px, image envoyée au LLM (étape ecriture)
CONFIANCE_ACCEPTEE = "haute"     # règle vide : réponse LLM acceptée seulement à ce niveau
ECHANTILLON_N = 30
CACHE_CLES = AIDE_DIR / "cles_llm.jsonl"
CACHE_ECRITURE = AIDE_DIR / "ecriture_llm.jsonl"
REVUE_CLES = AIDE_DIR / "cles_revue.csv"
REVUE_ECRITURE = AIDE_DIR / "ecriture_revue.csv"
ECHANTILLON_CSV = AIDE_DIR / "echantillon_controle.csv"
# ======================================================

CONSIGNES_CLES = """Tu annotes les intitulés (clés) de formulaires administratifs français remplis, pour évaluer un outil
de pseudonymisation de dossiers KYC. Pour chaque clé, décide ce que devient la VALEUR saisie en face.

Statuts :
- sensible : la valeur est une donnée personnelle d'une personne physique couverte par un des codes ci-dessous
  (personne concernée, conjoint, parent, représentant : toute personne physique).
- non_sensible : la valeur n'identifie personne (date de signature ou d'arrivée, montant, intitulé de formation,
  nom ou adresse d'une organisation, d'un établissement, d'une entreprise, réponse oui / non...).
- neutre : donnée personnelle ou quasi-identifiant HORS des codes (nationalité, sexe, civilité, profession, fonction,
  situation familiale, signature, pays, n° étudiant, n° de dossier ou d'allocataire, autre identifiant).

Codes (seulement si sensible) :
{codes}

Règles : une date qui n'est pas une date de naissance n'est pas sensible ; « nom, prénom » -> NOM ;
une adresse complète (rue, code postal, ville) -> ADRESSE ; ville ou commune de résidence -> VILLE ;
téléphone fixe, portable ou fax d'une personne -> TELEPHONE. Les exemples de valeurs aident à trancher.
Confiance : haute (évident), moyenne (probable), basse (ambigu sans voir le formulaire).

Réponds UNIQUEMENT par un tableau JSON, un objet par clé, dans l'ordre :
[{{"i": 0, "statut": "sensible", "code": "NOM", "confiance": "haute"}}, ...]   (code vide "" si non sensible ou neutre)"""

CONSIGNES_ECRITURE = """Voici un formulaire administratif scanné. Les valeurs saisies dans les champs sont-elles écrites
à la main ou imprimées / tapées à la machine ? Ne juge que les valeurs saisies, pas les intitulés pré-imprimés.
- manuscrit : toutes (ou presque toutes) les valeurs sont écrites à la main
- imprime : toutes (ou presque toutes) les valeurs sont tapées
- mixte : une part notable de chaque
Réponds UNIQUEMENT par un objet JSON : {"ecriture": "manuscrit|imprime|mixte", "confiance": "haute|moyenne|basse"}"""


# ---------- LLM ----------
def appeler_llm(contenu, max_tokens=LLM_MAX_TOKENS, libelle=""):
    """Appel en streaming : compteur en direct (morceaux de raisonnement / de réponse, durée)."""
    corps = {"model": LLM_MODELE, "temperature": LLM_TEMPERATURE, "max_tokens": max_tokens, "stream": True,
             "messages": [{"role": "user", "content": contenu}]}
    requete = urllib.request.Request(f"{LLM_URL}/chat/completions", data=json.dumps(corps).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
    texte, raisonnement, fin, debut, dernier = [], [], None, time.time(), 0.0
    with urllib.request.urlopen(requete, timeout=LLM_TIMEOUT_S) as r:
        for ligne in r:
            ligne = ligne.decode("utf-8").strip()
            if not ligne.startswith("data:"):
                continue
            donnees = ligne[5:].strip()
            if donnees == "[DONE]":
                break
            choix = json.loads(donnees).get("choices", [{}])[0]
            delta = choix.get("delta", {})
            if delta.get("content"):
                texte.append(delta["content"])
            if delta.get("reasoning_content") or delta.get("reasoning"):
                raisonnement.append(delta.get("reasoning_content") or delta.get("reasoning"))
            fin = choix.get("finish_reason") or fin
            if time.time() - dernier > SUIVI_INTERVALLE_S:
                dernier = time.time()
                print(f"\r  {libelle} {dernier - debut:5.0f} s | raisonnement {len(raisonnement):5d} | "
                      f"réponse {len(texte):5d} morceaux", end="", flush=True)
    print(f"\r  {libelle} {time.time() - debut:5.0f} s | raisonnement {len(raisonnement):5d} | "
          f"réponse {len(texte):5d} morceaux | fin : {fin}", flush=True)
    texte, raisonnement = "".join(texte), "".join(raisonnement)
    if not texte.strip():
        if raisonnement.strip():
            return raisonnement  # le JSON peut se trouver en fin de raisonnement
        raise ValueError(f"réponse vide (finish_reason={fin}, raisonnement {len(raisonnement)} caractères)")
    return texte


def extraire_json(texte, ouvrant):
    fermant = "]" if ouvrant == "[" else "}"
    texte = re.sub(r"<think>.*?</think>", "", texte, flags=re.S)
    debut, fin = texte.find(ouvrant), texte.rfind(fermant)
    if debut < 0 or fin < debut:
        raise ValueError(f"pas de JSON dans la réponse : {texte[:200]!r}")
    return json.loads(texte[debut:fin + 1])


def lire_cache(chemin, cle):
    if not chemin.exists():
        return {}
    return {d[cle]: d for d in map(json.loads, chemin.read_text(encoding="utf-8").splitlines()) if d}


def ajouter_cache(chemin, lignes):
    chemin.parent.mkdir(parents=True, exist_ok=True)
    with chemin.open("a", encoding="utf-8") as f:
        for l in lignes:
            f.write(json.dumps(l, ensure_ascii=False) + "\n")


def verifier_serveur():
    try:
        with urllib.request.urlopen(f"{LLM_URL}/models", timeout=10) as r:
            ids = [m["id"] for m in json.loads(r.read()).get("data", [])]
    except Exception as e:
        raise SystemExit(f"LM Studio injoignable sur {LLM_URL} ({e}) : serveur démarré ? « Serve on Local Network » ?")
    if LLM_MODELE not in ids:
        raise SystemExit(f"Modèle {LLM_MODELE} absent de LM Studio ; disponibles : {ids}")


# ---------- Étape cles ----------
def exemples_par_cle():
    exemples = {}
    for liste in xfund.documents().values():
        for d in liste:
            entites = {e["id"]: e for e in d.get("document", [])}
            for e, id_cle, _ in valeurs(d):
                if id_cle is None:
                    continue
                cle = normaliser_cle(entites[id_cle].get("text", ""))
                ex = exemples.setdefault(cle, [])
                v = e.get("text", "").strip()[:LONGUEUR_MAX_EXEMPLE]
                if v and v not in ex and len(ex) < NB_EXEMPLES_VALEURS:
                    ex.append(v)
    return exemples


def etape_cles(tax):
    verifier_serveur()
    lignes = lire_csv(CLES_CSV)
    if not lignes:
        raise SystemExit("cles_xfund_v1.csv absent : lancer d'abord scripts/aide_annotation_xfund.py")
    cache = lire_cache(CACHE_CLES, "cle")
    a_faire = [l for l in lignes if l["cle_normalisee"] not in cache]
    print(f"Clés : {len(lignes)}, déjà annotées par le LLM : {len(cache)}, à faire : {len(a_faire)}")
    exemples = exemples_par_cle()
    codes = "\n".join(f"- {c} : {d['libelle']}" for c, d in tax["codes"].items())
    consignes = CONSIGNES_CLES.format(codes=codes)
    debut_total = time.time()
    nb_lots = -(-len(a_faire) // TAILLE_LOT)

    for n in range(0, len(a_faire), TAILLE_LOT):
        lot = a_faire[n:n + TAILLE_LOT]
        liste = "\n".join(f"{i}. clé : « {l['exemple']} » ; exemples de valeurs : {exemples.get(l['cle_normalisee'], [])}"
                          for i, l in enumerate(lot))
        for essai in range(1, LLM_ESSAIS + 1):
            try:
                libelle = f"lot {n // TAILLE_LOT + 1}/{nb_lots}" + (f" (essai {essai})" if essai > 1 else "")
                reponses = extraire_json(appeler_llm(f"{consignes}\n\nClés :\n{liste}", libelle=libelle), "[")
                break
            except Exception as e:
                print(f"  lot {n // TAILLE_LOT + 1} essai {essai} en échec : {e}")
                reponses = None
        if reponses is None:
            continue
        par_i = {r.get("i"): r for r in reponses if isinstance(r, dict)}
        sorties = []
        for i, l in enumerate(lot):
            r = par_i.get(i, {})
            sorties.append({"cle": l["cle_normalisee"], "statut": r.get("statut", ""), "code": r.get("code", "") or "",
                            "confiance": r.get("confiance", ""), "modele": LLM_MODELE})
        ajouter_cache(CACHE_CLES, sorties)
        if AFFICHER_DECISIONS:
            for l, s in zip(lot, sorties):
                decision = f"{s['statut']}/{s['code']}" if s["code"] else s["statut"] or "SANS RÉPONSE"
                print(f"      « {l['exemple'][:50]} » -> {decision} ({s['confiance']})")
        fait = n + len(lot)
        ecoule = time.time() - debut_total
        restant = (len(a_faire) - fait) * ecoule / fait
        print(f"  {fait}/{len(a_faire)} clés ({ecoule / fait:.1f} s/clé, reste ≈ {restant / 60:.0f} min)")


# ---------- Étape ecriture ----------
def image_base64(chemin):
    from PIL import Image
    img = Image.open(chemin).convert("RGB")
    img.thumbnail((IMAGE_COTE_MAX, IMAGE_COTE_MAX))
    tampon = io.BytesIO()
    img.save(tampon, format="JPEG", quality=85)
    return base64.b64encode(tampon.getvalue()).decode("ascii")


def etape_ecriture(tax):
    verifier_serveur()
    images = xfund.index_images()
    cache = lire_cache(CACHE_ECRITURE, "image")
    controle = [xfund.fname(d) for d in xfund.documents().get(XFUND_SPLIT_CONTROLE, [])]
    a_faire = [nom for nom in controle if nom not in cache and nom in images]
    print(f"Formulaires : {len(controle)}, déjà tagués par le LLM : {len(cache)}, à faire : {len(a_faire)}")
    for k, nom in enumerate(a_faire, 1):
        contenu = [{"type": "text", "text": CONSIGNES_ECRITURE},
                   {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image_base64(images[nom])}"}}]
        try:
            r = extraire_json(appeler_llm(contenu, libelle=f"{k}/{len(a_faire)} {nom}"), "{")
        except Exception as e:
            print(f"  {nom} en échec : {e}")
            continue
        ajouter_cache(CACHE_ECRITURE, [{"image": nom, "ecriture": r.get("ecriture", ""),
                                        "confiance": r.get("confiance", ""), "modele": LLM_MODELE}])
        print(f"  {k}/{len(a_faire)} {nom} : {r.get('ecriture')} ({r.get('confiance')})")


# ---------- Étape fusion ----------
def etape_fusion(tax):
    cache = lire_cache(CACHE_CLES, "cle")
    decisions = {d["cle_normalisee"]: d for d in lire_csv(REVUE_CLES_CSV)}
    invalides = [k for k, d in decisions.items() if d["statut"] not in tax["statuts_annotation"]
                 or (d["statut"] == "sensible") != (d["code"] in tax["codes"])]
    if invalides:
        raise SystemExit(f"{REVUE_CLES_CSV.name} : décisions invalides (statut / code) : {invalides}")
    lignes, revue, bilan = lire_csv(CLES_CSV), [], Counter()
    connues = {l["cle_normalisee"] for l in lignes}
    orphelines = sorted(set(decisions) - connues)
    if orphelines:
        print(f"Attention : {len(orphelines)} décision(s) sans clé correspondante : {orphelines}")
    for l in lignes:
        d = decisions.get(l["cle_normalisee"])
        if d:
            l.update(statut=d["statut"], code=d["code"], propose_par="revu")
            bilan["revu"] += 1
            continue
        if l["propose_par"] == "revu":
            bilan["revu (inchangé)"] += 1
            continue
        regle_statut, regle_code = proposer(l["cle_normalisee"])
        llm = cache.get(l["cle_normalisee"])
        llm_statut = (llm or {}).get("statut", "")
        llm_code = (llm or {}).get("code", "") if llm_statut == "sensible" else ""
        llm_valide = llm_statut in tax["statuts_annotation"] and (llm_statut != "sensible" or llm_code in tax["codes"])

        if llm is None:
            decision = "regle" if regle_statut else ""
            statut, code = regle_statut, regle_code
        elif regle_statut and llm_valide and (regle_statut, regle_code) == (llm_statut, llm_code):
            decision, statut, code = "accord", llm_statut, llm_code
        elif not regle_statut and llm_valide and llm.get("confiance") == CONFIANCE_ACCEPTEE:
            decision, statut, code = "llm", llm_statut, llm_code
        else:
            decision, statut, code = "a_revoir", "", ""
        l.update(statut=statut, code=code, propose_par=decision)
        bilan[decision or "vide"] += 1
        if decision == "a_revoir":
            revue.append({"cle_normalisee": l["cle_normalisee"], "exemple": l["exemple"],
                          "occurrences_train": l["occurrences_train"], "occurrences_val": l["occurrences_val"],
                          "regle_statut": regle_statut, "regle_code": regle_code, "llm_statut": llm_statut,
                          "llm_code": llm_code, "llm_confiance": (llm or {}).get("confiance", "")})
    ecrire_csv(CLES_CSV, COLS_CLES, lignes)
    revue.sort(key=lambda r: -(int(r["occurrences_val"] or 0) + int(r["occurrences_train"] or 0)))
    ecrire_csv(REVUE_CLES, list(revue[0]) if revue else ["cle_normalisee"], revue)
    print(f"Clés : {dict(bilan)} ; à revoir : {REVUE_CLES}")

    cache_e = lire_cache(CACHE_ECRITURE, "image")
    formulaires, revue_e, bilan_e = lire_csv(ECRITURE_FORMULAIRES_CSV), [], Counter()
    for f in formulaires:
        r = cache_e.get(f["image"])
        if f["ecriture"] or r is None:
            bilan_e["inchangé"] += 1
            continue
        if r["ecriture"] in ECRITURES and r["confiance"] == CONFIANCE_ACCEPTEE and r["ecriture"] != "mixte":
            f["ecriture"] = r["ecriture"]
            bilan_e[f"llm {r['ecriture']}"] += 1
        else:
            revue_e.append({"image": f["image"], "llm_ecriture": r["ecriture"], "llm_confiance": r["confiance"]})
            bilan_e["a_revoir"] += 1
    ecrire_csv(ECRITURE_FORMULAIRES_CSV, COLS_FORMULAIRES, formulaires)
    ecrire_csv(REVUE_ECRITURE, ["image", "llm_ecriture", "llm_confiance"], revue_e)
    print(f"Formulaires : {dict(bilan_e)} ; à revoir : {REVUE_ECRITURE}")


# ---------- Étape echantillon ----------
def etape_echantillon(tax):
    acceptees = [l for l in lire_csv(CLES_CSV) if l["propose_par"] in ("accord", "llm")]
    random.Random(SEED).shuffle(acceptees)
    tirage = acceptees[:ECHANTILLON_N]
    ecrire_csv(ECHANTILLON_CSV, ["cle_normalisee", "exemple", "statut", "code", "propose_par", "correct"], tirage)
    print(f"Échantillon de contrôle : {len(tirage)} clés sur {len(acceptees)} acceptées -> {ECHANTILLON_CSV}")


ETAPES = {"cles": etape_cles, "ecriture": etape_ecriture, "fusion": etape_fusion, "echantillon": etape_echantillon}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--etape", required=True, help="cles, ecriture, fusion, echantillon, tout (ou liste séparée par des virgules)")
    args = parser.parse_args()
    noms = list(ETAPES) if args.etape == "tout" else [e.strip() for e in args.etape.split(",")]
    inconnues = [n for n in noms if n not in ETAPES]
    if inconnues:
        parser.error(f"étape(s) inconnue(s) : {inconnues}")
    tax = charger_taxonomie(TAXONOMIE_FICHIER)
    print(f"LLM : {LLM_MODELE} @ {LLM_URL}")
    for nom in noms:
        print(f"=== [{nom}] ===")
        ETAPES[nom](tax)


if __name__ == "__main__":
    main()
