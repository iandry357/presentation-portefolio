// POC KYC pseudonymisation : routes /kyc/* du backend (appel direct, comme les autres MVPs)
// et exemples pré-calculés servis en statique depuis public/kyc-pseudonymisation/exemples/.

const API_BASE = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';
export const EXEMPLES_BASE = '/kyc-pseudonymisation/exemples';
export const IMAGE_OCTETS_MAX = 10 * 1024 * 1024;              // = IMAGE_OCTETS_MAX du backend
export const TYPES_ACCEPTES = ['image/png', 'image/jpeg'];

// ─────────────────────────────────────────
// Types
// ─────────────────────────────────────────

export type Boite = [number, number, number, number];         // x0, y0, x1, y1 dans l'image d'origine

export interface Entite {
  pseudonyme: string;
  code: string;
  famille: string;
  score: number;
  source: string;
  boites: Boite[];
}

export interface ZoneControle {
  code: string;
  famille: string;
  score: number;
  boite: Boite;
}

export interface KycResultat {
  exemple?: string | null;
  largeur: number;
  hauteur: number;
  image_jpeg_base64?: string;                                   // absent des exemples statiques (image à part)
  entites: Entite[];
  controle: { alertes: number; zones: ZoneControle[] } | null;
  temps: Record<string, number>;
  versions: Record<string, string | number>;
}

export interface ExempleIndex {
  id: string;
  ecriture: 'manuscrit' | 'imprime';
  largeur: number;
  hauteur: number;
  entites: number;
  alertes: number | null;
  total_s: number | null;
}

export type EtatService = 'pret' | 'veille';

export class KycErreur extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

// ─────────────────────────────────────────
// Fetch helpers
// ─────────────────────────────────────────

async function lire<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let motif = res.statusText || 'Erreur';
    try {
      const corps = await res.json();
      if (typeof corps?.detail === 'string') motif = corps.detail;
    } catch {
      /* corps non JSON : motif par défaut */
    }
    throw new KycErreur(res.status, motif);
  }
  return res.json();
}

// ─────────────────────────────────────────
// Exemples statiques
// ─────────────────────────────────────────

export const urlOriginal = (id: string) => `${EXEMPLES_BASE}/${id}_original.jpg`;
export const urlPseudo = (id: string) => `${EXEMPLES_BASE}/${id}_pseudo.jpg`;

export async function chargerIndex(): Promise<ExempleIndex[]> {
  return lire<ExempleIndex[]>(await fetch(`${EXEMPLES_BASE}/index.json`));
}

export async function chargerExemple(id: string): Promise<KycResultat> {
  return lire<KycResultat>(await fetch(`${EXEMPLES_BASE}/${id}.json`));
}

// ─────────────────────────────────────────
// API backend
// ─────────────────────────────────────────

export async function fetchKycStatut(): Promise<EtatService> {
  const r = await lire<{ etat: EtatService }>(await fetch(`${API_BASE}/kyc/statut`));
  return r.etat;
}

export async function pseudonymiserExemple(id: string): Promise<KycResultat> {
  return lire<KycResultat>(
    await fetch(`${API_BASE}/kyc/exemples/${encodeURIComponent(id)}/pseudonymiser`, { method: 'POST' })
  );
}

export async function pseudonymiserFichier(fichier: File): Promise<KycResultat> {
  const form = new FormData();
  form.append('fichier', fichier);
  form.append('consentement', 'true');
  return lire<KycResultat>(await fetch(`${API_BASE}/kyc/pseudonymiser`, { method: 'POST', body: form }));
}
