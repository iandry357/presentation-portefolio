"""Tests OCR sans modèle : découpage des lignes en mots, ordre de lecture, document OCR."""
from ml.ocr import Ligne, decouper, document_ocr, rangees


def test_decouper_prorata():
    mots = decouper(Ligne("Nom Dupont", [0, 10, 100, 20], 1.0))       # 10 caractères -> 10 px par caractère
    assert [m["texte"] for m in mots] == ["Nom", "Dupont"]
    assert mots[0]["boite"] == [0.0, 10, 30.0, 20]
    assert mots[1]["boite"] == [40.0, 10, 100.0, 20]
    assert (mots[1]["debut_ligne"], mots[1]["fin_ligne"]) == (4, 10)


def test_decouper_espaces_multiples():
    mots = decouper(Ligne("a  b", [0, 0, 40, 10], 1.0))
    assert [m["boite"][0] for m in mots] == [0.0, 30.0]


def test_rangees_meme_rangee_triee_par_x():
    cle = Ligne("Nom :", [0, 0, 50, 20], 1.0)
    valeur = Ligne("Dupont", [100, 2, 200, 22], 1.0)                 # centres 10 et 12, tolérance 0,5 × 20
    dessous = Ligne("Ville", [0, 40, 50, 60], 1.0)
    r = rangees([dessous, valeur, cle])
    assert [[l.texte for l in rangee] for rangee in r] == [["Nom :", "Dupont"], ["Ville"]]


def test_rangees_hauteurs_differentes():
    haute = Ligne("Titre", [0, 0, 100, 60], 1.0)                     # centre 30
    basse = Ligne("note", [200, 45, 260, 55], 1.0)                   # centre 50 : écart 20 >= 0,5 × 10
    assert len(rangees([haute, basse])) == 2


def test_document_ocr_spans_coherents():
    doc = document_ocr([Ligne("Ville", [0, 40, 50, 60], 0.9), Ligne("Nom :", [0, 0, 50, 20], 0.8),
                        Ligne("Dupont", [100, 2, 200, 22], 0.7)])
    assert doc["texte"] == "Nom :\nDupont\nVille"
    assert [l["rangee"] for l in doc["lignes"]] == [0, 0, 1]
    for m in doc["mots"]:
        assert doc["texte"][m["debut"]:m["fin"]] == m["texte"]
    for l in doc["lignes"]:
        assert doc["texte"][l["debut"]:l["fin"]] == l["texte"]
    assert [m["ligne"] for m in doc["mots"]] == [0, 0, 1, 2]


def test_document_ocr_vide():
    assert document_ocr([]) == {"texte": "", "lignes": [], "mots": []}


def test_decouper_positions_rapidocr():
    l = Ligne("Nom Dupont", [0, 10, 100, 20], 1.0, mots=(("Nom", [2, 11, 25, 19]), ("Dupont", [48, 12, 98, 19])))
    mots = decouper(l)
    assert [m["boite"] for m in mots] == [[2, 10, 25, 20], [48, 10, 98, 20]]    # x de RapidOCR, y de la ligne
    assert {m["source"] for m in mots} == {"rapidocr"}


def test_decouper_repli_prorata_si_decoupage_different():
    l = Ligne("Nom Dupont", [0, 10, 100, 20], 1.0, mots=(("NomDupont", [0, 10, 100, 20]),))
    mots = decouper(l)
    assert mots[1]["boite"] == [40.0, 10, 100.0, 20]
    assert {m["source"] for m in mots} == {"prorata"}


def test_document_ocr_source_des_mots():
    doc = document_ocr([Ligne("Nom Dupont", [0, 0, 100, 20], 1.0, mots=(("Nom", [0, 0, 30, 20]), ("Dupont", [45, 0, 100, 20]))),
                        Ligne("Paris", [0, 40, 50, 60], 1.0)])
    assert [m["source"] for m in doc["mots"]] == ["rapidocr", "rapidocr", "prorata"]