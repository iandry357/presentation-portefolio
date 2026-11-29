"""Validateurs (fonctions pures) : clé de contrôle quand elle existe (IBAN, NIR), sinon cohérence de format.
Entrée : la chaîne telle que lue (espaces, points, tirets, barres obliques tolérés)."""
import re
from datetime import date

from ml.config import (ANNEE_NAISSANCE_MIN, IBAN_LONGUEUR_MAX, IBAN_LONGUEUR_MIN, IBAN_LONGUEURS,
                       TELEPHONE_CHIFFRES_MAX, TELEPHONE_CHIFFRES_MIN)

CORSE = {"2A": "19", "2B": "18"}


def compacter(valeur: str) -> str:
    """Retire espaces, points, tirets et barres obliques ; met en majuscules."""
    return re.sub(r"[\s.\-/]", "", valeur).upper()


# ---------- IBAN (ISO 13616, mod 97) ----------
def iban_valide(valeur: str) -> bool:
    v = compacter(valeur)
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]+", v):
        return False
    attendue = IBAN_LONGUEURS.get(v[:2])
    if attendue is not None and len(v) != attendue:
        return False
    if not IBAN_LONGUEUR_MIN <= len(v) <= IBAN_LONGUEUR_MAX:
        return False
    chiffres = "".join(str(int(c, 36)) for c in v[4:] + v[:4])
    return int(chiffres) % 97 == 1


# ---------- NIR (sexe, année, mois, département, commune, ordre + clé) ----------
def nir_structure_valide(v13: str) -> bool:
    """13 premiers caractères compactés ; département 2A / 2B accepté."""
    if not re.fullmatch(r"[1278]\d{4}(\d{2}|2[AB])\d{6}", v13):
        return False
    mois = int(v13[3:5])
    return 1 <= mois <= 12 or 20 <= mois <= 42 or 50 <= mois <= 99


def nir_cle(v13: str) -> int:
    n = v13[:5] + CORSE.get(v13[5:7], v13[5:7]) + v13[7:]
    return 97 - int(n) % 97


def nir_valide(valeur: str) -> bool:
    v = compacter(valeur)
    if len(v) != 15 or not v[13:].isdigit() or not nir_structure_valide(v[:13]):
        return False
    return nir_cle(v[:13]) == int(v[13:])


# ---------- Téléphone ----------
def telephone_plausible(valeur: str) -> bool:
    """National : 9 ou 10 chiffres commençant par 0 (France, Belgique) ; +33 : 9 chiffres ; autre international : 8 à 15."""
    chiffres = re.sub(r"\D", "", valeur)
    international = valeur.lstrip().startswith("+") or chiffres.startswith("00")
    if not international:
        return len(chiffres) in (9, 10) and chiffres[0] == "0" and chiffres[1] != "0"
    if chiffres.startswith("00"):
        chiffres = chiffres[2:]
    if chiffres.startswith("330") and len(chiffres) == 12:    # +33 (0)6 ...
        chiffres = "33" + chiffres[3:]
    if chiffres.startswith("33"):
        return len(chiffres) == 11 and chiffres[2] != "0"
    return TELEPHONE_CHIFFRES_MIN <= len(chiffres) <= TELEPHONE_CHIFFRES_MAX


# ---------- Date ----------
def completer_annee(annee: int) -> int:
    """Année sur 2 chiffres : siècle courant si elle n'est pas dans le futur, sinon siècle précédent."""
    if annee >= 100:
        return annee
    courante = date.today().year % 100
    return 2000 + annee if annee <= courante else 1900 + annee


def date_naissance_plausible(jour: int, mois: int, annee: int) -> bool:
    annee = completer_annee(annee)
    if not ANNEE_NAISSANCE_MIN <= annee <= date.today().year:
        return False
    try:
        date(annee, mois, jour)
    except ValueError:
        return False
    return True


# ---------- Code postal ----------
def code_postal_plausible(valeur: str) -> bool:
    """5 chiffres, département 01 à 95, ou 97 / 98 (outre-mer, Monaco)."""
    v = compacter(valeur)
    if not re.fullmatch(r"\d{5}", v):
        return False
    dep = int(v[:2])
    return 1 <= dep <= 95 or dep in (97, 98)


# ---------- N° fiscal (format seul) ----------
def nif_format_valide(valeur: str) -> bool:
    """NIF français : 13 chiffres, le premier de 0 à 3."""
    return re.fullmatch(r"[0-3]\d{12}", compacter(valeur)) is not None


# ---------- N° de pièce d'identité (format seul, décision e) ----------
def type_piece_id(valeur: str) -> str | None:
    v = compacter(valeur)
    if re.fullmatch(r"\d{2}[A-Z]{2}\d{5}", v):
        return "passeport"
    if re.fullmatch(r"\d{4}[A-Z0-9]{3}\d{5}", v):
        return "cni_ancienne"
    if re.fullmatch(r"(?=.*\d)[A-Z0-9]{9}", v):
        return "cni_nouvelle"
    return None