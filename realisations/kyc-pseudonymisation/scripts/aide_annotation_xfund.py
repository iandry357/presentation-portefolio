"""
K1 — Aide à l'annotation des clés XFUND-fr.

Pré-remplit (sans jamais écraser une ligne existante, seules les nouvelles lignes sont ajoutées) :
  pipeline/annotations/cles_xfund_v1.csv           clé normalisée -> statut, code (proposition par mots-clés, à corriger)
  pipeline/annotations/ecriture_formulaires_v1.csv formulaire du split de contrôle -> manuscrit / imprime / mixte
  pipeline/annotations/ecriture_champs_v1.csv      champs sensibles des formulaires « mixte » -> manuscrit / imprime
  pipeline/annotations/valeurs_isolees_v1.csv      valeurs sans clé du split de contrôle -> statut, code
Produit les aides visuelles dans data/annotation_aide/ :
  planches/<image>     formulaires de contrôle, valeurs colorées par statut hérité (vert sensible + code,
                       bleu non sensible, gris neutre, rouge non annoté, violet valeur isolée)
  isolees/<image>_<id>.png  découpe de chaque valeur isolée avec son contexte

Déroulé : passe 1 -> corriger cles + ecriture_formulaires -> passe 2 (lignes des champs mixtes, planches à jour)
          -> corriger ecriture_champs + valeurs_isolees -> orchestrator --etape conversion,controle

Usage (depuis realisations\\kyc-pseudonymisation) :
  docker compose -f pipeline\\docker-compose.yml run --rm pipeline python scripts/aide_annotation_xfund.py
  options : --sans-images
"""
import argparse
import re
from collections import Counter

from pipeline.collectors import xfund
from pipeline.config import (AIDE_DIR, AIDE_LARGEUR_PLANCHE, AIDE_MARGE_DECOUPE, CLES_CSV,
                             ECRITURE_CHAMPS_CSV, ECRITURE_FORMULAIRES_CSV, TAXONOMIE_FICHIER,
                             VALEURS_ISOLEES_CSV, XFUND_SPLIT_CONTROLE)
from pipeline.transformation.taxonomie import charger_taxonomie, normaliser_cle
from pipeline.transformation.xfund import (charger_annotations, ecrire_csv, est_non_texte, lire_csv,
                                           texte_et_mots)

# ===================== Paramètres =====================
# Propositions par mots-clés, dans l'ordre (la première règle qui s'applique gagne) ; à relire dans le CSV.
#   (type, motif, statut, code) ; type « egal » = clé exacte, « contient » = mot ou expression présente
REGLES = [
    ("contient", "date de naissance", "sensible", "DATE_NAISSANCE"),
    ("contient", "date naissance", "sensible", "DATE_NAISSANCE"),
    ("contient", "ne(e) le", "sensible", "DATE_NAISSANCE"),
    ("contient", "nee le", "sensible", "DATE_NAISSANCE"),
    ("contient", "ne le", "sensible", "DATE_NAISSANCE"),
    ("contient", "lieu de naissance", "sensible", "LIEU_NAISSANCE"),
    ("contient", "ville de naissance", "sensible", "LIEU_NAISSANCE"),
    ("contient", "commune de naissance", "sensible", "LIEU_NAISSANCE"),
    ("contient", "ne(e) a", "sensible", "LIEU_NAISSANCE"),
    ("contient", "iban", "sensible", "IBAN"),
    ("contient", "securite sociale", "sensible", "NIR"),
    ("egal", "nir", "sensible", "NIR"),
    ("contient", "passeport", "sensible", "NUM_PIECE_ID"),
    ("contient", "carte d'identite", "sensible", "NUM_PIECE_ID"),
    ("contient", "piece d'identite", "sensible", "NUM_PIECE_ID"),
    ("contient", "fiscal", "sensible", "NUM_FISCAL"),
    ("egal", "nif", "sensible", "NUM_FISCAL"),
    ("contient", "courriel", "sensible", "EMAIL"),
    ("contient", "e-mail", "sensible", "EMAIL"),
    ("contient", "email", "sensible", "EMAIL"),
    ("contient", "mail", "sensible", "EMAIL"),
    ("contient", "adresse electronique", "sensible", "EMAIL"),
    ("contient", "telephone", "sensible", "TELEPHONE"),
    ("contient", "portable", "sensible", "TELEPHONE"),
    ("contient", "mobile", "sensible", "TELEPHONE"),
    ("contient", "fax", "sensible", "TELEPHONE"),
    ("contient", "tel", "sensible", "TELEPHONE"),
    ("contient", "code postal", "sensible", "CODE_POSTAL"),
    ("egal", "cp", "sensible", "CODE_POSTAL"),
    ("contient", "ville", "sensible", "VILLE"),
    ("contient", "commune", "sensible", "VILLE"),
    ("contient", "localite", "sensible", "VILLE"),
    ("contient", "adresse", "sensible", "ADRESSE"),
    ("contient", "rue", "sensible", "ADRESSE"),
    ("contient", "domicile", "sensible", "ADRESSE"),
    ("contient", "nom de naissance", "sensible", "NOM"),
    ("contient", "nom d'usage", "sensible", "NOM"),
    ("contient", "nom de famille", "sensible", "NOM"),
    ("contient", "nom marital", "sensible", "NOM"),
    ("contient", "nom, prenom", "sensible", "NOM"),
    ("contient", "nom et prenom", "sensible", "NOM"),
    ("egal", "nom prenom", "sensible", "NOM"),
    ("egal", "nom", "sensible", "NOM"),
    ("egal", "noms", "sensible", "NOM"),
    ("contient", "prenom", "sensible", "PRENOM"),
    ("contient", "nationalite", "neutre", ""),
    ("contient", "sexe", "neutre", ""),
    ("contient", "civilite", "neutre", ""),
    ("contient", "profession", "neutre", ""),
    ("contient", "fonction", "neutre", ""),
    ("contient", "signature", "neutre", ""),
    ("contient", "situation familiale", "neutre", ""),
    ("egal", "pays", "neutre", ""),
]
COULEURS = {"sensible": (0, 160, 0), "non_sensible": (0, 90, 220), "neutre": (140, 140, 140),
            None: (220, 0, 0), "isolee": (150, 0, 180)}
# ======================================================

COLS_CLES = ["cle_normalisee", "statut", "code", "occurrences_train", "occurrences_val", "exemple", "propose_par"]
COLS_FORMULAIRES = ["image", "split", "ecriture"]
COLS_CHAMPS = ["image", "id_champ", "cle_normalisee", "code", "ecriture"]
COLS_ISOLEES = ["image", "id_champ", "statut", "code"]


def proposer(cle):
    for type_regle, motif, statut, code in REGLES:
        if type_regle == "egal" and cle == motif:
            return statut, code
        if type_regle == "contient" and re.search(rf"(^|[\s,/(]){re.escape(motif)}($|[\s,/).])", cle):
            return statut, code
    return "", ""


def fusionner(chemin, colonnes, cle_ligne, nouvelles):
    """Ajoute au CSV les lignes absentes (clé = cle_ligne(ligne)) ; ne modifie jamais les lignes existantes."""
    existantes = lire_csv(chemin)
    deja = {cle_ligne(l) for l in existantes}
    ajout = [l for l in nouvelles if cle_ligne(l) not in deja]
    ecrire_csv(chemin, colonnes, existantes + ajout)
    return len(existantes), len(ajout)


def valeurs(doc):
    """[(entité answer, id de sa clé ou None, span)] hors cases à cocher et ponctuation."""
    texte, _, spans = texte_et_mots(doc)
    liens = xfund.cle_par_valeur(doc)
    return [(e, liens.get(e["id"]), spans[e["id"]]) for e in doc.get("document", [])
            if e.get("label") == "answer" and e["id"] in spans and not est_non_texte(texte[slice(*spans[e["id"]])])]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sans-images", action="store_true")
    args = parser.parse_args()

    tax = charger_taxonomie(TAXONOMIE_FICHIER)
    docs = xfund.documents()
    if not docs:
        raise SystemExit("XFUND absent : lancer d'abord orchestrator --etape collecte")
    controle = docs.get(XFUND_SPLIT_CONTROLE, [])

    # 1. Clés
    occ, exemples = {}, {}
    for split, liste in docs.items():
        for d in liste:
            entites = {e["id"]: e for e in d.get("document", [])}
            for _, id_cle, _ in valeurs(d):
                if id_cle is None:
                    continue
                brut = entites[id_cle].get("text", "").strip()
                cle = normaliser_cle(brut)
                occ.setdefault(cle, Counter())[split] += 1
                exemples.setdefault(cle, brut)
    nouvelles = []
    for cle, c in sorted(occ.items(), key=lambda kv: -sum(kv[1].values())):
        statut, code = proposer(cle)
        nouvelles.append({"cle_normalisee": cle, "statut": statut, "code": code,
                          "occurrences_train": c["train"], "occurrences_val": c["val"],
                          "exemple": exemples[cle], "propose_par": "regle" if statut else ""})
    n_exist, n_ajout = fusionner(CLES_CSV, COLS_CLES, lambda l: l["cle_normalisee"], nouvelles)
    print(f"{CLES_CSV.name} : {n_exist} lignes existantes, {n_ajout} ajoutées")

    # 2. Écriture par formulaire
    lignes = [{"image": xfund.fname(d), "split": XFUND_SPLIT_CONTROLE, "ecriture": ""} for d in controle]
    n_exist, n_ajout = fusionner(ECRITURE_FORMULAIRES_CSV, COLS_FORMULAIRES, lambda l: l["image"], lignes)
    print(f"{ECRITURE_FORMULAIRES_CSV.name} : {n_exist} lignes existantes, {n_ajout} ajoutées")

    # 3. Champs sensibles des formulaires mixtes, 4. valeurs isolées
    annotations = charger_annotations()
    champs, isolees = [], []
    for d in controle:
        image = xfund.fname(d)
        entites = {e["id"]: e for e in d.get("document", [])}
        mixte = annotations["ecriture_formulaires"].get(image) == "mixte"
        for e, id_cle, _ in valeurs(d):
            if id_cle is None:
                isolees.append({"image": image, "id_champ": str(e["id"]), "statut": "", "code": ""})
            elif mixte:
                cle = normaliser_cle(entites[id_cle].get("text", ""))
                statut, code = annotations["cles"].get(cle, (None, None))
                if statut == "sensible":
                    champs.append({"image": image, "id_champ": str(e["id"]), "cle_normalisee": cle,
                                   "code": code, "ecriture": ""})
    n_exist, n_ajout = fusionner(ECRITURE_CHAMPS_CSV, COLS_CHAMPS, lambda l: (l["image"], l["id_champ"]), champs)
    print(f"{ECRITURE_CHAMPS_CSV.name} : {n_exist} lignes existantes, {n_ajout} ajoutées")
    n_exist, n_ajout = fusionner(VALEURS_ISOLEES_CSV, COLS_ISOLEES, lambda l: (l["image"], l["id_champ"]), isolees)
    print(f"{VALEURS_ISOLEES_CSV.name} : {n_exist} lignes existantes, {n_ajout} ajoutées")

    # Reste à faire
    annotations = charger_annotations()
    codes_inconnus = sorted({str(c) for s, c in annotations["cles"].values() if s == "sensible" and c not in tax["codes"]})
    print("Reste à annoter :")
    print(f"  clés sans statut           : {sum(1 for s, _ in annotations['cles'].values() if not s)}")
    print(f"  clés sensibles, code inconnu ou vide : {codes_inconnus}")
    print(f"  formulaires sans écriture  : {sum(1 for v in annotations['ecriture_formulaires'].values() if not v)}")
    print(f"  champs mixtes sans écriture: {sum(1 for v in annotations['ecriture_champs'].values() if not v)}")
    print(f"  valeurs isolées à trancher : {sum(1 for s, _ in annotations['isolees'].values() if not s)}")

    if not args.sans_images:
        planches(controle, annotations)


def planches(controle, annotations):
    from PIL import Image, ImageDraw
    images = xfund.index_images()
    (AIDE_DIR / "planches").mkdir(parents=True, exist_ok=True)
    (AIDE_DIR / "isolees").mkdir(parents=True, exist_ok=True)
    for d in controle:
        nom = xfund.fname(d)
        if nom not in images:
            continue
        img = Image.open(images[nom]).convert("RGB")
        dessin = ImageDraw.Draw(img)
        entites = {e["id"]: e for e in d.get("document", [])}
        for e, id_cle, _ in valeurs(d):
            b = xfund.boite(e["box"])
            if id_cle is None:
                statut, code = annotations["isolees"].get((nom, str(e["id"])), (None, None))
                couleur = COULEURS["isolee"] if statut is None else COULEURS.get(statut, COULEURS[None])
                x0, y0, x1, y1 = b
                m = AIDE_MARGE_DECOUPE
                img.crop((max(0, x0 - m), max(0, y0 - m), x1 + m, y1 + m)).save(
                    AIDE_DIR / "isolees" / f"{nom.rsplit('.', 1)[0]}_{e['id']}.png")
                etiquette = f"#{e['id']} {code or statut or 'ISOLEE'}"
            else:
                statut, code = annotations["cles"].get(normaliser_cle(entites[id_cle].get("text", "")), (None, None))
                couleur = COULEURS.get(statut, COULEURS[None])
                etiquette = code or statut or "?"
            dessin.rectangle(b, outline=couleur, width=4)
            dessin.text((b[0], max(0, b[1] - 12)), etiquette, fill=couleur)
        ratio = AIDE_LARGEUR_PLANCHE / img.width
        img.resize((AIDE_LARGEUR_PLANCHE, int(img.height * ratio))).save(AIDE_DIR / "planches" / nom, quality=85)
    print(f"Planches : {AIDE_DIR / 'planches'} ; valeurs isolées : {AIDE_DIR / 'isolees'}")


if __name__ == "__main__":
    main()
