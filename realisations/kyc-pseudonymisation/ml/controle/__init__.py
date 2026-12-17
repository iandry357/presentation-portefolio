"""Contrôle (étape [7]) : re-OCR de l'image rendue et détection résiduelle hors aplats ; seconde passe (K4d)."""
from ml.controle.reocr import ResultatControle, controler, lignes_hors_aplats, part_masquee
from ml.controle.seconde_passe import VARIANTES, adjacente, selectionner

__all__ = ["ResultatControle", "controler", "lignes_hors_aplats", "part_masquee", "VARIANTES", "adjacente",
           "selectionner"]
