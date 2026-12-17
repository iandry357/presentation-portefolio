"""Tests du jeton partagé backend <-> service (K5a) : lecture dans l'environnement, refus au démarrage, comparaison."""
import pytest

from ml.acces import ErreurJeton, jeton_depuis_env, jeton_valide
from ml.config import JETON_ENV, JETON_LONGUEUR_MIN

JETON = "a" * JETON_LONGUEUR_MIN


def test_jeton_depuis_env():
    assert jeton_depuis_env({JETON_ENV: f"  {JETON}\n"}) == JETON


@pytest.mark.parametrize("env", [{}, {JETON_ENV: ""}, {JETON_ENV: "   "}, {JETON_ENV: "a" * (JETON_LONGUEUR_MIN - 1)}])
def test_jeton_absent_ou_court_refuse(env):
    with pytest.raises(ErreurJeton):
        jeton_depuis_env(env)


def test_jeton_valide():
    assert jeton_valide(JETON, JETON)


@pytest.mark.parametrize("recu", [None, "", "b" * JETON_LONGUEUR_MIN, JETON + "x", JETON[:-1]])
def test_jeton_refuse(recu):
    assert not jeton_valide(recu, JETON)
