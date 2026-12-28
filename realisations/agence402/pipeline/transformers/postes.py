"""
Postes ouverts par règles. Les pages emploi-*.html suivent un gabarit unique (relevé le 2026-12-27) :
# Titre, couples libellé / valeur (Contrat, Lieu, Expérience, Démarrage), introduction, puis sections « ## » en listes.
Une page qui s'écarte du gabarit arrête l'étape (le site a changé : règles à revoir), sans poste partiel.
Entrée : data/pages/<jour>/ (index.json + .txt) ; sortie : data/extraction/<jour>/postes.json.
"""
import json
import logging
import re
from typing import Dict, List

from pipeline import config

logger = logging.getLogger(__name__)

# Gabarit relevé le 2026-12-27
CHAMPS = {"Contrat": "contrat", "Lieu": "lieu", "Expérience": "experience", "Démarrage": "demarrage"}
SECTIONS = {
    "Vos missions": "missions",
    "Votre profil": "profil",
    "Les plus": "atouts",
    "Pourquoi ce poste": "pourquoi",
    "Processus de recrutement": "processus",
}
SECTION_FIN = "Postuler"
LIGNES_IGNOREES = {"Postuler"}                  # bouton en tête de page
SECTIONS_OBLIGATOIRES = ("missions", "profil")
RE_NUMERO = re.compile(r"^\d{2}\s+")            # « 01 Premier échange » -> « Premier échange »


class GabaritInattendu(Exception):
    """Page de poste qui ne suit plus le gabarit."""


def _lire_poste(texte: str, page: Dict) -> Dict:
    lignes = texte.splitlines()
    titres = [ligne for ligne in lignes if ligne.startswith("# ")]
    if len(titres) != 1:
        raise GabaritInattendu(f"{page['fichier']} : {len(titres)} titres de niveau 1")

    poste = {
        "id_poste": page["fichier"].removeprefix("emploi-"),
        "titre": titres[0][2:].strip(),
        "url": page["url"],
        **{champ: None for champ in CHAMPS.values()},
        "introduction": "",
        **{section: [] for section in SECTIONS.values()},
        "empreinte": page["empreinte"],
        "collecte_le": page["collecte_le"],
    }

    # En-tête : couples libellé / valeur, puis introduction, jusqu'à la première section
    i = lignes.index(titres[0]) + 1
    while i < len(lignes) and not lignes[i].startswith("## "):
        ligne = lignes[i]
        if ligne in CHAMPS and i + 1 < len(lignes):
            poste[CHAMPS[ligne]] = lignes[i + 1]
            i += 2
            continue
        if ligne not in LIGNES_IGNOREES:
            poste["introduction"] = f"{poste['introduction']} {ligne}".strip()
        i += 1

    # Sections en listes, jusqu'à « ## Postuler »
    courante = None
    for ligne in lignes[i:]:
        if ligne.startswith("## "):
            nom = ligne[3:].strip()
            if nom == SECTION_FIN:
                break
            if nom not in SECTIONS:
                raise GabaritInattendu(f"{page['fichier']} : section inconnue « {nom} »")
            courante = SECTIONS[nom]
        elif ligne.startswith("- "):
            poste[courante].append(RE_NUMERO.sub("", ligne[2:].strip()))
        else:
            raise GabaritInattendu(f"{page['fichier']} : ligne hors liste dans {courante} : « {ligne[:60]} »")

    manquants = [c for c in CHAMPS.values() if not poste[c]] + [s for s in SECTIONS_OBLIGATOIRES if not poste[s]]
    if not poste["introduction"]:
        manquants.append("introduction")
    if manquants:
        raise GabaritInattendu(f"{page['fichier']} : champs manquants {manquants}")
    return poste


def extraire(jour: str) -> List[Dict]:
    """Lit les pages de poste collectées le <jour> et écrit postes.json."""
    dossier = config.PAGES_DIR / jour
    pages = json.loads((dossier / "index.json").read_text(encoding="utf-8"))

    postes = []
    for page in (p for p in pages if p["type_page"] == "poste"):
        texte = (dossier / f"{page['fichier']}.txt").read_text(encoding="utf-8")
        poste = _lire_poste(texte, page)
        postes.append(poste)
        logger.info(f"💼 {poste['titre']} : {len(poste['missions'])} missions, "
                    f"{len(poste['profil'])} critères de profil, {len(poste['atouts'])} atouts")

    sortie = config.EXTRACTION_DIR / jour
    sortie.mkdir(parents=True, exist_ok=True)
    (sortie / "postes.json").write_text(json.dumps(postes, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info(f"✅ {len(postes)} postes -> {sortie / 'postes.json'}")
    return postes