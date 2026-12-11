"""Exemples de la démo publique (K5a) : formulaires XFUND val listés dans un manifeste (EXEMPLES_DIR / EXEMPLES_MANIFESTE),
préparés par scripts/preparer_exemples.py. La route publique ne reçoit qu'un identifiant : jamais de chemin fourni
par l'appelant. Testable sans FastAPI (image kyc-explore)."""
import json
import re
from dataclasses import dataclass
from pathlib import Path

from ml.config import EXEMPLE_ID_MOTIF, EXEMPLES_DIR, EXEMPLES_MANIFESTE

_MOTIF = re.compile(EXEMPLE_ID_MOTIF)
ECRITURES = {"manuscrit", "imprime"}


class ErreurExemples(Exception):
    """Manifeste illisible ou incohérent (identifiant invalide ou en double, fichier absent, écriture inconnue)."""


@dataclass(frozen=True)
class Exemple:
    id: str
    fichier: Path
    ecriture: str

    def publique(self) -> dict:
        """Description renvoyée par GET /exemples (sans chemin)."""
        return {"id": self.id, "ecriture": self.ecriture}


def charger_exemples(repertoire: str | Path | None = None) -> dict[str, Exemple]:
    """Exemples du manifeste, dans son ordre ; dictionnaire vide si le manifeste n'existe pas (démo sans exemples)."""
    racine = Path(repertoire or EXEMPLES_DIR)
    manifeste = racine / EXEMPLES_MANIFESTE
    if not manifeste.exists():
        return {}
    try:
        entrees = json.loads(manifeste.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise ErreurExemples(f"manifeste illisible : {e}") from None
    if not isinstance(entrees, list):
        raise ErreurExemples("manifeste : liste attendue")

    exemples: dict[str, Exemple] = {}
    for entree in entrees:
        if not isinstance(entree, dict):
            raise ErreurExemples("manifeste : objet attendu par exemple")
        ident, fichier, ecriture = entree.get("id"), entree.get("fichier"), entree.get("ecriture")
        if not isinstance(ident, str) or not _MOTIF.fullmatch(ident):
            raise ErreurExemples(f"identifiant d'exemple invalide : {ident!r}")
        if ident in exemples:
            raise ErreurExemples(f"identifiant d'exemple en double : {ident}")
        if ecriture not in ECRITURES:
            raise ErreurExemples(f"{ident} : écriture inconnue {ecriture!r} (attendu : {sorted(ECRITURES)})")
        if not isinstance(fichier, str) or Path(fichier).name != fichier:
            raise ErreurExemples(f"{ident} : nom de fichier invalide (sans dossier)")
        chemin = racine / fichier
        if not chemin.is_file():
            raise ErreurExemples(f"{ident} : fichier absent {fichier}")
        exemples[ident] = Exemple(ident, chemin, ecriture)
    return exemples
