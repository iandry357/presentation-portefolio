'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { Lock } from 'lucide-react';
import { useAccess } from '@/components/AccessProvider';
import {
  VueEnsembleView, OffresView, ActiviteView, PostesView, RapprochementView, SourcesView,
  Chargement, Erreur, formatDate,
} from '@/components/agence402/Agence402Views';
import {
  fetchAgence402Entreprise, fetchAgence402Postes, EntrepriseResponse, PostesResponse,
} from '@/lib/agence402Api';

type Vue = 'ensemble' | 'offres' | 'activite' | 'postes' | 'rapprochement' | 'sources';

const VUES: { id: Vue; label: string; prive?: boolean }[] = [
  { id: 'ensemble', label: "Vue d'ensemble" },
  { id: 'offres', label: 'Offres' },
  { id: 'activite', label: 'Activité' },
  { id: 'postes', label: 'Postes ouverts' },
  { id: 'rapprochement', label: 'Rapprochement', prive: true },
  { id: 'sources', label: 'Sources' },
];

function Tuile({ valeur, libelle }: { valeur: string; libelle: string }) {
  return (
    <div className="border rounded-lg p-4 bg-white">
      <p className="text-2xl font-bold text-gray-900">{valeur}</p>
      <p className="text-xs text-gray-500">{libelle}</p>
    </div>
  );
}

function messageErreur(e: unknown): string {
  return e instanceof Error ? e.message : 'Erreur inconnue';
}

export default function Agence402Page() {
  const { state, unlocked } = useAccess();
  const [vue, setVue] = useState<Vue>('ensemble');
  const [entreprise, setEntreprise] = useState<EntrepriseResponse | null>(null);
  const [erreurEntreprise, setErreurEntreprise] = useState<string | null>(null);
  const [postes, setPostes] = useState<PostesResponse | null>(null);
  const [erreurPostes, setErreurPostes] = useState<string | null>(null);

  const verrouille = !!VUES.find(v => v.id === vue)?.prive && !unlocked;

  useEffect(() => {
    fetchAgence402Entreprise().then(setEntreprise).catch(e => setErreurEntreprise(messageErreur(e)));
    fetchAgence402Postes().then(setPostes).catch(e => setErreurPostes(messageErreur(e)));
  }, []);

  const fiche = entreprise?.fiche;
  const nombre = (n?: number) => (n === undefined ? '—' : n.toLocaleString('fr-FR'));

  // Vues qui ont besoin de la fiche (et des postes) chargées par la page
  const avecFiche = (rendu: (e: EntrepriseResponse) => React.ReactNode) =>
    erreurEntreprise ? <Erreur message={erreurEntreprise} /> : entreprise ? rendu(entreprise) : <Chargement />;

  return (
    <div className="container mx-auto px-4 py-8 overflow-hidden">
      {/* Breadcrumb */}
      <div className="flex items-center gap-2 text-sm text-gray-500 mb-6">
        <Link href="/realisations" className="hover:text-gray-700 transition-colors">
          Réalisations
        </Link>
        <span>/</span>
        <span className="text-gray-900 font-medium">Agence 402</span>
      </div>

      {/* Titre */}
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-gray-900 mb-1">Agence 402 — activité, offres et postes ouverts</h1>
        <p className="text-sm text-gray-500">
          {fiche?.identite?.accroche ?? 'Vue tirée du site agence402.com'}
          {entreprise?.jour && <> · collecte du {formatDate(entreprise.jour)}</>}
        </p>
      </div>

      {/* Tuiles */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
        <Tuile valeur={nombre(fiche?.offres?.length)} libelle="offres" />
        <Tuile valeur={nombre(fiche?.secteurs?.liste?.length)} libelle="secteurs" />
        <Tuile valeur={nombre(fiche?.cas_clients?.length)} libelle="cas clients" />
        <Tuile valeur={nombre(postes?.total)} libelle="postes ouverts" />
      </div>

      {/* Onglets */}
      <div className="flex flex-wrap gap-2 mb-6 border-b">
        {VUES.map(v => (
          <button
            key={v.id}
            onClick={() => setVue(v.id)}
            className={`inline-flex items-center gap-1.5 px-4 py-2 text-sm -mb-px border-b-2 transition-colors ${
              vue === v.id
                ? 'border-blue-600 text-blue-700 font-medium'
                : 'border-transparent text-gray-500 hover:text-gray-700'
            }`}
          >
            {v.label}
            {v.prive && !unlocked && <Lock className="w-3.5 h-3.5" />}
          </button>
        ))}
      </div>

      {/* Rien n'est monté tant que l'état d'accès n'est pas connu : évite des appels voués au 403 */}
      {state === 'loading' && <div className="min-h-[40vh]" aria-busy="true" />}

      {state !== 'loading' && verrouille && (
        <div className="px-4 py-16 text-center">
          <Lock className="w-8 h-8 mx-auto mb-3 text-gray-400" />
          <h2 className="text-lg font-semibold text-gray-900">Zone privée</h2>
          <p className="mt-1 text-sm text-gray-500">Utilisez le bouton « Déverrouiller » en haut de la page.</p>
        </div>
      )}

      {state !== 'loading' && !verrouille && (
        <>
          {vue === 'ensemble' && avecFiche(e => <VueEnsembleView entreprise={e} />)}
          {vue === 'offres' && avecFiche(e => <OffresView entreprise={e} />)}
          {vue === 'activite' && avecFiche(e => <ActiviteView entreprise={e} />)}
          {vue === 'postes' && avecFiche(e =>
            erreurPostes ? <Erreur message={erreurPostes} />
              : postes ? <PostesView entreprise={e} postes={postes} /> : <Chargement />,
          )}
          {vue === 'rapprochement' && <RapprochementView />}
          {vue === 'sources' && avecFiche(e => <SourcesView entreprise={e} />)}
        </>
      )}

      {/* Méthode */}
      <div className="mt-10 border rounded-lg p-4 bg-gray-50 text-xs text-gray-500 space-y-1">
        <p className="font-semibold text-gray-600">Méthode et limites</p>
        <p>Collecte : pages françaises listées par le sitemap d&apos;agence402.com, chaque adresse contrôlée par le robots.txt ; seul le contenu principal de chaque page est gardé.</p>
        <p>Fiche entreprise : extraite par un LLM local (Ollama), un appel par groupe de pages ; chaque valeur doit se retrouver mot pour mot dans la page source, sinon elle est retirée. Seul le résumé d&apos;activité est rédigé par le LLM.</p>
        <p>Postes : lus par règles sur le gabarit des pages d&apos;offres, sans LLM.</p>
        <p>Rapprochement (accès privé) : un LLM local évalue chaque critère de l&apos;offre face à mon profil et cite une preuve, contrôlée ensuite ; le score est calculé par règle, pas par le LLM.</p>
        <p>Les personnes ne sont pas présentées sur cette page.</p>
      </div>
    </div>
  );
}