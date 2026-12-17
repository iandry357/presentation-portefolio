'use client';

import { useEffect, useRef, useState } from 'react';
import ResultatPanel from '@/components/kyc-pseudonymisation/ResultatPanel';
import { LEGENDES } from '@/components/kyc-pseudonymisation/ExemplesView';
import {
  chargerIndex, EtatService, ExempleIndex, fetchKycStatut, IMAGE_OCTETS_MAX, KycErreur, KycResultat,
  pseudonymiserExemple, pseudonymiserFichier, TYPES_ACCEPTES, urlOriginal,
} from '@/lib/kycApi';

type Demande = { type: 'exemple'; id: string } | { type: 'fichier'; fichier: File };

interface Erreur {
  status: number | null;
  message: string;
}

const LIMITE_TEXTE = '5 traitements par 15 minutes et par visiteur';

export default function DirectView() {
  const [etat, setEtat]               = useState<EtatService | null>(null);
  const [index, setIndex]             = useState<ExempleIndex[]>([]);
  const [exemple, setExemple]         = useState<string>('');
  const [fichier, setFichier]         = useState<File | null>(null);
  const [consentement, setConsentement] = useState(false);
  const [enCours, setEnCours]         = useState(false);
  const [erreur, setErreur]           = useState<Erreur | null>(null);
  const [derniere, setDerniere]       = useState<Demande | null>(null);
  const [resultat, setResultat]       = useState<KycResultat | null>(null);
  const [originalSrc, setOriginalSrc] = useState<string | null>(null);
  const [legende, setLegende]         = useState<string | undefined>(undefined);
  const inputRef = useRef<HTMLInputElement>(null);
  const urlLocale = useRef<string | null>(null);

  useEffect(() => {
    fetchKycStatut().then(setEtat).catch(() => setEtat('veille'));
    chargerIndex()
      .then(i => { setIndex(i); if (i.length) setExemple(i[0].id); })
      .catch(() => setIndex([]));
    return () => { if (urlLocale.current) URL.revokeObjectURL(urlLocale.current); };
  }, []);

  const choisirFichier = (f: File | undefined) => {
    setErreur(null);
    if (!f) return;
    if (!TYPES_ACCEPTES.includes(f.type)) {
      setErreur({ status: null, message: 'Formats acceptés : PNG, JPEG' });
      return;
    }
    if (f.size > IMAGE_OCTETS_MAX) {
      setErreur({ status: null, message: `Image > ${IMAGE_OCTETS_MAX / (1024 * 1024)} Mo` });
      return;
    }
    setFichier(f);
  };

  const lancer = async (demande: Demande) => {
    setEnCours(true);
    setErreur(null);
    setResultat(null);
    setDerniere(demande);
    try {
      const r = demande.type === 'exemple'
        ? await pseudonymiserExemple(demande.id)
        : await pseudonymiserFichier(demande.fichier);
      if (urlLocale.current) URL.revokeObjectURL(urlLocale.current);
      if (demande.type === 'exemple') {
        urlLocale.current = null;
        setOriginalSrc(urlOriginal(demande.id));
        setLegende(LEGENDES[demande.id]);
      } else {
        urlLocale.current = URL.createObjectURL(demande.fichier);   // l'original ne quitte pas le navigateur
        setOriginalSrc(urlLocale.current);
        setLegende(undefined);
      }
      setResultat(r);
      setEtat('pret');
    } catch (e: unknown) {
      if (e instanceof KycErreur) setErreur({ status: e.status, message: e.message });
      else setErreur({ status: null, message: 'Backend injoignable' });
    } finally {
      setEnCours(false);
    }
  };

  const attente = etat === 'pret'
    ? 'Traitement en cours (≈ 10 s)…'
    : 'Réveil du service puis traitement (≈ 30 s la première fois)…';

  return (
    <div className="space-y-4">
      {/* En-tête + état du service */}
      <div className="bg-white border rounded-lg p-4 flex flex-col sm:flex-row sm:items-start gap-3 justify-between">
        <div>
          <h3 className="font-semibold text-gray-900 mb-1">Test en direct</h3>
          <p className="text-sm text-gray-500">
            Le service tourne sur un serveur CPU, démarré à la demande. Limite : {LIMITE_TEXTE}.
          </p>
        </div>
        <span className={`shrink-0 inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium ${
          etat === 'pret' ? 'bg-green-100 text-green-700' : 'bg-gray-100 text-gray-600'
        }`}>
          <span className={`w-2 h-2 rounded-full ${etat === 'pret' ? 'bg-green-500' : 'bg-gray-400'}`} />
          {etat === null ? 'État…' : etat === 'pret' ? 'Service prêt' : 'Service en veille'}
        </span>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {/* Relancer un exemple */}
        <div className="bg-white border rounded-lg p-4 space-y-3">
          <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide">Relancer un exemple</p>
          <select
            value={exemple}
            onChange={e => setExemple(e.target.value)}
            className="w-full border rounded-lg px-3 py-2 text-sm"
          >
            {index.map(e => (
              <option key={e.id} value={e.id}>
                {e.id} ({e.ecriture === 'manuscrit' ? 'manuscrit' : 'imprimé'})
              </option>
            ))}
          </select>
          <button
            onClick={() => exemple && lancer({ type: 'exemple', id: exemple })}
            disabled={!exemple || enCours}
            className="px-4 py-2 bg-blue-600 text-white rounded-lg text-sm font-medium hover:bg-blue-700 disabled:opacity-50 transition-colors"
          >
            Pseudonymiser en direct
          </button>
        </div>

        {/* Téléversement */}
        <div className="bg-white border rounded-lg p-4 space-y-3">
          <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide">Votre formulaire</p>
          <div
            onClick={() => inputRef.current?.click()}
            onDragOver={e => e.preventDefault()}
            onDrop={e => { e.preventDefault(); choisirFichier(e.dataTransfer.files[0]); }}
            className="border-2 border-dashed rounded-lg p-4 text-center cursor-pointer border-gray-300 hover:border-blue-300 hover:bg-gray-50 transition-colors"
          >
            <p className="text-sm text-gray-700">{fichier ? fichier.name : 'Glissez une image ou cliquez pour choisir'}</p>
            <p className="text-xs text-gray-400 mt-1">PNG ou JPEG, 10 Mo au plus, une page</p>
            <input
              ref={inputRef}
              type="file"
              accept="image/png,image/jpeg"
              className="hidden"
              onChange={e => choisirFichier(e.target.files?.[0])}
            />
          </div>
          <p className="text-xs text-gray-500">
            Démonstration uniquement : envoyez un document <strong>fictif</strong>, jamais une vraie pièce. L&apos;image
            sert au seul traitement et n&apos;est pas conservée (ni image, ni table de correspondance). La liaison avec
            le serveur de calcul n&apos;est pas encore chiffrée (TLS prévu après cette version).
          </p>
          <label className="flex items-start gap-2 text-sm text-gray-700 cursor-pointer">
            <input
              type="checkbox"
              className="mt-0.5"
              checked={consentement}
              onChange={e => setConsentement(e.target.checked)}
            />
            Je confirme que ce document est fictif et j&apos;accepte son traitement pour cette démonstration.
          </label>
          <button
            onClick={() => fichier && lancer({ type: 'fichier', fichier })}
            disabled={!fichier || !consentement || enCours}
            className="px-4 py-2 bg-blue-600 text-white rounded-lg text-sm font-medium hover:bg-blue-700 disabled:opacity-50 transition-colors"
          >
            Envoyer et pseudonymiser
          </button>
        </div>
      </div>

      {enCours && (
        <div className="flex items-center justify-center h-32 text-gray-400 animate-pulse border rounded-lg bg-white">
          {attente}
        </div>
      )}

      {erreur && (
        <div className={`text-sm p-4 border rounded-lg flex flex-wrap items-center gap-3 justify-between ${
          erreur.status === 429 || erreur.status === 503
            ? 'text-amber-800 bg-amber-50 border-amber-200'
            : 'text-red-600 border-red-200'
        }`}>
          <span>{erreur.message}</span>
          {erreur.status === 503 && derniere && (
            <button
              onClick={() => lancer(derniere)}
              disabled={enCours}
              className="px-3 py-1.5 bg-amber-600 text-white rounded text-xs font-medium hover:bg-amber-700 disabled:opacity-50"
            >
              Réessayer
            </button>
          )}
        </div>
      )}

      {resultat && originalSrc && resultat.image_jpeg_base64 && (
        <ResultatPanel
          resultat={resultat}
          originalSrc={originalSrc}
          pseudoSrc={`data:image/jpeg;base64,${resultat.image_jpeg_base64}`}
          legende={legende}
        />
      )}
    </div>
  );
}
