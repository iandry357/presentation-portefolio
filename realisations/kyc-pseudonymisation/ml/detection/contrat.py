"""Contrat de détection commun : tout détecteur (règles, GLiNER, futur NER fine-tuné) renvoie des Detection.
La fusion, l'évaluation et le rendu ne dépendent que de ce contrat."""
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Detection:
    debut: int      # indice du premier caractère dans le texte
    fin: int        # indice après le dernier caractère (convention Python : texte[debut:fin])
    texte: str      # texte[debut:fin]
    code: str       # code de la taxonomie (NOM, IBAN...)
    famille: str    # famille du code (nom, date, adresse, contact, identifiant)
    score: float    # confiance dans [0, 1]
    source: str     # "regle:<nom>" ou "gliner:<modèle>"

    def chevauche(self, autre: "Detection") -> bool:
        return self.debut < autre.fin and autre.debut < self.fin

    def en_dict(self) -> dict:
        return asdict(self)