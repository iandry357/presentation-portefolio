'use client';

import { useEffect, useState } from 'react';
import ResultatPanel from '@/components/kyc-pseudonymisation/ResultatPanel';
import {
  chargerExemple, chargerIndex, ExempleIndex, KycResultat, urlOriginal, urlPseudo,
} from '@/lib/kycApi';

// Exemple ouvert à l'arrivée (repli sur le premier de l'index s'il n'y figure pas)
const EXEMPLE_DEFAUT = 'fr_val_3';

// Légendes des cas limites (backlog 82)
export const LEGENDES: Record<string, string> = {
  fr_val_19:
    'Cas limite, gardé volontairement : deux noms manuscrits restent lisibles après pseudonymisation, '
    + 'et le bandeau publicitaire en bas de page est masqué à tort (sur-masquage).',
};

const ECRITURE_LIBELLES = { manuscrit: 'Manuscrit', imprime: 'Imprimé' } as const;

export default function ExemplesView() {
  const [index, setIndex]       = useState<ExempleIndex[]>([]);
  const [choisi, setChoisi]     = useState<string | null>(null);
  const [resultat, setResultat] = useState<KycResultat | null>(null);
  const [erreur, setErreur]     = useState<string | null>(null);

  useEffect(() => {
    chargerIndex()
      .then(i => {
        setIndex(i);
        if (i.length) setChoisi(i.some(e => e.id === EXEMPLE_DEFAUT) ? EXEMPLE_DEFAUT : i[0].id);
      })
      .catch(() => setErreur('Exemples indisponibles'));
  }, []);

  useEffect(() => {
    if (!choisi) return;
    setResultat(null);
    chargerExemple(choisi)
      .then(setResultat)
      .catch(() => setErreur(`Exemple ${choisi} indisponible`));
  }, [choisi]);

  return (
    <div className="space-y-4">
      <div className="bg-white border rounded-lg p-4">
        <h3 className="font-semibold text-gray-900 mb-1">Exemples pré-calculés</h3>
        <p className="text-sm text-gray-500">
          Huit formulaires du jeu public XFUND (français, données fictives), traités par le service de pseudonymisation
          (mêmes modèles et même code que le test en direct). Les résultats sont affichés sans appel au serveur ;
          l&apos;onglet « Test en direct » relance le même traitement.
        </p>
      </div>

      <div className="bg-white border rounded-lg p-4">
        <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-3">
          Formulaires — cliquez pour afficher
        </p>
        {/* Mobile : bande qui défile ; à partir de sm : grille de 8 */}
        <div className="flex gap-2 overflow-x-auto pb-1 sm:grid sm:grid-cols-8 sm:overflow-visible sm:pb-0">
          {index.map(e => (
            <button
              key={e.id}
              onClick={() => setChoisi(e.id)}
              className={`shrink-0 w-24 sm:w-auto border-2 rounded-lg overflow-hidden transition-colors text-left ${
                choisi === e.id ? 'border-blue-500' : 'border-transparent hover:border-blue-300'
              }`}
            >
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={urlOriginal(e.id)} alt={e.id} loading="lazy" className="w-full h-20 object-cover object-top bg-gray-100" />
              <p className="text-[11px] text-gray-500 px-1.5 py-1 truncate">
                {ECRITURE_LIBELLES[e.ecriture] ?? e.ecriture}
                {e.alertes ? ` · ${e.alertes} ⚠` : ''}
              </p>
            </button>
          ))}
        </div>
      </div>

      {erreur && <div className="text-red-500 text-sm p-4 border border-red-200 rounded-lg">{erreur}</div>}

      {choisi && !resultat && !erreur && (
        <div className="flex items-center justify-center h-48 text-gray-400 animate-pulse">Chargement…</div>
      )}

      {choisi && resultat && (
        <ResultatPanel
          resultat={resultat}
          originalSrc={urlOriginal(choisi)}
          pseudoSrc={urlPseudo(choisi)}
          legende={LEGENDES[choisi]}
        />
      )}
    </div>
  );
}
