"""Tests unitaires des validateurs (l'IBAN, absent d'ai4privacy-fr, n'est couvert que par ces tests)."""
import pytest

from ml.detection import validateurs as v


@pytest.mark.parametrize("iban", [
    "FR76 3000 6000 0112 3456 7890 189",
    "DE89 3704 0044 0532 0130 00",
    "GB82 WEST 1234 5698 7654 32",          # pays hors liste : bornes + mod 97
])
def test_iban_valides(iban):
    assert v.iban_valide(iban)


@pytest.mark.parametrize("iban", [
    "DE89 3704 0044 0532 0130 01",          # un chiffre changé
    "FR76 3000 6000 0112 3456 7890 18",     # longueur FR fausse
    "1234 5678 9012 3456",                  # pas de code pays
])
def test_iban_invalides(iban):
    assert not v.iban_valide(iban)


@pytest.mark.parametrize("nir", [
    "1 85 05 78 006 084 91",
    "2 90 02 2A 123 456 78",                # Corse
])
def test_nir_valides(nir):
    assert v.nir_valide(nir)


@pytest.mark.parametrize("nir", [
    "1 85 05 78 006 084 92",                # clé fausse
    "3 85 05 78 006 084 91",                # sexe impossible
    "1 85 15 78 006 084 91",                # mois 15
    "1 85 05 78 006 084",                   # sans clé
])
def test_nir_invalides(nir):
    assert not v.nir_valide(nir)


def test_nir_structure_sans_cle():
    assert v.nir_structure_valide(v.compacter("1 85 05 78 006 084"))


@pytest.mark.parametrize("tel,attendu", [
    ("06 12 34 56 78", True),
    ("06.12.34.56.78", True),
    ("+33 6 12 34 56 78", True),
    ("+33 (0)6 12 34 56 78", True),
    ("0033 6 12 34 56 78", True),
    ("02 123 45 67", True),                 # Belgique fixe (9 chiffres)
    ("+41 22 123 45 67", True),
    ("00 12 34 56 78", True),               # 00 = préfixe international (ou OCR) : accepté, le rappel prime
    ("06 12 34 56", False),                 # national trop court (8 chiffres)
    ("12 34 56 78 90", False),
    ("+33 6 12 34 56", False),
])
def test_telephone(tel, attendu):
    assert v.telephone_plausible(tel) is attendu


@pytest.mark.parametrize("j,m,a,attendu", [
    (12, 3, 1994, True),
    (29, 2, 2000, True),
    (31, 2, 1994, False),
    (12, 13, 1994, False),
    (12, 3, 1850, False),
    (12, 3, 94, True),                      # complété en 1994
])
def test_date_naissance(j, m, a, attendu):
    assert v.date_naissance_plausible(j, m, a) is attendu


def test_completer_annee():
    assert v.completer_annee(94) == 1994
    assert v.completer_annee(5) == 2005


@pytest.mark.parametrize("cp,attendu", [
    ("75011", True), ("20000", True), ("97400", True),
    ("00123", False), ("96000", False), ("7501", False),
])
def test_code_postal(cp, attendu):
    assert v.code_postal_plausible(cp) is attendu


@pytest.mark.parametrize("nif,attendu", [
    ("1234567890123", True), ("0 12 34 567 890 12", True),
    ("4234567890123", False), ("123456789012", False),
])
def test_nif(nif, attendu):
    assert v.nif_format_valide(nif) is attendu


@pytest.mark.parametrize("piece,attendu", [
    ("12AB34567", "passeport"),
    ("0312750123456"[:12], "cni_ancienne"),
    ("X4RTBPFW4", "cni_nouvelle"),
    ("ABCDEFGHI", None),                    # aucun chiffre
    ("12345", None),
])
def test_type_piece_id(piece, attendu):
    assert v.type_piece_id(piece) == attendu