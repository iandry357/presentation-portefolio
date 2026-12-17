"""Tests du rendu : masque en pixels, aplat identique au masque, étiquette ; JPEG publié (K5c)."""
import io

import numpy as np
from PIL import Image

from ml.alignement import Zone
from ml.rendu import encoder_jpeg, masque, rendre


def test_jpeg_reduit_aux_bonnes_proportions():
    image = Image.new("RGB", (2480, 3508), (255, 255, 255))
    with Image.open(io.BytesIO(encoder_jpeg(image, largeur_max=1240))) as sortie:
        assert sortie.format == "JPEG" and sortie.size == (1240, 1754)


def test_jpeg_image_etroite_pas_agrandie():
    image = Image.new("RGB", (600, 800), (255, 255, 255))
    with Image.open(io.BytesIO(encoder_jpeg(image, largeur_max=1240))) as sortie:
        assert sortie.size == (600, 800)


def test_jpeg_image_d_origine_intacte():
    image = Image.new("RGBA", (2000, 100), (255, 255, 255, 0))
    encoder_jpeg(image, largeur_max=1000)
    assert image.mode == "RGBA" and image.size == (2000, 100)


def _zone(boite, code="NOM"):
    return Zone(tuple(boite), code, "nom", 0.9, "test", 0, 1)


def test_masque_arrondi_vers_l_exterieur():
    m = masque([_zone([1.5, 2.2, 4.1, 5.0])], largeur=10, hauteur=10)
    assert m.shape == (10, 10)
    assert m[2:5, 1:5].all() and m.sum() == 3 * 4


def test_masque_borne_a_l_image():
    m = masque([_zone([-5, -5, 3, 3]), _zone([20, 20, 30, 30])], largeur=10, hauteur=10)
    assert m[0:3, 0:3].all() and m.sum() == 9


def test_aplat_identique_au_masque():
    image = Image.new("RGB", (50, 30), (255, 255, 255))
    zs = [_zone([5, 5, 45, 25])]
    noir = (np.array(rendre(image, zs, etiquette=False)) == 0).all(axis=2)
    assert (noir == masque(zs, 50, 30)).all()


def test_etiquette_dans_l_aplat_seulement():
    image = Image.new("RGB", (220, 50), (255, 255, 255))
    a = np.array(rendre(image, [_zone([0, 0, 200, 40])], etiquette=True))
    assert (a[:40, :200] != 0).any()                 # étiquette blanche écrite dans l'aplat
    assert (a[:, 200:] == 255).all() and (a[40:, :] == 255).all()


def test_etiquette_pseudonyme_par_span():
    # K4a : le pseudonyme fourni pour le span de la zone remplace « [CODE] » ; span absent -> « [CODE] »
    image = Image.new("RGB", (220, 50), (255, 255, 255))
    zs = [_zone([0, 0, 200, 40])]                    # span (0, 1)
    code = np.array(rendre(image, zs))
    pseudo = np.array(rendre(image, zs, etiquettes={(0, 1): "NOM_1"}))
    autre = np.array(rendre(image, zs, etiquettes={(5, 9): "NOM_1"}))
    assert (code != pseudo).any() and (code == autre).all()
    assert (pseudo[:, 200:] == 255).all() and (pseudo[40:, :] == 255).all()


def test_image_d_origine_intacte():
    image = Image.new("RGB", (20, 20), (255, 255, 255))
    rendre(image, [_zone([0, 0, 20, 20])])
    assert (np.array(image) == 255).all()
