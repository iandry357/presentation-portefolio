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
    largeur: int                  # image d'origine : repère des boîtes des entités
    hauteur: int
    image_jpeg_base64: str        # image pseudonymisée, JPEG réduit par le service (K5c)
    entites: list[dict[str, Any]]
    controle: dict[str, Any] | None = None
    temps: dict[str, Any]
    versions: dict[str, Any]
