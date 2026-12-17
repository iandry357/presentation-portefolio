"""OCR : image -> document OCR (texte en ordre de lecture, lignes, mots avec boîtes)."""
from ml.ocr.lecture import document_ocr, rangees
from ml.ocr.moteur import Ligne, MoteurOCR
from ml.ocr.mots import decouper

__all__ = ["Ligne", "MoteurOCR", "decouper", "document_ocr", "lire_document", "rangees"]


def lire_document(moteur: MoteurOCR, image) -> dict:
    return document_ocr(moteur.lire(image))