"""Tests du manifeste des exemples de la démo publique (K5a) : lecture, ordre, refus des manifestes incohérents."""
import json

import pytest

from ml.config import EXEMPLES_MANIFESTE
from ml.exemples import ErreurExemples, charger_exemples


def _ecrire(racine, entrees, fichiers=("a.png", "b.png")):
    for nom in fichiers:
        (racine / nom).write_bytes(b"image")
    (racine / EXEMPLES_MANIFESTE).write_text(json.dumps(entrees), encoding="utf-8")


def test_manifeste_absent(tmp_path):
    assert charger_exemples(tmp_path) == {}


def test_manifeste_lu_dans_l_ordre(tmp_path):
    _ecrire(tmp_path, [{"id": "fr_val_2", "fichier": "b.png", "ecriture": "imprime"},
                       {"id": "fr_val_1", "fichier": "a.png", "ecriture": "manuscrit"}])
    exemples = charger_exemples(tmp_path)
    assert list(exemples) == ["fr_val_2", "fr_val_1"]
    assert exemples["fr_val_1"].fichier == tmp_path / "a.png"
    assert exemples["fr_val_1"].publique() == {"id": "fr_val_1", "ecriture": "manuscrit"}


@pytest.mark.parametrize("entrees", [
    {"id": "x"},                                                                      # pas une liste
    ["x"],                                                                            # pas un objet
    [{"id": "../a", "fichier": "a.png", "ecriture": "imprime"}],                      # identifiant invalide
    [{"id": "A", "fichier": "a.png", "ecriture": "imprime"}],
    [{"id": "a", "fichier": "a.png", "ecriture": "imprime"},
     {"id": "a", "fichier": "b.png", "ecriture": "imprime"}],                         # doublon
    [{"id": "a", "fichier": "a.png", "ecriture": "mixte"}],                           # écriture inconnue
    [{"id": "a", "fichier": "../a.png", "ecriture": "imprime"}],                      # chemin
    [{"id": "a", "fichier": "absent.png", "ecriture": "imprime"}],                    # fichier absent
])
def test_manifeste_incoherent_refuse(tmp_path, entrees):
    _ecrire(tmp_path, entrees)
    with pytest.raises(ErreurExemples):
        charger_exemples(tmp_path)


def test_manifeste_illisible_refuse(tmp_path):
    (tmp_path / EXEMPLES_MANIFESTE).write_text("{pas du json", encoding="utf-8")
    with pytest.raises(ErreurExemples):
        charger_exemples(tmp_path)
