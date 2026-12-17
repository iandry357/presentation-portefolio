"""
Schémas des routes /kyc/*. Le détail des entités, du contrôle et des temps reste celui du service ML
(aucune valeur en clair) ; le backend ne fait que le transmettre.
"""
from typing import Any, Literal

from pydantic import BaseModel


class KycStatut(BaseModel):
    etat: Literal["pret", "veille"]


class KycResultat(BaseModel):
    exemple: str | None = None
    largeur: int
    hauteur: int
    image_png_base64: str
    entites: list[dict[str, Any]]
    controle: dict[str, Any] | None = None
    temps: dict[str, Any]
    versions: dict[str, Any]
