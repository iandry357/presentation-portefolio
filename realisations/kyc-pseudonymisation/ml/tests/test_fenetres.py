"""Tests des fenêtres glissantes et du dédoublonnage (sans charger de modèle)."""
from ml.detection.gliner import dedoublonner, fenetres


def test_texte_court_une_fenetre():
    assert fenetres("un deux trois", taille=5, recouvrement=2) == [(0, 13)]


def test_fenetres_recouvrement():
    texte = " ".join(f"m{i}" for i in range(10))
    morceaux = [texte[a:b].split() for a, b in fenetres(texte, taille=4, recouvrement=2)]
    assert morceaux[0] == ["m0", "m1", "m2", "m3"]
    assert morceaux[1][:2] == ["m2", "m3"]
    assert morceaux[-1][-1] == "m9"
    assert all(len(m) <= 4 for m in morceaux)


def test_bornes_en_caracteres():
    texte = "a b c Jean d e"
    for a, b in fenetres(texte, taille=3, recouvrement=1):
        i = texte[a:b].find("Jean")
        if i >= 0:
            assert texte[a + i:a + i + 4] == "Jean"


def test_dedoublonner_garde_le_meilleur_score():
    bruts = [(5, 9, "first name", 0.6), (5, 9, "first name", 0.9), (5, 9, "last name", 0.3)]
    assert dedoublonner(bruts) == [(5, 9, "first name", 0.9), (5, 9, "last name", 0.3)]