'use client';

import { useCallback, useEffect, useState } from 'react';
import { createTopDecision, deleteTopDecision } from '@/lib/api';
import { TopDecisionType, TopOffreProche } from '@/types';

// Paramètres
const DELAI_MESSAGE_MS = 8000;

// Ce qu'il faut d'une offre pour décider (TopOffre du Top du jour, OffreEntreprise de l'onglet Entreprises)
export interface OffreDecidable {
  id_unique: string;
  titre: string;
}

export interface MessageDecision {
  texte: string;
  erreur?: boolean;
  lien?: { href: string; label: string };
  annulerId?: string;   // id_unique d'une décision « pas intéressé » ou « expirée » annulable
}

export interface DoublonsEnAttente {
  offre: OffreDecidable;
  doublons: TopOffreProche[];
}

interface OptionsDecision {
  confirmer?: boolean;
  utiliserJobOfferId?: number;
}

/**
 * Décisions « pas intéressé / expirée / intéressé » sur une offre de Top Offres, partagées par le Top du jour
 * et l'onglet Entreprises : appel du backend, doublon à trancher, message de résultat (avec Annuler ou lien
 * vers /jobs), offre en cours. `apres` recharge la vue appelante après une décision ou une annulation.
 */
export function useDecisionTop(apres: () => Promise<void> | void) {
  const [busyId, setBusyId] = useState<string | null>(null);
  const [doublons, setDoublons] = useState<DoublonsEnAttente | null>(null);
  const [message, setMessage] = useState<MessageDecision | null>(null);

  // Le message disparaît seul
  useEffect(() => {
    if (!message) return;
    const timer = setTimeout(() => setMessage(null), DELAI_MESSAGE_MS);
    return () => clearTimeout(timer);
  }, [message]);

  const decider = useCallback(async (
    offre: OffreDecidable,
    decision: TopDecisionType,
    options: OptionsDecision = {},
  ) => {
    setBusyId(offre.id_unique);
    try {
      const res = await createTopDecision({
        id_unique: offre.id_unique,
        decision,
        confirmer: options.confirmer,
        utiliser_job_offer_id: options.utiliserJobOfferId,
      });

      // Doublon : rien n'est créé, l'utilisateur choisit
      if (res.resultat === 'doublon_detecte') {
        setDoublons({ offre: { id_unique: offre.id_unique, titre: offre.titre }, doublons: res.doublons });
        return;
      }

      setDoublons(null);
      if (decision === 'pas_interesse' || decision === 'expire') {
        setMessage({
          texte: decision === 'expire' ? 'Offre marquée expirée.' : 'Offre écartée.',
          annulerId: offre.id_unique,
        });
      } else {
        setMessage({
          texte: options.utiliserJobOfferId
            ? 'Offre rattachée à une offre existante.'
            : 'Brouillon créé.',
          lien: res.job_offer_id
            ? { href: `/jobs/${res.job_offer_id}`, label: 'Ouvrir dans /jobs' }
            : undefined,
        });
      }
      await apres();
    } catch (e) {
      setDoublons(null);
      setMessage({ texte: e instanceof Error ? e.message : 'Erreur', erreur: true });
    } finally {
      setBusyId(null);
    }
  }, [apres]);

  const annuler = useCallback(async (idUnique: string) => {
    setMessage(null);
    try {
      await deleteTopDecision(idUnique);
      setMessage({ texte: "Décision annulée : l'offre revient dans la liste." });
      await apres();
    } catch (e) {
      setMessage({ texte: e instanceof Error ? e.message : 'Erreur', erreur: true });
    }
  }, [apres]);

  return {
    busyId,
    setBusyId,
    doublons,
    setDoublons,
    message,
    setMessage,
    decider,
    annuler,
  };
}
