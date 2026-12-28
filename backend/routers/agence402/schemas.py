"""
Schémas Pydantic pour les routes /agence402/*.
La fiche entreprise et le résultat de rapprochement restent des dictionnaires libres : leur structure
est celle du pipeline (realisations/agence402), elle n'est pas dupliquée ici.
"""
from typing import Any, Dict, List, Optional
from pydantic import BaseModel


# ─────────────────────────────────────────
# Entreprise
# ─────────────────────────────────────────

class EntrepriseResponse(BaseModel):
    jour: str
    modele: Optional[str] = None
    genere_le: Optional[str] = None
    charge_le: Optional[str] = None
    sources: List[str] = []
    resume_activite: Optional[str] = None
    valeurs_controlees: Optional[int] = None
    valeurs_ancrees: Optional[int] = None
    fiche: Dict[str, Any]            # entreprise.json sans les personnes ni mention nominative


# ─────────────────────────────────────────
# Postes
# ─────────────────────────────────────────

class PosteItem(BaseModel):
    id_poste: str
    titre: Optional[str] = None
    url: Optional[str] = None
    contrat: Optional[str] = None
    lieu: Optional[str] = None
    experience: Optional[str] = None
    demarrage: Optional[str] = None
    introduction: Optional[str] = None
    missions: List[str] = []
    profil: List[str] = []
    atouts: List[str] = []
    pourquoi: List[str] = []
    processus: List[str] = []
    statut: Optional[str] = None     # ouvert / retiré
    premiere_vue: Optional[str] = None
    derniere_vue: Optional[str] = None


class PostesResponse(BaseModel):
    total: int
    postes: List[PosteItem]


# ─────────────────────────────────────────
# Sources
# ─────────────────────────────────────────

class PageSource(BaseModel):
    url: str
    type_page: Optional[str] = None
    titre: Optional[str] = None
    longueur: Optional[int] = None
    collecte_le: Optional[str] = None


class ExecutionItem(BaseModel):
    jour: str
    etape: str
    debut: str
    duree_s: Optional[float] = None
    statut: Optional[str] = None
    nb_elements: Optional[int] = None
    modele: Optional[str] = None
    nb_appels: Optional[int] = None
    llm_s: Optional[float] = None
    chargement_modele_s: Optional[float] = None
    erreur: Optional[str] = None


class SourcesResponse(BaseModel):
    nb_pages: int
    derniere_collecte: Optional[str] = None
    pages: List[PageSource]
    executions: List[ExecutionItem]


# ─────────────────────────────────────────
# Rapprochement (privé)
# ─────────────────────────────────────────

class RapprochementItem(BaseModel):
    id_poste: str
    titre: Optional[str] = None
    score: Optional[int] = None
    niveau: Optional[str] = None     # fort / moyen / faible
    resultat: Dict[str, Any]         # entrée complète du poste (critères, preuves, conseils…)


class RapprochementResponse(BaseModel):
    jour: Optional[str] = None
    modele: Optional[str] = None
    version_profil: Optional[str] = None
    genere_le: Optional[str] = None
    postes: List[RapprochementItem]