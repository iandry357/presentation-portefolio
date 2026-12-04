"""Table de correspondance chiffrée (K4b, cahier section 2 « Réversibilité ») : la table d'un dossier (Registre.exporter)
est chiffrée en AES-256-GCM, l'identifiant du dossier passé en donnée authentifiée (une table renommée ou copiée
vers un autre dossier est refusée), et stockée à part des documents, un fichier par dossier, écrit de façon atomique.
Réversibilité = correspondance pseudonyme -> valeurs ; l'image d'origine n'est pas reconstructible (aplat).
La clé vient de l'environnement ; jamais de table en clair sur disque."""
import base64
import binascii
import json
import os
import re
import tempfile
import uuid
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from ml.config import (DOSSIER_ID_MOTIF, TABLE_CLE_ENV, TABLE_EXTENSION, TABLE_PREFIXE, TABLES_DIR_DEFAUT,
                       TABLES_DIR_ENV)
from ml.pseudonymisation.registre import Registre

NONCE_OCTETS = 12
CLE_OCTETS = 32
TAG_OCTETS = 16
_MOTIF = re.compile(DOSSIER_ID_MOTIF)


class ErreurTable(Exception):
    """Clé absente ou invalide, identifiant de dossier invalide, table illisible (mauvaise clé, autre dossier,
    fichier altéré ou tronqué)."""


def cle_depuis_env(env: dict | None = None) -> bytes:
    """Clé AES-256 lue dans TABLE_CLE_ENV (base64 standard ou « urlsafe »)."""
    valeur = (os.environ if env is None else env).get(TABLE_CLE_ENV, "").strip()
    if not valeur:
        raise ErreurTable(f"variable {TABLE_CLE_ENV} absente : aucune table ne peut être lue ni écrite")
    try:
        cle = base64.b64decode(valeur.replace("-", "+").replace("_", "/"), validate=True)
    except binascii.Error:
        raise ErreurTable(f"{TABLE_CLE_ENV} n'est pas du base64 valide") from None
    if len(cle) != CLE_OCTETS:
        raise ErreurTable(f"{TABLE_CLE_ENV} : {len(cle)} octets, {CLE_OCTETS} attendus")
    return cle


def nouvel_identifiant() -> str:
    return str(uuid.uuid4())


def verifier_identifiant(dossier: str) -> str:
    if not isinstance(dossier, str) or not _MOTIF.fullmatch(dossier):
        raise ErreurTable(f"identifiant de dossier invalide (attendu : {DOSSIER_ID_MOTIF})")
    return dossier


def _donnee_authentifiee(dossier: str) -> bytes:
    return TABLE_PREFIXE + b":" + dossier.encode("ascii")


def chiffrer(table: dict, dossier: str, cle: bytes) -> bytes:
    verifier_identifiant(dossier)
    nonce = os.urandom(NONCE_OCTETS)
    clair = json.dumps(table, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return TABLE_PREFIXE + nonce + AESGCM(cle).encrypt(nonce, clair, _donnee_authentifiee(dossier))


def dechiffrer(donnees: bytes, dossier: str, cle: bytes) -> dict:
    verifier_identifiant(dossier)
    if not donnees.startswith(TABLE_PREFIXE):
        raise ErreurTable("format de table inconnu")
    corps = donnees[len(TABLE_PREFIXE):]
    if len(corps) < NONCE_OCTETS + TAG_OCTETS:
        raise ErreurTable("table tronquée")
    nonce, chiffre = corps[:NONCE_OCTETS], corps[NONCE_OCTETS:]
    try:
        clair = AESGCM(cle).decrypt(nonce, chiffre, _donnee_authentifiee(dossier))
    except InvalidTag:
        raise ErreurTable("déchiffrement refusé : mauvaise clé, autre dossier ou table altérée") from None
    return json.loads(clair.decode("utf-8"))


def repertoire_tables(repertoire: str | Path | None = None) -> Path:
    return Path(repertoire or os.environ.get(TABLES_DIR_ENV) or TABLES_DIR_DEFAUT)


def chemin_table(dossier: str, repertoire: str | Path | None = None) -> Path:
    return repertoire_tables(repertoire) / f"{verifier_identifiant(dossier)}{TABLE_EXTENSION}"


def sauver(table: dict, dossier: str, cle: bytes, repertoire: str | Path | None = None) -> Path:
    """Écriture atomique : fichier temporaire dans le même dossier, puis remplacement."""
    cible = chemin_table(dossier, repertoire)
    cible.parent.mkdir(parents=True, exist_ok=True)
    donnees = chiffrer(table, dossier, cle)
    fd, temporaire = tempfile.mkstemp(dir=cible.parent, prefix=f".{dossier}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(donnees)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temporaire, cible)
    except BaseException:
        Path(temporaire).unlink(missing_ok=True)
        raise
    return cible


def charger(dossier: str, cle: bytes, repertoire: str | Path | None = None) -> dict | None:
    """Table déchiffrée du dossier, ou None si le dossier n'a pas encore de table."""
    cible = chemin_table(dossier, repertoire)
    if not cible.exists():
        return None
    return dechiffrer(cible.read_bytes(), dossier, cle)


def charger_registre(dossier: str, cle: bytes, repertoire: str | Path | None = None) -> Registre:
    """Registre du dossier (vide si nouveau) : les pages suivantes gardent les mêmes pseudonymes."""
    table = charger(dossier, cle, repertoire)
    return Registre() if table is None else Registre.importer(table)


def sauver_registre(registre: Registre, dossier: str, cle: bytes, repertoire: str | Path | None = None) -> Path:
    return sauver(registre.exporter(), dossier, cle, repertoire)
