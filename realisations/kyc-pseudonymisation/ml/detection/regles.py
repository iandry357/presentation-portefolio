"""Détection par règles : motif large + validateur + mot-clé de contexte si la règle l'exige.
Renvoie des Detection au contrat commun ; les chevauchements sont tranchés par la fusion (ml/fusion).
K3c [2] : règles tolérantes aux erreurs d'OCR (REGLES_OCR, activées par REGLES_OCR_ACTIVES)."""
import re
import unicodedata
from dataclasses import dataclass
from typing import Callable

from ml.config import CONTEXTE_AVANT, MOTS_CONTEXTE, REGLES_OCR_ACTIVES, SCORES_REGLES
from ml.detection import validateurs as v
from ml.detection.contrat import Detection
from ml.taxonomie import charger_taxonomie, famille

Span = tuple                                        # début, fin, score [, code si différent de celui de la règle]

MOIS = {"janvier": 1, "fevrier": 2, "mars": 3, "avril": 4, "mai": 5, "juin": 6, "juillet": 7,
        "aout": 8, "septembre": 9, "octobre": 10, "novembre": 11, "decembre": 12}
VILLE_APRES = re.compile(r"\s*,?\s*[A-ZÀ-Ý][A-Za-zÀ-ÿ'\-]+")
MOIS_RE = r"janvier|f[ée]vrier|mars|avril|mai|juin|juillet|ao[uû]t|septembre|octobre|novembre|d[ée]cembre"


# ---------- Outils ----------
def _normaliser(t: str) -> str:
    t = "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c))
    return t.lower().replace("’", "'")


def _contexte(texte: str, debut: int, code: str) -> bool:
    fenetre = _normaliser(texte[max(0, debut - CONTEXTE_AVANT):debut])
    return any(re.search(rf"(?<!\w){re.escape(m)}(?!\w)", fenetre) for m in MOTS_CONTEXTE[code])


def _segments_valides(texte: str, debut: int, fin: int, valide: Callable[[str], bool]) -> list[tuple[int, int]]:
    """Découpe un candidat aux espaces ; garde, de gauche à droite, les plus longs sous-segments valides."""
    blancs = list(re.finditer(r"\s+", texte[debut:fin]))
    debuts = [d for d in [debut] + [debut + m.end() for m in blancs] if re.match(r"[\w+(]", texte[d])]
    fins = [f for f in [debut + m.start() for m in blancs] + [fin] if re.match(r"[\w)]", texte[f - 1])]
    segments, i = [], 0
    while i < len(debuts):
        d = debuts[i]
        f = next((f for f in reversed(fins) if f > d and valide(texte[d:f])), None)
        if f is None:
            i += 1
            continue
        segments.append((d, f))
        i = next((k for k, b in enumerate(debuts) if b >= f), len(debuts))
    return segments


# ---------- Vérificateurs : (texte, correspondance) -> spans retenus ----------
def _email(texte, m) -> list[Span]:
    return [(m.start(), m.end(), SCORES_REGLES["EMAIL"])]


def _iban(texte, m) -> list[Span]:
    return [(d, f, SCORES_REGLES["IBAN"]) for d, f in _segments_valides(texte, m.start(), m.end(), v.iban_valide)]


def _telephone(texte, m) -> list[Span]:
    return [(d, f, SCORES_REGLES["TELEPHONE"])
            for d, f in _segments_valides(texte, m.start(), m.end(), v.telephone_plausible)]


def _nir(texte, m) -> list[Span]:
    valeur = v.compacter(m.group())
    if len(valeur) == 15 and v.nir_valide(valeur):
        return [(m.start(), m.end(), SCORES_REGLES["NIR"])]
    if v.nir_structure_valide(valeur[:13]) and _contexte(texte, m.start(), "NIR"):
        return [(m.start(), m.end(), SCORES_REGLES["NIR_SANS_CLE"])]
    return []


def _date(texte, m) -> list[Span]:
    g = m.groupdict()
    mois = MOIS[_normaliser(g["mois_lettres"])] if g.get("mois_lettres") else int(g["mois"])
    jour = int(g["jour"]) if g.get("jour") else 1          # « septembre/84 » : jour inconnu
    annee = int(g["annee"])
    if v.date_naissance_plausible(jour, mois, annee) or v.date_naissance_plausible(mois, jour, annee):
        return [(m.start(), m.end(), SCORES_REGLES["DATE_NAISSANCE"])]
    return []


def _code_postal(texte, m) -> list[Span]:
    if v.code_postal_plausible(m.group()) and (_contexte(texte, m.start(), "CODE_POSTAL")
                                                or VILLE_APRES.match(texte, m.end())):
        return [(m.start(), m.end(), SCORES_REGLES["CODE_POSTAL"])]
    return []


def _format_contexte(code: str, valide: Callable[[str], bool]):
    def verifier(texte, m) -> list[Span]:
        if valide(m.group()) and _contexte(texte, m.start(), code):
            return [(m.start(), m.end(), SCORES_REGLES[code])]
        return []
    return verifier


# ---------- Vérificateurs tolérants aux erreurs d'OCR (K3c [2]) ----------
def _email_espace(texte, m) -> list[Span]:
    """Email dont l'OCR a espacé les morceaux (« A @ h o t . c o m ») ; sans blanc, la règle « email » suffit."""
    if not re.search(r"\s", m.group()):
        return []
    return [(m.start(), m.end(), SCORES_REGLES["EMAIL_ESPACE"])]


def _chiffres_espaces(texte, m) -> list[Span]:
    """Suite de chiffres lus un à un (« 4 3 2 5 6 … ») : code selon le nombre de chiffres."""
    chiffres = re.sub(r"\D", "", m.group())
    if len(chiffres) == 10 and chiffres[0] == "0":
        code = "TELEPHONE"
    elif len(chiffres) in (13, 15):
        code = "NIR"
    else:
        code = "NUM_PIECE_ID"
    return [(m.start(), m.end(), SCORES_REGLES["CHIFFRES_ESPACES"], code)]


def _date_ocr(texte, m) -> list[Span]:
    """Date dont un séparateur a été lu « 1 » (« 12/1011992 », « 1211211994 ») ; dates intactes : règle « date_num »."""
    if m.group("s1") != "1" and m.group("s2") != "1":
        return []
    return [(d, f, SCORES_REGLES["DATE_OCR"]) for d, f, _ in _date(texte, m)]


# ---------- Règles ----------
@dataclass(frozen=True)
class Regle:
    nom: str
    code: str
    motif: re.Pattern
    verifier: Callable[[str, re.Match], list[Span]]


REGLES_BASE = [
    Regle("email", "EMAIL", re.compile(r"[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)+"), _email),
    Regle("iban", "IBAN", re.compile(r"(?<![A-Za-z0-9])[A-Za-z]{2}\d{2}(?:\s?[A-Za-z0-9]{1,4}){3,8}"), _iban),
    Regle("telephone", "TELEPHONE",
          re.compile(r"(?<![\w+])(?:(?:\+|00)\s?)?\d[\d .\-/()]{6,}\d(?!\w)"), _telephone),
    Regle("nir", "NIR",
          re.compile(r"(?<!\w)[1278][\s.]?\d{2}[\s.]?\d{2}[\s.]?(?:\d{2}|2[AaBb])[\s.]?\d{3}[\s.]?\d{3}"
                     r"(?:[\s.]?\d{2})?(?!\w)"), _nir),
    Regle("date_num", "DATE_NAISSANCE",
          re.compile(r"(?<!\d)(?P<jour>\d{1,2})\s?[/.\-]\s?(?P<mois>\d{1,2})\s?[/.\-]\s?(?P<annee>\d{4}|\d{2})(?!\d)"),
          _date),
    Regle("date_iso", "DATE_NAISSANCE",
          re.compile(r"(?<!\d)(?P<annee>\d{4})-(?P<mois>\d{2})-(?P<jour>\d{2})(?!\d)"), _date),
    Regle("date_lettres", "DATE_NAISSANCE",        # « 1er mars 1994 », « mars 1994 », « septembre/84 »
          re.compile(rf"(?<!\w)(?:(?P<jour>\d{{1,2}})(?:er)?\s+)?(?P<mois_lettres>{MOIS_RE})\s*[/.\-]?\s*"
                     rf"(?P<annee>\d{{4}}|\d{{2}})(?!\d)", re.I), _date),
    Regle("date_mois_jour", "DATE_NAISSANCE",      # « janvier 4, 2024 »
          re.compile(rf"(?<!\w)(?P<mois_lettres>{MOIS_RE})\s+(?P<jour>\d{{1,2}})(?:er)?,?\s+(?P<annee>\d{{4}})(?!\d)",
                     re.I), _date),
    Regle("code_postal", "CODE_POSTAL", re.compile(r"(?<!\d)\d{2}\s?\d{3}(?!\d)"), _code_postal),
    Regle("nif", "NUM_FISCAL", re.compile(r"(?<!\d)[0-3](?:[\s.]?\d){12}(?!\d)"),
          _format_contexte("NUM_FISCAL", v.nif_format_valide)),
    Regle("piece_id", "NUM_PIECE_ID", re.compile(r"(?<!\w)[A-Za-z0-9]{9,12}(?!\w)"),
          _format_contexte("NUM_PIECE_ID", lambda s: v.type_piece_id(s) is not None)),
]

REGLES_OCR = [
    Regle("telephone_colle", "TELEPHONE",          # « portable06 56 74 38 99 » : numéro collé à un mot
          re.compile(r"(?<=[^\W\d_])(?:(?:\+|00)\s?)?\d[\d .\-/()]{6,}\d(?!\w)"), _telephone),
    Regle("email_espace", "EMAIL",
          re.compile(r"(?<![\w@])[\w.+\-]+\s{0,2}@\s{0,2}[\w\-]+(?:\s{0,2}[\w\-]+){0,4}?\s{0,2}\.\s{0,2}"
                     r"[A-Za-z](?:\s?[A-Za-z]){1,5}(?!\w)"), _email_espace),
    Regle("chiffres_espaces", "NUM_PIECE_ID",
          re.compile(r"(?<!\d)\d{1,2}(?:\s\d){8,}(?:\s\d{1,2})?(?!\d)"), _chiffres_espaces),
    Regle("date_ocr", "DATE_NAISSANCE",
          re.compile(r"(?<!\d)(?P<jour>\d{2})(?P<s1>[/.\-]|1)(?P<mois>\d{2})(?P<s2>[/.\-]|1)"
                     r"(?P<annee>(?:19|20)\d{2})(?!\d)"), _date_ocr),
]

REGLES = REGLES_BASE + (REGLES_OCR if REGLES_OCR_ACTIVES else [])


def detecter(texte: str, tax: dict | None = None) -> list[Detection]:
    tax = tax or charger_taxonomie()
    detections = []
    for r in REGLES:
        for m in r.motif.finditer(texte):
            for span in r.verifier(texte, m):
                d, f, score = span[:3]
                code = span[3] if len(span) > 3 else r.code
                detections.append(Detection(d, f, texte[d:f], code, famille(tax, code), score, f"regle:{r.nom}"))
    return sorted(detections, key=lambda x: (x.debut, x.fin))
