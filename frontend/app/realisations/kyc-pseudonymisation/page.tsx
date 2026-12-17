'use client';

import { useState } from 'react';
import Link from 'next/link';
import KycSidebar, { KycView } from '@/components/kyc-pseudonymisation/KycSidebar';
import ExemplesView from '@/components/kyc-pseudonymisation/ExemplesView';
import DirectView from '@/components/kyc-pseudonymisation/DirectView';
import MethodeView from '@/components/kyc-pseudonymisation/MethodeView';

const INDICATEURS: { libelle: string; valeur: string }[] = [
  { libelle: 'Fuite relue (val)',     valeur: '3,4 %' },
  { libelle: 'Temps par page (CPU)',  valeur: '≈ 6 s' },
  { libelle: 'Entraînement',          valeur: 'aucun' },
  { libelle: 'Document conservé',     valeur: 'aucun' },
];

export default function KycPseudonymisationPage() {
  const [activeView, setActiveView] = useState<KycView>('exemples');

  return (
    <div className="container mx-auto px-4 py-8 overflow-hidden">
      {/* Breadcrumb */}
      <div className="flex items-center gap-2 text-sm text-gray-500 mb-6">
        <Link href="/realisations" className="hover:text-gray-700 transition-colors">
          Réalisations
        </Link>
        <span>/</span>
        <span className="text-gray-900 font-medium">KYC pseudonymisation</span>
      </div>

      {/* Titre */}
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-gray-900 mb-1">KYC — pseudonymisation de formulaires scannés</h1>
        <p className="text-sm text-gray-500">
          POC · OCR local · NER zero-shot GLiNER2 + règles · pseudonymes cohérents · contrôle des fuites
        </p>
      </div>

      {/* Indicateurs */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-6">
        {INDICATEURS.map(i => (
          <div key={i.libelle} className="border rounded-lg bg-white p-3">
            <p className="text-xs text-gray-500">{i.libelle}</p>
            <p className="text-lg font-semibold text-gray-900">{i.valeur}</p>
          </div>
        ))}
      </div>

      {/* Layout 2 colonnes */}
      <div className="flex flex-col md:flex-row gap-6 items-start">
        <KycSidebar activeView={activeView} onViewChange={setActiveView} />

        {/* w-full : en colonne (mobile), items-start ne doit pas laisser la zone s'élargir à son contenu */}
        <div className="flex-1 min-w-0 w-full md:w-auto">
          {activeView === 'exemples' && <ExemplesView />}
          {activeView === 'direct'   && <DirectView />}
          {activeView === 'methode'  && <MethodeView />}
        </div>
      </div>
    </div>
  );
}
