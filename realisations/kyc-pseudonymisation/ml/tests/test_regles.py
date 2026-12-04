"""Tests unitaires des règles : spans exacts, contexte, faux positifs à éviter."""
import pytest

from ml.detection.regles import detecter


def textes(texte, code):
    return [d.texte for d in detecter(texte) if d.code == code]


def test_contrat():
    d = detecter("contact@exemple.fr")[0]
    assert (d.code, d.famille, d.source, d.score) == ("EMAIL", "contact", "regle:email", 1.0)


def test_email():
    assert textes("Contact : jean.dupont+kyc@exemple.fr, merci", "EMAIL") == ["jean.dupont+kyc@exemple.fr"]


def test_iban_suivi_d_un_mot():
    assert textes("IBAN : FR76 3000 6000 0112 3456 7890 189 Paris", "IBAN") == ["FR76 3000 6000 0112 3456 7890 189"]


def test_telephone_colle_a_une_date():
    t = "née le 12/03/1994 06 12 34 56 78"
    assert textes(t, "TELEPHONE") == ["06 12 34 56 78"]
    assert textes(t, "DATE_NAISSANCE") == ["12/03/1994"]


def test_deux_telephones():
    assert textes("Tél. 06 12 34 56 78 / 01 23 45 67 89", "TELEPHONE") == ["06 12 34 56 78", "01 23 45 67 89"]


def test_nir_avec_cle():
    assert textes("N° SS : 1 85 05 78 006 084 91", "NIR") == ["1 85 05 78 006 084 91"]


def test_nir_sans_cle_avec_contexte():
    assert textes("Numéro de sécurité sociale : 1 85 05 78 006 084", "NIR") == ["1 85 05 78 006 084"]


def test_nir_sans_cle_sans_contexte():
    assert textes("Référence 1 85 05 78 006 084", "NIR") == []


@pytest.mark.parametrize("t,attendu", [
    ("né le 1er mars 1994 à Lyon", "1er mars 1994"),
    ("date : 1994-03-12", "1994-03-12"),
    ("le 12.03.94", "12.03.94"),
    ("né en septembre/84", "septembre/84"),
    ("née en Décembre 1967", "Décembre 1967"),
    ("le janvier 4, 2024", "janvier 4, 2024"),
])
def test_dates(t, attendu):
    assert textes(t, "DATE_NAISSANCE") == [attendu]


@pytest.mark.parametrize("t", ["31/02/1994", "12/13/1850"])
def test_date_impossible(t):
    assert textes(f"le {t}", "DATE_NAISSANCE") == []


def test_code_postal():
    assert textes("12 rue des Lilas, 75011 Paris", "CODE_POSTAL") == ["75011"]
    assert textes("CP : 69003", "CODE_POSTAL") == ["69003"]
    assert textes("montant 12345 euros", "CODE_POSTAL") == []


def test_nif_contexte():
    assert textes("NIF : 1234567890123", "NUM_FISCAL") == ["1234567890123"]
    assert textes("Commande 1234567890123", "NUM_FISCAL") == []


def test_piece_id_contexte():
    assert textes("Passeport n° 12AB34567", "NUM_PIECE_ID") == ["12AB34567"]
    assert textes("Référence 12AB34567", "NUM_PIECE_ID") == []


# ---------- K3c [2] : règles tolérantes aux erreurs d'OCR ----------
def test_telephone_colle_a_un_mot():
    assert textes("Tél. portable06 56 74 38 99", "TELEPHONE") == ["06 56 74 38 99"]


def test_email_espace():
    assert textes("Votre courriel A @ h o t . c o m merci", "EMAIL") == ["A @ h o t . c o m"]
    assert textes("Mail: Tya @hotmail. com", "EMAIL") == ["Tya @hotmail. com"]


def test_chiffres_lus_un_a_un():
    t = "4 3 2 5 6 7 8 2 8 9 3 3 1 2 3"
    (d,) = [d for d in detecter(t) if d.source == "regle:chiffres_espaces"]
    assert (d.texte, d.code) == (t, "NIR")
    assert [d for d in detecter("06 12 34 56 78") if d.source == "regle:chiffres_espaces"] == []


def test_date_separateur_lu_comme_un():
    assert textes("Né(e) le 12/1011992", "DATE_NAISSANCE") == ["12/1011992"]
    assert textes("le 1211211994", "DATE_NAISSANCE") == ["1211211994"]