"""Rendu : zones -> image pseudonymisée (aplat V1) ; masque en pixels partagé avec la mesure du niveau B ;
JPEG réduit pour l'affichage web (K5c)."""
from ml.rendu.aplat import masque, rendre
from ml.rendu.publication import encoder_jpeg

__all__ = ["encoder_jpeg", "masque", "rendre"]
