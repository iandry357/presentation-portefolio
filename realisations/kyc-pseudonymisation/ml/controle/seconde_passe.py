"""Seconde passe (K4d) : alertes du contrôle masquées à leur tour, selon une variante de sélection.
Fonction pure (ni OCR ni modèle) : l'appelant réaligne les alertes retenues sur les mots relus, avec la marge de
service, et dessine leurs aplats sur le premier rendu. Mesurée sur train seulement (val non remesuré) ; désactivée
par défaut dans le service (SECONDE_PASSE_ACTIVE).

Variantes :
  aucune      V0, référence
  toutes      V1, toutes les alertes
  adjacentes  V2, alerte sur la même rangée qu'un aplat de la première passe et proche de lui (reste d'une valeur
              masquée en partie)
  regles      V3, alerte dont la source contient une règle (« regle: »)
  score       V4, alerte de score au moins égal à score_min"""
from ml.alignement import Zone
from ml.config import (SECONDE_PASSE_ECART_MAX, SECONDE_PASSE_RECOUVREMENT_Y, SECONDE_PASSE_SCORE_MIN,
                       SECONDE_PASSE_VARIANTE)
from ml.detection.contrat import Detection

VARIANTES = ("aucune", "toutes", "adjacentes", "regles", "score")


def _recouvrement_vertical(a, b) -> float:
    """Part de la hauteur de la boîte a recouverte verticalement par la boîte b."""
    return max(0.0, min(a[3], b[3]) - max(a[1], b[1])) / max(1e-6, a[3] - a[1])


def _ecart_horizontal(a, b) -> float:
    """Écart horizontal entre deux boîtes (0 si elles se chevauchent en x)."""
    return max(0.0, max(a[0], b[0]) - min(a[2], b[2]))


def adjacente(zone: Zone, zones_passe1: list[Zone], ecart_max: float = SECONDE_PASSE_ECART_MAX,
              recouvrement_y: float = SECONDE_PASSE_RECOUVREMENT_Y) -> bool:
    """Vrai si la zone d'alerte (sans marge) est sur la même rangée qu'un aplat de la première passe (hauteur de
    l'alerte recouverte à au moins recouvrement_y) et à un écart horizontal d'au plus ecart_max × sa hauteur ;
    les aplats de la première passe comprennent leur marge."""
    hauteur = zone.boite[3] - zone.boite[1]
    return any(_recouvrement_vertical(zone.boite, z.boite) >= recouvrement_y
               and _ecart_horizontal(zone.boite, z.boite) <= ecart_max * hauteur for z in zones_passe1)


def selectionner(alertes: list[Detection], zones_alertes: list[Zone], zones_passe1: list[Zone],
                 variante: str = SECONDE_PASSE_VARIANTE, score_min: float = SECONDE_PASSE_SCORE_MIN,
                 ecart_max: float = SECONDE_PASSE_ECART_MAX,
                 recouvrement_y: float = SECONDE_PASSE_RECOUVREMENT_Y) -> list[Detection]:
    """Alertes à masquer (ordre d'origine conservé). alertes / zones_alertes : ResultatControle.alertes / .zones
    (une zone par alerte et par ligne relue, même span) ; zones_passe1 : aplats de la première passe."""
    if variante not in VARIANTES:
        raise ValueError(f"variante de seconde passe inconnue : {variante!r} (attendu : {VARIANTES})")
    if variante == "aucune":
        return []
    if variante == "toutes":
        return list(alertes)
    if variante == "regles":
        return [a for a in alertes if "regle:" in a.source]
    if variante == "score":
        return [a for a in alertes if a.score >= score_min]
    par_span = {}
    for z in zones_alertes:
        par_span.setdefault((z.debut, z.fin), []).append(z)
    return [a for a in alertes
            if any(adjacente(z, zones_passe1, ecart_max, recouvrement_y) for z in par_span.get((a.debut, a.fin), []))]
