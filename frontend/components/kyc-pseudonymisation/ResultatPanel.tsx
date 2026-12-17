'use client';

import { useState } from 'react';
import type { Boite, KycResultat } from '@/lib/kycApi';

// ─── Couleurs par famille d'entité ──────────────────────────────
const FAMILLE_COULEURS: Record<string, string> = {
  nom:         '#f59e0b', // amber
  adresse:     '#8b5cf6', // purple
  contact:     '#3b82f6', // blue
  date:        '#10b981', // green
  identifiant: '#ef4444', // red
};
const COULEUR_DEFAUT = '#6b7280';
const COULEUR_ALERTE = '#dc2626';

const TEMPS_LIBELLES: Record<string, string> = {
  ocr_s: 'OCR',
  detection_s: 'Détection',
  rendu_s: 'Rendu',
  controle_s: 'Contrôle',
  total_s: 'Total',
};

const couleur = (famille: string) => FAMILLE_COULEURS[famille] ?? COULEUR_DEFAUT;

function sources(source: string): string[] {
  return source.split('+').map(s => (s.startsWith('gliner') ? 'GLiNER2' : s.replace(/^regle:/, 'règle ')));
}

interface Cadre {
  boite: Boite;
  couleur: string;
  pointille?: boolean;
}

function ImageAnnotee({ src, alt, largeur, hauteur, cadres }: {
  src: string; alt: string; largeur: number; hauteur: number; cadres: Cadre[];
}) {
  const trait = Math.max(2, Math.round(largeur / 400));        // ≈ 6 px pour 2 480 px de large
  return (
    <div className="relative w-full">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={src} alt={alt} className="w-full h-auto rounded border bg-gray-50" />
      {cadres.length > 0 && (
        <svg className="absolute inset-0 w-full h-full pointer-events-none"
             viewBox={`0 0 ${largeur} ${hauteur}`} preserveAspectRatio="none">
          {cadres.map(({ boite: [x0, y0, x1, y1], couleur: c, pointille }, i) => (
            <rect key={i} x={x0} y={y0} width={x1 - x0} height={y1 - y0} fill="none" stroke={c}
                  strokeWidth={trait} strokeDasharray={pointille ? `${trait * 3} ${trait * 2}` : undefined} />
          ))}
        </svg>
      )}
    </div>
  );
}

interface Props {
  resultat: KycResultat;
  originalSrc: string;
  pseudoSrc: string;
  legende?: React.ReactNode;
}

export default function ResultatPanel({ resultat, originalSrc, pseudoSrc, legende }: Props) {
  const [voirEntites, setVoirEntites] = useState(true);
  const [voirAlertes, setVoirAlertes] = useState(true);
  const [face, setFace] = useState<'original' | 'pseudo'>('pseudo');      // sous lg : une image à la fois
  const { largeur, hauteur, entites, controle, temps } = resultat;
  const alertes = controle?.zones ?? [];
  const familles = [...new Set(entites.map(e => e.famille))];

  const cadresEntites: Cadre[] = voirEntites
    ? entites.flatMap(e => e.boites.map(b => ({ boite: b, couleur: couleur(e.famille) })))
    : [];
  const cadresAlertes: Cadre[] = voirAlertes
    ? alertes.map(z => ({ boite: z.boite, couleur: COULEUR_ALERTE, pointille: true }))
    : [];

  return (
    <div className="space-y-4">
      {legende && (
        <div className="border border-amber-200 bg-amber-50 rounded-lg p-3 text-sm text-amber-800">{legende}</div>
      )}

      {/* Chiffres clés */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
        <div className="border rounded-lg bg-white p-3">
          <p className="text-xs text-gray-500">Entités masquées</p>
          <p className="text-lg font-semibold text-gray-900">{entites.length}</p>
        </div>
        <div className="border rounded-lg bg-white p-3">
          <p className="text-xs text-gray-500">Alertes du contrôle</p>
          <p className={`text-lg font-semibold ${alertes.length ? 'text-red-600' : 'text-gray-900'}`}>
            {controle ? controle.alertes : '—'}
          </p>
        </div>
        <div className="border rounded-lg bg-white p-3">
          <p className="text-xs text-gray-500">Temps total</p>
          <p className="text-lg font-semibold text-gray-900">
            {temps.total_s != null ? `${temps.total_s.toFixed(1)} s` : '—'}
          </p>
        </div>
        <div className="border rounded-lg bg-white p-3">
          <p className="text-xs text-gray-500">Image d&apos;origine</p>
          <p className="text-lg font-semibold text-gray-900">{largeur} × {hauteur}</p>
        </div>
      </div>

      {/* Avant / après */}
      <div className="border rounded-lg bg-white p-3 space-y-3">
        <div className="flex flex-wrap items-center gap-4 text-sm text-gray-600">
          <label className="flex items-center gap-2 cursor-pointer">
            <input type="checkbox" checked={voirEntites} onChange={e => setVoirEntites(e.target.checked)} />
            Boîtes des entités (original)
          </label>
          <label className="flex items-center gap-2 cursor-pointer">
            <input type="checkbox" checked={voirAlertes} onChange={e => setVoirAlertes(e.target.checked)} />
            Alertes du contrôle (pseudonymisé)
          </label>
        </div>
        {/* Sous lg : bascule entre les deux images ; à partir de lg : côte à côte */}
        <div className="flex lg:hidden rounded-lg border overflow-hidden text-sm font-medium">
          {([['original', 'Original'], ['pseudo', 'Pseudonymisé']] as const).map(([id, libelle]) => (
            <button
              key={id}
              onClick={() => setFace(id)}
              className={`flex-1 px-3 py-1.5 transition-colors ${
                face === id ? 'bg-blue-600 text-white' : 'bg-white text-gray-600 hover:bg-gray-50'
              }`}
            >
              {libelle}
            </button>
          ))}
        </div>
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
          <div className={`${face === 'original' ? 'block' : 'hidden'} lg:block`}>
            <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-1">Original</p>
            <ImageAnnotee src={originalSrc} alt="Formulaire d'origine" largeur={largeur} hauteur={hauteur}
                          cadres={cadresEntites} />
          </div>
          <div className={`${face === 'pseudo' ? 'block' : 'hidden'} lg:block`}>
            <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-1">Pseudonymisé</p>
            <ImageAnnotee src={pseudoSrc} alt="Formulaire pseudonymisé" largeur={largeur} hauteur={hauteur}
                          cadres={cadresAlertes} />
          </div>
        </div>
        <div className="flex flex-wrap gap-3 text-xs text-gray-600">
          {familles.map(f => (
            <span key={f} className="flex items-center gap-1.5">
              <span className="w-3 h-3 rounded-sm inline-block" style={{ background: couleur(f) }} />
              {f}
            </span>
          ))}
          {alertes.length > 0 && (
            <span className="flex items-center gap-1.5">
              <span className="w-3 h-3 rounded-sm inline-block border-2 border-dashed" style={{ borderColor: COULEUR_ALERTE }} />
              alerte : texte relu sous ou à côté d&apos;un aplat, fuite possible
            </span>
          )}
        </div>
      </div>

      {/* Entités */}
      <div className="border rounded-lg bg-white overflow-hidden">
        <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide px-3 py-2 border-b">
          Entités, dans l&apos;ordre de lecture (aucune valeur en clair)
        </p>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-gray-50 text-xs text-gray-500">
              <tr>
                <th className="text-left px-3 py-2 font-medium">Pseudonyme</th>
                <th className="text-left px-3 py-2 font-medium">Famille</th>
                <th className="text-left px-3 py-2 font-medium">Détecté par</th>
                <th className="text-right px-3 py-2 font-medium">Score</th>
              </tr>
            </thead>
            <tbody>
              {entites.map((e, i) => (
                <tr key={i} className="border-t">
                  <td className="px-3 py-1.5 font-mono text-xs text-gray-900">[{e.pseudonyme}]</td>
                  <td className="px-3 py-1.5">
                    <span className="flex items-center gap-1.5 text-gray-600">
                      <span className="w-2.5 h-2.5 rounded-sm inline-block" style={{ background: couleur(e.famille) }} />
                      {e.famille}
                    </span>
                  </td>
                  <td className="px-3 py-1.5">
                    <div className="flex flex-wrap gap-1">
                      {sources(e.source).map(s => (
                        <span key={s} className="px-1.5 py-0.5 rounded bg-gray-100 text-gray-600 text-[11px]">{s}</span>
                      ))}
                    </div>
                  </td>
                  <td className="px-3 py-1.5 text-right tabular-nums text-gray-600">{e.score.toFixed(2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Temps par étape */}
      <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-gray-500">
        {Object.entries(temps).map(([cle, s]) => (
          <span key={cle}>{TEMPS_LIBELLES[cle] ?? cle} : {s.toFixed(1)} s</span>
        ))}
      </div>
    </div>
  );
}
