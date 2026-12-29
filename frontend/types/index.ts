export interface Message {
  role: 'user' | 'assistant';
  content: string;
  sources?: Source[];
  timestamp: number;
}

export interface Source {
  type: 'experience' | 'project' | 'formation';
  id: number;
  title: string;
  score: number;
}

export interface ChatResponse {
  query_id: string;
  response: string;
  sources: Source[];
  tokens_used: number;
  cost: number;
  provider_used: string;
  questions_count: number;
  questions_remaining: number;
}

export interface Session {
  sessionId: string;
  createdAt: number;
  questionsCount: number;
  lastQuestionAt: number;
}

// ============================================================================
// Jobs — Types France Travail
// ============================================================================

export type JobStatus = 'nouveau' | 'existant' | 'ferme' | 'consulte' | 'postule' | 'enregistre' | 'manuel' | 'brouillon';
export interface JobOfferSummary {
  id: number;
  ft_id: string | null;
  source_offer: string | null;
  title: string;
  description: string | null;
  company_name: string | null;
  location_label: string | null;
  contract_type: string | null;
  contract_label: string | null;
  work_time: string | null;
  salary_label: string | null;
  experience_label: string | null;
  sector_label: string | null;
  offer_url: string | null;
  ft_published_at: string | null;
  // Champs privés : absents de la réponse si l'accès est verrouillé
  status?: JobStatus;
  applied_at?: string | null;
  has_enriched?: boolean;   // absent = faux
  notes?: string | null;
}

export interface JobOfferDetail extends JobOfferSummary {
  // description: string | null;
  rome_code: string | null;
  location_postal_code: string | null;
  location_lat: number | null;
  location_lng: number | null;
  company_description: string | null;
  company_url: string | null;
  company_profile_id?: number | null;   // privé
  source_offer: string | null;
  naf_code: string | null;
  raw_data?: Record<string, unknown>;   // privé : absent en mode public
  created_at: string;
  updated_at: string;
}

export interface JobEnriched {
  id: number;
  job_offer_id: number;
  parsed_data: Record<string, unknown> | null;
  analysis: Record<string, unknown> | null;
  summary: string | null;
  recalcul_count: number;
  recalcul_remaining: number;
  recalcul_history: Array<{ instruction: string; recalcul_at: string }> | null;
  created_at: string;
  updated_at: string;
}

export interface JobListResponse {
  total: number;
  items: JobOfferSummary[];
}

export interface JobFilters {
  contract_type?: string;
  status?: string;
  hide_consulted: boolean;
  postal_code?: string;
  max_days_old?: number;
  page: number;
  page_size: number;
  email_sources?: string[];
}

export interface ExternalJobOfferCreate {
  title: string;
  description: string;
  company_name: string;
  company_description: string;
  location_label: string;
  source_offer?: string;
  offer_url?: string;
  contract_type?: string;
  experience_label?: string;
  work_time?: string;
  salary_label?: string;
  sector_label?: string;
  trigger_enrichment: boolean;
  published_at: string;
}

// ============================================================================
// Company Profiles
// ============================================================================

export type CompanyLayerStatus = 'pending' | 'done' | 'failed';

export interface CompanyProfileSummary {
  id: number;
  name: string;
  memo: string | null;
  discovery_status: CompanyLayerStatus;
  legal_status: CompanyLayerStatus;
  actualites_status: CompanyLayerStatus;
  memo_status: CompanyLayerStatus;
  recalcul_count: number;
  actualites_updated_at: string | null;
  created_at: string;
}

export interface CompanyProfile extends CompanyProfileSummary {
  name_input: string;
  discovery: Record<string, unknown> | null;
  legal_data: Record<string, unknown> | null;
  actualites: Record<string, unknown> | null;
  recalcul_history: Array<{ instruction: string; recalcul_at: string }> | null;
  updated_at: string;
}

// ============================================================================
// CV CRUD - Skills
// ============================================================================

export interface Skill {
  id: number;
  name: string;
  category: string | null;
  proficiency_level: string | null;
}

// ============================================================================
// CV CRUD - Projects
// ============================================================================

export interface Project {
  id: number;
  experience_id: number;
  name: string;
  project_type: string;
  description: string;
  objective: string;
  problem: string;
  solution: string;
  results: string;
  impact: string;
  stack: string;
  collaborators: string | null;
  start_date: string | null;
  end_date: string | null;
  duration_months: number | null;
  embedding_status: 'done' | 'pending' | 'failed';
  created_at: string;
  updated_at: string;
}

export interface ProjectFormData {
  id?: number;
  name: string;
  project_type: string;
  description: string;
  objective: string;
  problem: string;
  solution: string;
  results: string;
  impact: string;
  stack: string;
  collaborators?: string;
  start_date?: string;
  end_date?: string;
  duration_months?: number;
}

// ============================================================================
// CV CRUD - Experiences
// ============================================================================

export interface Experience {
  id: number;
  company: string;
  role: string;
  mission_type: string;
  location: string;
  start_date: string;
  end_date: string | null;
  duration_months: number | null;
  context: string;
  is_stage: boolean;
  embedding_status: 'done' | 'pending' | 'failed';
  projects: Project[];
  skills: Skill[];
  created_at: string;
  updated_at: string;
}

export interface ExperienceListItem {
  id: number;
  company: string;
  role: string;
  start_date: string;
  end_date: string | null;
  location: string;
  is_stage: boolean;
  embedding_status: 'done' | 'pending' | 'failed';
  project_count: number;
}

export interface ExperienceFormData {
  company: string;
  role: string;
  mission_type: string;
  location: string;
  start_date: string;
  end_date?: string;
  duration_months?: number;
  context: string;
  is_stage: boolean;
  projects: ProjectFormData[];
  skill_ids: number[];
}

// ============================================================================
// Feedback Types
// ============================================================================

export interface FeedbackAnswer {
  question_key: string;
  comment?: string;
}

export interface FeedbackCreate {
  session_id: string;
  page_route: string;
  page_type: string;
  rating: number;
  job_offer_id?: number;
  company_profile_id?: number;
  answers: FeedbackAnswer[];
}

export interface FeedbackCreateResponse {
  id: number;
  message: string;
}


// ============================================================================
// Explore — Marché BigQuery
// ============================================================================

export interface ExploreOffer {
  id_unique: string;
  source: string;
  titre: string;
  entreprise_nom: string | null;
  localisation_libelle: string | null;
  type_contrat: string | null;
  type_contrat_libelle: string | null;
  experience_libelle: string | null;
  salaire_libelle: string | null;
  salaire_min: number | null;
  salaire_max: number | null;
  salaire_present: boolean;
  code_rome: string | null;
  libelle_rome: string | null;
  url_offre: string | null;
  date_publication: string | null;
  date_collecte: string | null;
  recherche_mot_cle: string | null;
}

export interface ExploreResponse {
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  offers: ExploreOffer[];
}

export interface FilterOptions {
  sources: string[];
  types_contrat: string[];
  regions: string[];
  entreprise_nom: string[];
  recherche_mot_cle: string[];
}

// ============================================================================
// Accès privé / public
// ============================================================================

export interface AccessStatus {
  unlocked: boolean;
  expires_in_seconds: number | null;
}

export type UnlockResult =
  | { ok: true; status: AccessStatus }
  | {
      ok: false;
      reason: 'invalid' | 'blocked' | 'error';
      message: string;
      retryAfterSeconds?: number;
    };



// ============================================================================
// Top Offres
// ============================================================================

export type TopListe = 'a_lire' | 'zone_grise' | 'masque';

export type TopTri = 'pertinence' | 'recent';

// Types qu'on peut choisir pour corriger l'automatique (`non_identifie` n'est qu'un défaut)
export type TypeEntrepriseCorrigeable =
  | 'esn'
  | 'conseil'
  | 'esn_conseil'
  | 'cabinet_recrutement'
  | 'client_final';

export interface TopOffre {
  id_unique: string;
  source: string | null;
  titre: string;
  entreprise_nom: string | null;
  entreprise_normalise: string | null;
  localisation_libelle: string | null;
  type_contrat_libelle: string | null;
  salaire_libelle: string | null;
  url_offre: string | null;
  date_publication: string | null;
  date_collecte: string | null;
  score: number | null;
  categorie: string | null;
  raison: string | null;
  alertes: string[];
  similarite: number | null;
  liste: TopListe;
  motif_masque: string | null;          // filtre dur ou score_bas ; null hors masque
  secteur: string | null;
  type_entreprise: string;              // correction de l'utilisateur, sinon type automatique
  type_entreprise_corrige: boolean;
  entreprise_exclue: boolean;
}

export interface TopResponse {
  jours: number;
  liste: TopListe;
  page: number;                         // page servie (ramenée à la dernière si la demande la dépasse)
  nb_pages: number;
  taille: number;                       // offres par page
  total: number;                        // offres de la liste après filtres, avant découpe
  offres: TopOffre[];
  compteurs: Record<TopListe, number>;
}

export interface TopStatLigne {
  jour: string;
  dimension: string;
  valeur: string | null;
  nb_offres: number;
}

export interface TopStatsResponse {
  jours: number;
  lignes: TopStatLigne[];
  cibles: Record<string, string>;       // cible_id -> intitulé (vide si indisponible)
}

export type TopDecisionType = 'pas_interesse' | 'interesse' | 'expire';

export interface TopOffreProche {
  job_offer_id: number;
  title: string;
  company_name: string | null;
  status: string;
  critere: 'ft_id' | 'titre_entreprise';
}

export interface TopDecisionResponse {
  resultat: 'decision_enregistree' | 'doublon_detecte';
  decision: string | null;
  job_offer_id: number | null;
  doublons: TopOffreProche[];
}

export interface TopTypeEntreprise {
  nom_normalise: string;
  type_entreprise: string;
  commentaire: string | null;
  updated_at: string | null;
}

// ============================================================================
// Top Offres — Entreprises (agrégat des offres scorées)
// ============================================================================

export type TriEntreprises =
  | 'nom'
  | 'secteur'
  | 'type'
  | 'offres'
  | 'coeur'
  | 'adjacent'
  | 'hors_cible'
  | 'a_lire'
  | 'score_max'
  | 'derniere_offre';

export type OrdreTri = 'asc' | 'desc';

export interface EntrepriseStat {
  entreprise_normalise: string;
  entreprise_nom: string | null;
  secteur: string | null;
  naf_libelle: string | null;
  type_entreprise: string;              // correction de l'utilisateur, sinon type automatique
  type_entreprise_corrige: boolean;
  entreprise_exclue: boolean;
  nb_offres: number;
  nb_coeur: number;
  nb_adjacent: number;
  nb_hors_cible: number;
  nb_a_lire: number;
  nb_zone_grise: number;
  score_max: number | null;
  score_moyen: number | null;
  derniere_offre: string | null;
}

export interface EntreprisesResponse {
  jours: number;
  total: number;                        // entreprises correspondant aux filtres, avant la limite
  entreprises: EntrepriseStat[];
  secteurs: string[];                   // suggestions du filtre secteur
}

export interface OffreEntreprise {
  id_unique: string;
  source: string | null;
  titre: string;
  localisation_libelle: string | null;
  type_contrat_libelle: string | null;
  salaire_libelle: string | null;
  url_offre: string | null;
  date_publication: string | null;
  date_collecte: string | null;
  score: number | null;
  categorie: string | null;
  liste: string;                        // a_lire, zone_grise ou masque
  raison: string | null;
  decision: TopDecisionType | null;     // décision de l'utilisateur (TopOffreDecision) ; null sans décision
  job_offer_id: number | null;          // brouillon ou offre de /jobs liée à « intéressé »
}

export interface OffresEntrepriseResponse {
  entreprise_normalise: string;
  jours: number;
  offres: OffreEntreprise[];
}
