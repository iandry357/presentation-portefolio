"""Jeton partagé backend <-> service (K5a) : le port 8010 est publié par Docker, donc joignable depuis Internet
malgré ufw ; toute route sauf /health exige l'en-tête JETON_ENTETE. Testable sans FastAPI (image kyc-explore)."""
import hmac
import os

from ml.config import JETON_ENV, JETON_LONGUEUR_MIN


class ErreurJeton(Exception):
    """Jeton absent de l'environnement ou trop court."""


def jeton_depuis_env(env: dict | None = None) -> str:
    """Jeton lu dans JETON_ENV ; arrêt du service s'il manque ou fait moins de JETON_LONGUEUR_MIN caractères."""
    valeur = (os.environ if env is None else env).get(JETON_ENV, "").strip()
    if not valeur:
        raise ErreurJeton(f"variable {JETON_ENV} absente : le service refuse de démarrer sans jeton")
    if len(valeur) < JETON_LONGUEUR_MIN:
        raise ErreurJeton(f"{JETON_ENV} : {len(valeur)} caractères, {JETON_LONGUEUR_MIN} au moins")
    return valeur


def jeton_valide(recu: str | None, attendu: str) -> bool:
    """Comparaison en temps constant ; un jeton absent ou vide est refusé."""
    if not recu:
        return False
    return hmac.compare_digest(recu.encode("utf-8"), attendu.encode("utf-8"))
