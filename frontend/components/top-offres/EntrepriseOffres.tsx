'use client';

import { useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { ExternalLink } from 'lucide-react';
import { Badge } from '@/components/ui/badge';
import { getOffresEntreprise } from '@/lib/api';
import {
  LIBELLES_CATEGORIE,
  formatDateCourte,
  libelle,
  libelleSource,
  lienOffre,
} from '@/lib/topOffres';
import { cn } from '@/lib/utils';
import { OffreEntreprise } from '@/types';
import DoublonDialog from './DoublonDialog';
import { useDecisionTop } from './useDecisionTop';

const LIBELLES_LISTE: Record<string, string> = {
  a_lire: 'À lire',
  zone_grise: 'Zone grise',
  masque: 'Masquée',
};

const BOUTON = 'px-2.5 py-1 text-xs border rounded-lg text-gray-700 hover:bg-gray-50 transition-colors disabled:opacity-50';

interface EntrepriseOffresProps {
  entreprise: string;              // nom normalisé
  entrepriseNom: string | null;    // nom affiché (attribut data-entreprise lu par l'extension du pilote)
  jours: number;
}

// Offres scorées d'une entreprise, chargées au dépliage de sa ligne, avec les mêmes décisions qu'au Top du jour ;
// une offre décidée reste affichée avec son état
export default function EntrepriseOffres({ entreprise, entrepriseNom, jours }: EntrepriseOffresProps) {
  const [offres, setOffres] = useState<OffreEntreprise[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [version, setVersion] = useState(0);   // incrémentée après une décision : rechargement sans squelette

  useEffect(() => {
    let annule = false;
    getOffresEntreprise(entreprise, jours)
      .then(data => {
        if (!annule) setOffres(data.offres);
      })
      .catch(e => {
        if (!annule) setError(e instanceof Error ? e.message : 'Erreur de chargement');
      });
    return () => {
      annule = true;
    };
  }, [entreprise, jours, version]);

  const recharger = useCallback(() => setVersion(v => v + 1), []);
  const { busyId, doublons, setDoublons, message, decider, annuler } = useDecisionTop(recharger);
  const annulerId = message?.annulerId;

  if (error) return <p className="text-sm text-red-600">{error}</p>;
  if (!offres) return <div className="h-16 rounded bg-white animate-pulse" aria-busy="true" />;
  if (offres.length === 0) {
    return <p className="text-sm text-gray-500">Aucune offre scorée sur la période.</p>;
  }

  return (
    <div className="space-y-2">
      {/* Message de résultat d'une décision */}
      {message && (
        <div
          role="status"
          className={cn(
            'flex flex-wrap items-center gap-3 text-xs px-3 py-2 rounded-lg',
            message.erreur ? 'bg-red-50 text-red-700' : 'bg-green-50 text-green-700',
          )}
        >
          <span>{message.texte}</span>
          {message.lien && (
            <Link href={message.lien.href} className="font-medium underline">
              {message.lien.label}
            </Link>
          )}
          {annulerId && (
            <button onClick={() => annuler(annulerId)} className="font-medium underline">
              Annuler
            </button>
          )}
        </div>
      )}

      <ul className="divide-y">
        {offres.map(offre => {
          const lien = lienOffre(offre);
          const busy = busyId === offre.id_unique;
          const details = [
            offre.localisation_libelle,
            offre.type_contrat_libelle,
            offre.salaire_libelle,
            libelleSource(offre.source),
          ]
            .filter(Boolean)
            .join(' · ');
          return (
            <li key={offre.id_unique} className="py-2">
              {/* Bloc lu par l'extension du pilote (attributs data-*, badges posés dessous) */}
              <div
                data-id-unique={offre.id_unique}
                data-titre={offre.titre}
                data-entreprise={entrepriseNom ?? ''}
                data-source={offre.source ?? ''}
              >
                <div className="flex items-start gap-3">
                  <span className="w-8 shrink-0 text-right text-base font-semibold text-gray-900 tabular-nums">
                    {offre.score ?? '—'}
                  </span>

                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-medium text-gray-900 break-words">{offre.titre}</p>
                    {details && <p className="text-xs text-gray-500">{details}</p>}
                    {offre.raison && (
                      <p className="text-xs text-gray-500 italic line-clamp-1" title={offre.raison}>
                        « {offre.raison} »
                      </p>
                    )}
                  </div>

                  <div className="shrink-0 text-right space-y-1">
                    <div className="flex flex-wrap justify-end gap-1">
                      <Badge variant="outline" className="text-xs">
                        {libelle(LIBELLES_CATEGORIE, offre.categorie)}
                      </Badge>
                      <Badge variant={offre.liste === 'a_lire' ? 'default' : 'secondary'} className="text-xs">
                        {libelle(LIBELLES_LISTE, offre.liste)}
                      </Badge>
                    </div>
                    <p className="text-xs text-gray-500">
                      {formatDateCourte(offre.date_publication ?? offre.date_collecte)}
                    </p>
                    {lien ? (
                      <a
                        href={lien}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 text-xs text-blue-600 hover:underline"
                      >
                        <ExternalLink className="w-3.5 h-3.5" />
                        Voir l&apos;offre
                      </a>
                    ) : (
                      <span className="text-xs text-gray-400">Lien indisponible</span>
                    )}
                  </div>
                </div>

                {/* Décision : boutons tant qu'aucune n'est prise, sinon état de l'offre */}
                <div className="mt-1.5 flex flex-wrap items-center justify-end gap-2">
                  {offre.decision === null && (
                    <>
                      <button onClick={() => decider(offre, 'pas_interesse')} disabled={busy} className={BOUTON}>
                        Pas intéressé
                      </button>
                      <button onClick={() => decider(offre, 'expire')} disabled={busy} className={BOUTON}>
                        Expirée
                      </button>
                      <button
                        onClick={() => decider(offre, 'interesse')}
                        disabled={busy}
                        className="px-2.5 py-1 text-xs rounded-lg bg-blue-600 hover:bg-blue-700 text-white font-medium transition-colors disabled:opacity-50"
                      >
                        Intéressé
                      </button>
                    </>
                  )}
                  {offre.decision === 'interesse' && (
                    <>
                      <Badge className="text-xs">Intéressé</Badge>
                      {offre.job_offer_id !== null && (
                        <Link href={`/jobs/${offre.job_offer_id}`} className="text-xs text-blue-600 hover:underline">
                          Ouvrir dans /jobs
                        </Link>
                      )}
                    </>
                  )}
                  {(offre.decision === 'pas_interesse' || offre.decision === 'expire') && (
                    <>
                      <Badge variant="secondary" className="text-xs">
                        {offre.decision === 'expire' ? 'Expirée' : 'Écartée'}
                      </Badge>
                      <button
                        onClick={() => annuler(offre.id_unique)}
                        className="text-xs text-gray-600 underline hover:text-gray-900"
                      >
                        Annuler
                      </button>
                    </>
                  )}
                </div>
              </div>
            </li>
          );
        })}
      </ul>

      {/* Doublon détecté : choix de l'utilisateur */}
      {doublons && (
        <DoublonDialog
          offre={doublons.offre}
          doublons={doublons.doublons}
          busy={busyId === doublons.offre.id_unique}
          onCreerQuandMeme={() => decider(doublons.offre, 'interesse', { confirmer: true })}
          onUtiliser={jobOfferId => decider(doublons.offre, 'interesse', { utiliserJobOfferId: jobOfferId })}
          onAnnuler={() => setDoublons(null)}
        />
      )}
    </div>
  );
}
