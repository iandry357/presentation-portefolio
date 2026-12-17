"""
Publication (K5c) : image -> JPEG réduit pour l'affichage web.
Utilisé par le service (image pseudonymisée renvoyée) et par scripts/preparer_exemples.py (originaux des exemples),
pour que l'original et le rendu publiés aient la même taille.
"""
import io

from PIL import Image

from ml.config import SERVICE_RENDU_LARGEUR_MAX, SERVICE_RENDU_QUALITE_JPEG


def encoder_jpeg(image: Image.Image, largeur_max: int = SERVICE_RENDU_LARGEUR_MAX,
                 qualite: int = SERVICE_RENDU_QUALITE_JPEG) -> bytes:
    """Octets JPEG de l'image, réduite à largeur_max si plus large (proportions gardées) ; l'image reçue est intacte."""
    sortie = image.convert("RGB")                    # copie (JPEG sans transparence ni palette)
    if sortie.width > largeur_max:
        hauteur = max(1, round(sortie.height * largeur_max / sortie.width))
        sortie = sortie.resize((largeur_max, hauteur), Image.Resampling.LANCZOS)
    tampon = io.BytesIO()
    sortie.save(tampon, format="JPEG", quality=qualite, optimize=True)
    return tampon.getvalue()
