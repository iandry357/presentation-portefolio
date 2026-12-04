"""Pseudonymisation (cahier, section 5, étape [5]) : même valeur -> même pseudonyme dans le document et le dossier.
Clé d'équivalence = (famille, valeur normalisée) : une confusion NOM / PRÉNOM ne crée pas deux pseudonymes.
Correspondance exacte après normalisation (K4a) : « Marie Martin » et « Martin » restent deux pseudonymes, deux
homonymes réels partagent le même. Le registre s'exporte en dictionnaire (table de correspondance, chiffrée en K4b)."""
import re
import unicodedata
from dataclasses import asdict, dataclass, field

from ml.config import PSEUDO_FORMAT, PSEUDO_TABLE_VERSION, TAXONOMIE_VERSION
from ml.detection.contrat import Detection


def _sans_accents(texte: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texte) if not unicodedata.combining(c))


def normaliser(texte: str, code: str, famille: str) -> str:
    """Forme canonique d'une valeur, selon sa famille (et son code pour la famille contact)."""
    if famille == "date":
        valeur = re.sub(r"\D", "", texte)
    elif famille == "identifiant":
        valeur = re.sub(r"[^0-9A-Z]", "", _sans_accents(texte).upper())
    elif code == "TELEPHONE":
        valeur = re.sub(r"\D", "", texte)
        if valeur.startswith("0033"):
            valeur = "0" + valeur[4:]
        elif valeur.startswith("33") and len(valeur) == 11:
            valeur = "0" + valeur[2:]
    elif code == "EMAIL":
        valeur = re.sub(r"\s", "", texte).lower()
    else:                                        # nom, adresse
        valeur = re.sub(r"[^0-9a-z]+", " ", _sans_accents(texte).lower()).strip()
    return valeur or texte.strip().lower()       # valeur sans caractère utile : texte brut, pour ne rien fusionner


@dataclass
class Entree:
    pseudonyme: str
    code: str                                    # code de la première occurrence (celui de l'étiquette)
    famille: str
    cle: str                                     # valeur normalisée
    variantes: list[str] = field(default_factory=list)   # textes bruts rencontrés (donnée personnelle)


class Registre:
    """Table de correspondance d'un dossier : (famille, clé) -> Entree ; compteur par code."""

    def __init__(self, format_pseudo: str = PSEUDO_FORMAT):
        self.format_pseudo = format_pseudo
        self.entrees: dict[tuple[str, str], Entree] = {}
        self.compteurs: dict[str, int] = {}

    def pseudonyme(self, d: Detection) -> str:
        cle = (d.famille, normaliser(d.texte, d.code, d.famille))
        entree = self.entrees.get(cle)
        if entree is None:
            n = self.compteurs.get(d.code, 0) + 1
            self.compteurs[d.code] = n
            entree = Entree(self.format_pseudo.format(code=d.code, n=n), d.code, d.famille, cle[1])
            self.entrees[cle] = entree
        if d.texte not in entree.variantes:
            entree.variantes.append(d.texte)
        return entree.pseudonyme

    def etiquettes(self, detections: list[Detection]) -> dict[tuple[int, int], str]:
        """Pseudonymes d'une page, attribués dans l'ordre de lecture : {(debut, fin) -> pseudonyme}
        (clé commune avec Zone.debut / Zone.fin, pour rendre())."""
        return {(d.debut, d.fin): self.pseudonyme(d) for d in sorted(detections, key=lambda d: (d.debut, d.fin))}

    def exporter(self) -> dict:
        """Table de correspondance sérialisable en JSON (contient les valeurs réelles : à chiffrer)."""
        return {"version": PSEUDO_TABLE_VERSION, "taxonomie": TAXONOMIE_VERSION, "format": self.format_pseudo,
                "compteurs": dict(self.compteurs), "entrees": [asdict(e) for e in self.entrees.values()]}

    @classmethod
    def importer(cls, table: dict) -> "Registre":
        if table.get("version") != PSEUDO_TABLE_VERSION:
            raise ValueError(f"version de table inattendue : {table.get('version')!r}")
        if table.get("taxonomie") != TAXONOMIE_VERSION:
            raise ValueError(f"table établie avec la taxonomie v{table.get('taxonomie')}, "
                             f"service en v{TAXONOMIE_VERSION}")
        registre = cls(table["format"])
        registre.compteurs = dict(table["compteurs"])
        for e in table["entrees"]:
            entree = Entree(**e)
            registre.entrees[(entree.famille, entree.cle)] = entree
        return registre
