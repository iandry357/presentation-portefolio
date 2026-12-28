import { request } from '@/lib/api';

const API_BASE = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

// ─────────────────────────────────────────
// Types (alignés sur backend/routers/agence402/schemas.py ; fiche typée pour les champs affichés)
// Une valeur masquée par le backend (mention nominative) arrive à null.
// ─────────────────────────────────────────

type Texte = string | null;

export interface TitreDescription {
  titre: Texte;
  description?: Texte;
}

export interface Chiffre {
  valeur: Texte;
  libelle: Texte;
}

export interface Identite {
  accroche?: Texte;
  problematique?: TitreDescription[];
  reponse?: Texte;
  historique?: { date: Texte; evenement: Texte }[];
  garanties?: Texte[];
  normes?: Texte[];
}

export interface Offre {
  numero?: Texte;
  nom: Texte;
  titre?: Texte;
  chapeau?: Texte;
  etapes?: TitreDescription[];
  points_forts?: TitreDescription[];
  cas_usage?: TitreDescription[];
  livrables?: Texte[];
  formats?: Texte[];
  materiel?: Texte[];
  chiffres?: Chiffre[];
  url_source?: Texte;
}

export interface SecteurMisEnAvant {
  nom: Texte;
  accroche?: Texte;
  usages?: Texte[];
}

export interface CasClient {
  client: Texte;
  type_organisation?: Texte;
  confidentiel?: boolean;
  mission?: Texte;
  description?: Texte;
  resultats?: Texte[];
  actions?: Texte[];
  environnement?: Texte[];
  offres?: Texte[];
  sources?: Texte[];
}

export interface Outil {
  nom: Texte;
  description?: Texte;
  etapes?: TitreDescription[];
  limites?: Texte[];
  garanties?: Texte[];
}

export interface Produit {
  nom: Texte;
  statut?: Texte;
  date?: Texte;
  source?: Texte;
}

export interface Fiche {
  identite?: Identite;
  offres?: Offre[];
  secteurs?: { liste?: Texte[]; mis_en_avant?: SecteurMisEnAvant[] };
  cas_clients?: CasClient[];
  outils?: Outil[];
  produits?: Produit[];
  recrutement?: { accroche?: Texte; arguments?: TitreDescription[] };
}

export interface EntrepriseResponse {
  jour: string;
  modele: Texte;
  genere_le: Texte;
  charge_le: Texte;
  sources: string[];
  resume_activite: Texte;
  valeurs_controlees: number | null;
  valeurs_ancrees: number | null;
  fiche: Fiche;
}

export interface Poste {
  id_poste: string;
  titre: Texte;
  url: Texte;
  contrat: Texte;
  lieu: Texte;
  experience: Texte;
  demarrage: Texte;
  introduction: Texte;
  missions: string[];
  profil: string[];
  atouts: string[];
  pourquoi: string[];
  processus: string[];
  statut: Texte;
  premiere_vue: Texte;
  derniere_vue: Texte;
}

export interface PostesResponse {
  total: number;
  postes: Poste[];
}

export interface PageSource {
  url: string;
  type_page: Texte;
  titre: Texte;
  longueur: number | null;
  collecte_le: Texte;
}

export interface ExecutionItem {
  jour: string;
  etape: string;
  debut: string;
  duree_s: number | null;
  statut: Texte;
  nb_elements: number | null;
  modele: Texte;
  nb_appels: number | null;
  llm_s: number | null;
  chargement_modele_s: number | null;
  erreur: Texte;
}

export interface SourcesResponse {
  nb_pages: number;
  derniere_collecte: Texte;
  pages: PageSource[];
  executions: ExecutionItem[];
}

export interface Critere {
  critere: Texte;
  statut: Texte;          // proposé par le LLM
  statut_retenu: Texte;   // après le contrôle des preuves
  preuve: Texte;
  justification: Texte;
}

export interface ResultatRapprochement {
  score_profil?: number | null;
  score_atouts?: number | null;
  experience?: { exigence?: Texte; annees_hors_stages?: number | null; annees_recherche?: number | null };
  criteres_profil?: Critere[];
  criteres_atouts?: Critere[];
  points_forts?: Texte[];
  ecarts?: Texte[];
  angle_candidature?: Texte;
  preparation?: { etape: Texte; conseil: Texte }[];
}

export interface RapprochementItem {
  id_poste: string;
  titre: Texte;
  score: number | null;
  niveau: Texte;
  resultat: ResultatRapprochement;
}

export interface RapprochementResponse {
  jour: Texte;
  modele: Texte;
  version_profil: Texte;
  genere_le: Texte;
  postes: RapprochementItem[];
}

// ─────────────────────────────────────────
// Fetch helpers
// ─────────────────────────────────────────

async function apiFetch<T>(path: string): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, { headers: { 'Content-Type': 'application/json' } });
  if (!res.ok) {
    const err = await res.text();
    throw new Error(`API error ${res.status}: ${err}`);
  }
  return res.json();
}

// ─────────────────────────────────────────
// API calls
// ─────────────────────────────────────────

export const fetchAgence402Entreprise = () => apiFetch<EntrepriseResponse>('/agence402/entreprise');

export const fetchAgence402Postes = (statut: 'ouvert' | 'retiré' | 'tous' = 'ouvert') =>
  apiFetch<PostesResponse>(`/agence402/postes?statut=${encodeURIComponent(statut)}`);

export const fetchAgence402Sources = () => apiFetch<SourcesResponse>('/agence402/sources');

// Route à accès privé : via le proxy /backend (cookie d'accès first-party)
export const fetchAgence402Rapprochement = () => request<RapprochementResponse>('/agence402/rapprochement');