'use client';

const ETAPES: { titre: string; detail: string }[] = [
  { titre: 'OCR local', detail: 'RapidOCR (ONNX, CPU) : détection PP-OCRv5 mobile, reconnaissance PP-OCRv6 small ; mots et boîtes, ordre de lecture.' },
  { titre: 'Détection', detail: 'NER zero-shot GLiNER2-PII (seuil 0,05, rappel avant tout) + règles avec validateurs (IBAN mod 97, NIR, téléphone, email, dates…) + règles de mise en page (valeur d’un intitulé sensible).' },
  { titre: 'Fusion', detail: 'Union des détections, chevauchements départagés par score ; taxonomie v1 (noms, adresses, contacts, dates, identifiants).' },
  { titre: 'Pseudonymes', detail: 'Même valeur → même pseudonyme dans un dossier ([NOM_1], [VILLE_2]…). Table de correspondance chiffrée AES-256-GCM, jamais écrite par cette démo.' },
  { titre: 'Rendu', detail: 'Aplats noirs alignés sur les mots, pseudonyme écrit dans l’aplat.' },
  { titre: 'Contrôle', detail: 'Re-OCR de l’image rendue : le texte encore lisible près d’un aplat est signalé (alertes).' },
];

const RESULTATS: { mesure: string; valeur: string; note: string }[] = [
  { mesure: 'Fuite relue (val XFUND fr)', valeur: '3,4 % [2,1 – 5,4]', note: 'cible < 5 % atteinte' },
  { mesure: 'Fuite par couverture', valeur: '6,2 %', note: 'mesure automatique, plus sévère' },
  { mesure: 'Sur-masquage', valeur: '18,4 %', note: 'cible 15 % non atteinte' },
  { mesure: 'Masquage sur texte (ai4privacy)', valeur: '0,952', note: 'détection seule, sans OCR' },
  { mesure: 'Temps par page (CPU, avec contrôle)', valeur: '≈ 6 s', note: 'service local ; 2,5 Go de RAM' },
];

const LIMITES: string[] = [
  'Aucun entraînement en V1 : modèles zero-shot et règles, mesurés sur un jeu public, pas sur de vrais dossiers KYC.',
  'Sur-masquage au-dessus de la cible : bandeaux et intitulés inconnus parfois masqués.',
  'Noms composés parfois masqués en partie ; une faute d’OCR donne un nouveau pseudonyme ; deux homonymes réels partagent le même.',
  'Le contrôle par re-OCR est un indicateur, pas une alarme fiable (il retrouve 40 à 47 % des fuites, avec beaucoup de fausses alertes).',
  'Images PNG / JPEG d’une page seulement (pas de PDF) ; un traitement à la fois.',
];

export default function MethodeView() {
  return (
    <div className="space-y-4">
      <div className="bg-white border rounded-lg p-4">
        <h3 className="font-semibold text-gray-900 mb-1">Objectif</h3>
        <p className="text-sm text-gray-600">
          Pseudonymiser des formulaires KYC scannés sans envoyer le document à un service externe : tout le
          traitement tourne en local sur CPU, les pseudonymes restent cohérents d&apos;une page à l&apos;autre d&apos;un
          dossier, et les fuites restantes sont mesurées plutôt que supposées nulles.
        </p>
      </div>

      <div className="bg-white border rounded-lg p-4">
        <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-3">Chaîne de traitement</p>
        <ol className="space-y-2">
          {ETAPES.map((e, i) => (
            <li key={e.titre} className="flex gap-3 text-sm">
              <span className="shrink-0 w-6 h-6 rounded-full bg-blue-50 text-blue-700 text-xs font-semibold flex items-center justify-center">
                {i + 1}
              </span>
              <span>
                <span className="font-medium text-gray-900">{e.titre}</span>
                <span className="text-gray-600"> — {e.detail}</span>
              </span>
            </li>
          ))}
        </ol>
      </div>

      <div className="bg-white border rounded-lg overflow-hidden">
        <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide px-4 py-3 border-b">Résultats mesurés</p>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <tbody>
              {RESULTATS.map(r => (
                <tr key={r.mesure} className="border-t first:border-t-0">
                  <td className="px-4 py-2 text-gray-700">{r.mesure}</td>
                  <td className="px-4 py-2 font-semibold text-gray-900 tabular-nums whitespace-nowrap">{r.valeur}</td>
                  <td className="px-4 py-2 text-xs text-gray-500">{r.note}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="bg-white border rounded-lg p-4">
        <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-3">Limites connues</p>
        <ul className="list-disc pl-5 space-y-1 text-sm text-gray-600">
          {LIMITES.map(l => <li key={l}>{l}</li>)}
        </ul>
      </div>

      <div className="bg-gray-50 border rounded-lg p-4 text-xs text-gray-500">
        Formulaires d&apos;exemple : jeu{' '}
        <a href="https://github.com/doc-analysis/XFUND" target="_blank" rel="noopener noreferrer" className="underline hover:text-gray-700">
          XFUND
        </a>{' '}
        (partie française, données fictives), licence CC BY-NC-SA 4.0 ; images réduites et pseudonymisées pour cette
        démonstration. Modèle de détection : GLiNER2-PII (fastino) ; OCR : RapidOCR.
      </div>
    </div>
  );
}
