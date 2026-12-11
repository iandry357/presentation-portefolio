"""Tests de la table de correspondance chiffrée (K4b) : aller-retour, refus (mauvaise clé, autre dossier, fichier
altéré ou tronqué, format inconnu), identifiants de dossier, clé lue dans l'environnement, écriture atomique."""
import base64
import os

import pytest

from ml.config import TABLE_CLE_ENV, TABLES_DUREE_VIE_ENV, TABLES_DUREE_VIE_JOURS_DEFAUT
from ml.detection.contrat import Detection
from ml.pseudonymisation import (ErreurTable, Registre, charger, charger_registre, chemin_table, cle_depuis_env,
                                 chiffrer, dechiffrer, duree_vie_depuis_env, purger_tables, sauver, sauver_registre,
                                 verifier_identifiant)
from ml.pseudonymisation import table as module_table

DOSSIER = "dossier-1"


def _registre():
    r = Registre()
    r.pseudonyme(Detection(0, 6, "Martin", "NOM", "nom", 0.9, "test"))
    r.pseudonyme(Detection(10, 16, "Dupont", "NOM", "nom", 0.9, "test"))
    return r


@pytest.fixture
def cle():
    return os.urandom(32)


def test_aller_retour_registre(tmp_path, cle):
    sauver_registre(_registre(), DOSSIER, cle, tmp_path)
    suite = charger_registre(DOSSIER, cle, tmp_path)
    assert suite.pseudonyme(Detection(0, 6, "MARTIN", "NOM", "nom", 0.9, "test")) == "NOM_1"
    assert suite.pseudonyme(Detection(0, 6, "Durand", "NOM", "nom", 0.9, "test")) == "NOM_3"


def test_dossier_sans_table(tmp_path, cle):
    assert charger(DOSSIER, cle, tmp_path) is None
    assert charger_registre(DOSSIER, cle, tmp_path).entrees == {}


def test_aucune_valeur_en_clair_sur_disque(tmp_path, cle):
    chemin = sauver_registre(_registre(), DOSSIER, cle, tmp_path)
    contenu = chemin.read_bytes()
    assert b"Martin" not in contenu and b"NOM_1" not in contenu
    assert contenu.startswith(b"KYC1")


def test_nonce_different_a_chaque_chiffrement(cle):
    table = _registre().exporter()
    assert chiffrer(table, DOSSIER, cle) != chiffrer(table, DOSSIER, cle)


def test_mauvaise_cle_refusee(tmp_path, cle):
    sauver_registre(_registre(), DOSSIER, cle, tmp_path)
    with pytest.raises(ErreurTable):
        charger(DOSSIER, os.urandom(32), tmp_path)


def test_table_copiee_vers_un_autre_dossier_refusee(tmp_path, cle):
    chemin = sauver_registre(_registre(), DOSSIER, cle, tmp_path)
    chemin_table("dossier-2", tmp_path).write_bytes(chemin.read_bytes())
    with pytest.raises(ErreurTable):
        charger("dossier-2", cle, tmp_path)


def test_table_alteree_tronquee_ou_inconnue_refusee(cle):
    donnees = bytearray(chiffrer(_registre().exporter(), DOSSIER, cle))
    donnees[-1] ^= 1
    with pytest.raises(ErreurTable):
        dechiffrer(bytes(donnees), DOSSIER, cle)
    with pytest.raises(ErreurTable):
        dechiffrer(b"KYC1" + b"\x00" * 20, DOSSIER, cle)
    with pytest.raises(ErreurTable):
        dechiffrer(b"XXXX" + bytes(donnees[4:]), DOSSIER, cle)


@pytest.mark.parametrize("dossier", ["", "../x", "a/b", "A1", "-a", "a" * 65, "a.b", None])
def test_identifiant_invalide_refuse(tmp_path, cle, dossier):
    with pytest.raises(ErreurTable):
        verifier_identifiant(dossier)
    with pytest.raises(ErreurTable):
        sauver({}, dossier, cle, tmp_path)


def test_identifiant_uuid_accepte():
    assert verifier_identifiant("3f2b8c1e-9a4d-4e6f-8b7a-1c2d3e4f5a6b")


def test_cle_depuis_env():
    cle = os.urandom(32)
    assert cle_depuis_env({TABLE_CLE_ENV: base64.b64encode(cle).decode()}) == cle
    assert cle_depuis_env({TABLE_CLE_ENV: base64.urlsafe_b64encode(cle).decode()}) == cle
    for env in [{}, {TABLE_CLE_ENV: " "}, {TABLE_CLE_ENV: "pas du base64 !"},
                {TABLE_CLE_ENV: base64.b64encode(os.urandom(16)).decode()}]:
        with pytest.raises(ErreurTable):
            cle_depuis_env(env)


def test_ecriture_atomique(tmp_path, cle, monkeypatch):
    chemin = sauver_registre(_registre(), DOSSIER, cle, tmp_path)
    avant = chemin.read_bytes()

    def remplacement_en_echec(source, cible):
        raise OSError("disque plein")

    monkeypatch.setattr(module_table.os, "replace", remplacement_en_echec)
    with pytest.raises(OSError):
        sauver({"autre": 1}, DOSSIER, cle, tmp_path)
    assert chemin.read_bytes() == avant
    assert [p.name for p in tmp_path.iterdir()] == [chemin.name]     # aucun fichier temporaire laissé


# --- Purge au démarrage (K5a) ---

JOUR = 86400


def test_duree_vie_depuis_env():
    assert duree_vie_depuis_env({}) == TABLES_DUREE_VIE_JOURS_DEFAUT
    assert duree_vie_depuis_env({TABLES_DUREE_VIE_ENV: " 30 "}) == 30
    for valeur in ["0", "-1", "trente", "1.5"]:
        with pytest.raises(ErreurTable):
            duree_vie_depuis_env({TABLES_DUREE_VIE_ENV: valeur})


def test_purge_tables_expirees_seulement(tmp_path, cle):
    maintenant = 1_000 * JOUR
    vieille = sauver_registre(_registre(), "vieux", cle, tmp_path)
    recente = sauver_registre(_registre(), "recent", cle, tmp_path)
    temporaire = tmp_path / ".vieux.abc.tmp"
    temporaire.write_bytes(b"x")
    autre = tmp_path / "notes.txt"                                     # fichier étranger : jamais supprimé
    autre.write_bytes(b"x")
    for p in (vieille, temporaire, autre):
        os.utime(p, (maintenant - 31 * JOUR, maintenant - 31 * JOUR))
    os.utime(recente, (maintenant - 29 * JOUR, maintenant - 29 * JOUR))

    assert purger_tables(30, tmp_path, maintenant=maintenant) == 2
    assert sorted(p.name for p in tmp_path.iterdir()) == ["notes.txt", recente.name]


def test_purge_sans_repertoire(tmp_path):
    assert purger_tables(30, tmp_path / "absent") == 0
