'use client';

import { useEffect, useState } from 'react';
import {
  fetchAgence402Rapprochement, fetchAgence402Sources,
  EntrepriseResponse, PostesResponse, RapprochementResponse, RapprochementItem, SourcesResponse,
  CasClient, Critere, TitreDescription,
} from '@/lib/agence402Api';

// ─────────────────────────────────────────
// Utilitaires
// ─────────────────────────────────────────

export function formatDate(d: string | null | undefined): string {
  if (!d) return '—';
  const [y, m, j] = d.slice(0, 10).split('-');
  return y && m && j ? `${j}/${m}/${y}` : d;
}

function formatDateHeure(d: string | null | undefined): string {
  if (!d) return '—';
  const date = new Date(d);
  return isNaN(date.getTime())
    ? d
    : date.toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short', timeZone: 'Europe/Paris' });
}

function messageErreur(e: unknown): string {
  return e instanceof Error ? e.message : 'Erreur inconnue';
}

function pourcent(x: number | null | undefined): string {
  return x === null || x === undefined ? '—' : `${Math.round(x * 100)} %`;
}

function textes(items?: (string | null)[]): string[] {
  return (items ?? []).filter((t): t is string => !!t);
}

function Badge({ texte, classe }: { texte: string; classe: string }) {
  return <span className={`text-xs px-1.5 py-0.5 rounded font-medium ${classe}`}>{texte}</span>;
}

export function Chargement() {
  return <div className="text-sm text-gray-400 p-4">Chargement…</div>;
}

export function Erreur({ message }: { message: string }) {
  return <div className="text-red-500 text-sm p-4 border border-red-200 rounded-lg">{message}</div>;
}

function Puces({
  options, valeur, onChange,
}: {
  options: { id: string | null; label: string }[];
  valeur: string | null;
  onChange: (v: string | null) => void;
}) {
  return (
    <div className="flex flex-wrap gap-2 mb-4">
      {options.map(o => (
        <button
          key={o.id ?? 'tous'}
          onClick={() => onChange(o.id)}
          className={`text-xs px-3 py-1.5 border rounded-full transition-colors ${
            valeur === o.id ? 'bg-blue-600 text-white border-blue-600' : 'text-gray-600 hover:bg-gray-50'
          }`}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

function Bloc({ titre, children }: { titre: string; children: React.ReactNode }) {
  return (
    <div className="border rounded-lg bg-white p-4">
      <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-3">{titre}</p>
      {children}
    </div>
  );
}

function Rubrique({ titre, children }: { titre: string; children: React.ReactNode }) {
  return (
    <div>
      <p className="text-xs font-semibold text-gray-500 mb-2">{titre}</p>
      {children}
    </div>
  );
}

function Liste({ items, classe = 'text-gray-700' }: { items?: (string | null)[]; classe?: string }) {
  const lignes = textes(items);
  if (!lignes.length) return null;
  return (
    <ul className={`list-disc pl-5 space-y-1 text-sm ${classe}`}>
      {lignes.map(t => <li key={t}>{t}</li>)}
    </ul>
  );
}

function Etiquettes({ items, classe = 'bg-gray-100 text-gray-700' }: { items?: (string | null)[]; classe?: string }) {
  const lignes = textes(items);
  if (!lignes.length) return null;
  return (
    <div className="flex flex-wrap gap-1.5">
      {lignes.map(t => <Badge key={t} texte={t} classe={classe} />)}
    </div>
  );
}

function Cartes({ items, numeroter = false }: { items?: TitreDescription[]; numeroter?: boolean }) {
  const cartes = (items ?? []).filter(c => c.titre);
  if (!cartes.length) return null;
  return (
    <div className="grid sm:grid-cols-2 gap-3">
      {cartes.map((c, i) => (
        <div key={`${c.titre}-${i}`} className="border rounded-lg p-3 bg-gray-50">
          <p className="text-sm font-medium text-gray-900">
            {numeroter && <span className="text-blue-600 mr-2">{i + 1}.</span>}
            {c.titre}
          </p>
          {c.description && <p className="text-xs text-gray-600 mt-1 leading-relaxed">{c.description}</p>}
        </div>
      ))}
    </div>
  );
}

// ─────────────────────────────────────────
// Vue d'ensemble
// ─────────────────────────────────────────

export function VueEnsembleView({ entreprise }: { entreprise: EntrepriseResponse }) {
  const { identite = {}, produits = [], outils = [] } = entreprise.fiche;
  const historique = (identite.historique ?? []).filter(h => h.evenement);

  return (
    <div className="space-y-6">
      {entreprise.resume_activite && (
        <div className="border border-blue-100 rounded-lg bg-blue-50 p-4">
          <p className="text-sm text-gray-800 leading-relaxed">{entreprise.resume_activite}</p>
          <p className="text-xs text-gray-400 mt-2">Résumé généré par un LLM local à partir des pages du site.</p>
        </div>
      )}

      {!!identite.problematique?.length && (
        <Bloc titre="Le constat">
          <Cartes items={identite.problematique} />
        </Bloc>
      )}

      {identite.reponse && (
        <Bloc titre="La réponse">
          <p className="text-sm text-gray-800 leading-relaxed">{identite.reponse}</p>
        </Bloc>
      )}

      <div className="grid md:grid-cols-2 gap-6">
        {!!historique.length && (
          <Bloc titre="Historique">
            <ol className="space-y-3">
              {historique.map((h, i) => (
                <li key={`${h.date}-${i}`} className="flex gap-3 text-sm">
                  <span className="w-24 shrink-0 text-xs font-medium text-blue-700 pt-0.5">{h.date}</span>
                  <span className="text-gray-700">{h.evenement}</span>
                </li>
              ))}
            </ol>
          </Bloc>
        )}
        {(!!identite.garanties?.length || !!identite.normes?.length) && (
          <Bloc titre="Garanties et normes">
            <div className="space-y-3">
              <Liste items={identite.garanties} />
              <Etiquettes items={identite.normes} classe="bg-emerald-50 text-emerald-700" />
            </div>
          </Bloc>
        )}
      </div>

      {!!produits.length && (
        <Bloc titre="À venir">
          <div className="space-y-1">
            {produits.map(p => (
              <p key={p.nom ?? ''} className="text-sm text-gray-700">
                <span className="font-medium text-gray-900">{p.nom}</span>
                {[p.statut, p.date].filter(Boolean).map(t => ` · ${t}`).join('')}
              </p>
            ))}
          </div>
        </Bloc>
      )}

      {outils.map(o => (
        <Bloc key={o.nom ?? ''} titre="Outil en ligne">
          <div className="space-y-4">
            <div>
              <p className="text-sm font-semibold text-gray-900">{o.nom}</p>
              {o.description && <p className="text-sm text-gray-700 mt-1 leading-relaxed">{o.description}</p>}
            </div>
            <Cartes items={o.etapes} numeroter />
            <div className="grid md:grid-cols-2 gap-4">
              {!!o.limites?.length && <Rubrique titre="Limites"><Liste items={o.limites} /></Rubrique>}
              {!!o.garanties?.length && <Rubrique titre="Garanties"><Liste items={o.garanties} /></Rubrique>}
            </div>
          </div>
        </Bloc>
      ))}
    </div>
  );
}

// ─────────────────────────────────────────
// Offres
// ─────────────────────────────────────────

export function OffresView({ entreprise }: { entreprise: EntrepriseResponse }) {
  const { offres = [], cas_clients = [] } = entreprise.fiche;
  // Les cas d'usage qui reprennent un cas client (même nom) sont déjà dans l'onglet Activité
  const clients = new Set(cas_clients.map(c => (c.client ?? '').toLowerCase()));

  return (
    <div className="space-y-6">
      <p className="text-sm text-gray-500">
        Les offres décrites sur agence402.com, telles qu&apos;elles y sont présentées.
      </p>
      {offres.map(o => {
        const casUsage = (o.cas_usage ?? []).filter(c => !clients.has((c.titre ?? '').toLowerCase()));
        const chiffres = (o.chiffres ?? []).filter(c => c.valeur);
        return (
          <div key={o.nom ?? o.numero ?? ''} className="bg-white border rounded-lg overflow-hidden">
            <div className="flex items-baseline gap-3 px-4 py-3 border-b border-l-4 border-l-blue-500">
              {o.numero && <span className="text-lg font-bold text-blue-600">{o.numero}</span>}
              <div className="min-w-0">
                <p className="font-semibold text-gray-900 text-sm">{o.nom}</p>
                {o.titre && <p className="text-xs text-gray-500">{o.titre}</p>}
              </div>
            </div>
            <div className="p-4 space-y-4">
              {o.chapeau && <p className="text-sm text-gray-700">{o.chapeau}</p>}
              {!!chiffres.length && (
                <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
                  {chiffres.map((c, i) => (
                    <div key={`${c.valeur}-${i}`} className="border rounded-lg p-3 bg-gray-50">
                      <p className="text-xl font-bold text-gray-900">{c.valeur}</p>
                      <p className="text-xs text-gray-500">{c.libelle}</p>
                    </div>
                  ))}
                </div>
              )}
              {!!o.etapes?.length && <Rubrique titre="Démarche"><Cartes items={o.etapes} /></Rubrique>}
              {!!o.points_forts?.length && <Rubrique titre="Points forts"><Cartes items={o.points_forts} /></Rubrique>}
              {!!casUsage.length && <Rubrique titre="Cas d'usage"><Cartes items={casUsage} /></Rubrique>}
              <div className="grid md:grid-cols-3 gap-4">
                {!!o.livrables?.length && <Rubrique titre="Livrables"><Etiquettes items={o.livrables} /></Rubrique>}
                {!!o.formats?.length && <Rubrique titre="Formats"><Etiquettes items={o.formats} /></Rubrique>}
                {!!o.materiel?.length && <Rubrique titre="Matériel"><Liste items={o.materiel} /></Rubrique>}
              </div>
              {o.url_source && (
                <a href={o.url_source} target="_blank" rel="noopener noreferrer" className="text-xs text-blue-600 hover:underline">
                  Page source
                </a>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}

// ─────────────────────────────────────────
// Activité (secteurs et cas clients)
// ─────────────────────────────────────────

function CarteCasClient({ c }: { c: CasClient }) {
  const nom = c.confidentiel ? (c.type_organisation || c.client) : c.client;
  const resultats = textes(c.resultats);
  const description = c.description && c.description !== c.mission && !resultats.includes(c.description)
    ? c.description
    : null;

  return (
    <div className="border rounded-lg bg-white p-4 space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <p className="text-sm font-semibold text-gray-900">{nom}</p>
        {c.confidentiel && <Badge texte="confidentiel" classe="bg-gray-100 text-gray-500" />}
      </div>
      {c.mission && <p className="text-sm text-gray-800">{c.mission}</p>}
      {description && <p className="text-xs text-gray-600 leading-relaxed">{description}</p>}
      {!!resultats.length && <Rubrique titre="Résultats"><Liste items={resultats} classe="text-emerald-800" /></Rubrique>}
      {!!c.actions?.length && <Rubrique titre="Actions"><Liste items={c.actions} /></Rubrique>}
      {!!c.environnement?.length && <Rubrique titre="Environnement"><Liste items={c.environnement} /></Rubrique>}
      <Etiquettes items={c.offres} classe="bg-blue-50 text-blue-700" />
    </div>
  );
}

export function ActiviteView({ entreprise }: { entreprise: EntrepriseResponse }) {
  const { secteurs = {}, cas_clients = [] } = entreprise.fiche;
  const [offre, setOffre] = useState<string | null>(null);

  const offresCitees = Array.from(new Set(cas_clients.flatMap(c => textes(c.offres))));
  const cas = offre ? cas_clients.filter(c => textes(c.offres).includes(offre)) : cas_clients;

  return (
    <div className="space-y-6">
      <Bloc titre="Secteurs">
        <Etiquettes items={secteurs.liste} />
        {!!secteurs.mis_en_avant?.length && (
          <div className="grid md:grid-cols-3 gap-3 mt-4">
            {secteurs.mis_en_avant.map(s => (
              <div key={s.nom ?? ''} className="border rounded-lg p-3 bg-gray-50">
                <p className="text-sm font-medium text-gray-900">{s.nom}</p>
                {s.accroche && <p className="text-xs text-gray-500 italic mt-1 mb-2">{s.accroche}</p>}
                <Liste items={s.usages} />
              </div>
            ))}
          </div>
        )}
      </Bloc>

      <div>
        <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-3">Cas clients</p>
        {offresCitees.length > 1 && (
          <Puces
            options={[{ id: null, label: 'Toutes les offres' }, ...offresCitees.map(o => ({ id: o, label: o }))]}
            valeur={offre}
            onChange={setOffre}
          />
        )}
        <p className="text-xs text-gray-400 mb-3">{cas.length} cas clients</p>
        <div className="grid md:grid-cols-2 gap-4">
          {cas.map((c, i) => <CarteCasClient key={`${c.client}-${i}`} c={c} />)}
        </div>
      </div>
    </div>
  );
}

// ─────────────────────────────────────────
// Postes ouverts
// ─────────────────────────────────────────

export function PostesView({ entreprise, postes }: { entreprise: EntrepriseResponse; postes: PostesResponse }) {
  const { recrutement } = entreprise.fiche;
  const [ouverts, setOuverts] = useState<Record<string, boolean>>(
    postes.postes.length ? { [postes.postes[0].id_poste]: true } : {},
  );

  return (
    <div className="space-y-6">
      {recrutement && (recrutement.accroche || !!recrutement.arguments?.length) && (
        <Bloc titre="Travailler à l'Agence 402">
          {recrutement.accroche && <p className="text-sm text-gray-700 mb-3 leading-relaxed">{recrutement.accroche}</p>}
          <Cartes items={recrutement.arguments} />
        </Bloc>
      )}

      {!postes.postes.length && <p className="text-sm text-gray-500">Aucun poste ouvert à la dernière collecte.</p>}

      <div className="space-y-3">
        {postes.postes.map(p => {
          const ouvert = !!ouverts[p.id_poste];
          return (
            <div key={p.id_poste} className="border rounded-lg bg-white">
              <button
                onClick={() => setOuverts(o => ({ ...o, [p.id_poste]: !o[p.id_poste] }))}
                className="w-full text-left px-4 py-3 flex items-start justify-between gap-3"
              >
                <div className="min-w-0">
                  <p className="text-sm font-semibold text-gray-900">{p.titre}</p>
                  <p className="text-xs text-gray-500 mt-1">
                    {[p.contrat, p.lieu, p.experience && `expérience : ${p.experience}`, p.demarrage && `démarrage : ${p.demarrage}`]
                      .filter(Boolean).join(' · ')}
                  </p>
                </div>
                <span className="text-xs text-blue-600 shrink-0">{ouvert ? 'Réduire' : 'Détail'}</span>
              </button>
              {ouvert && (
                <div className="px-4 pb-4 pt-4 border-t space-y-4">
                  {p.introduction && <p className="text-sm text-gray-700 leading-relaxed">{p.introduction}</p>}
                  <div className="grid md:grid-cols-2 gap-4">
                    {!!p.missions.length && <Rubrique titre="Missions"><Liste items={p.missions} /></Rubrique>}
                    {!!p.profil.length && <Rubrique titre="Profil"><Liste items={p.profil} /></Rubrique>}
                    {!!p.atouts.length && <Rubrique titre="Atouts"><Liste items={p.atouts} /></Rubrique>}
                    {!!p.pourquoi.length && <Rubrique titre="Pourquoi nous rejoindre"><Liste items={p.pourquoi} /></Rubrique>}
                  </div>
                  {!!p.processus.length && (
                    <Rubrique titre="Processus de recrutement">
                      <ol className="list-decimal pl-5 space-y-1 text-sm text-gray-700">
                        {p.processus.map(e => <li key={e}>{e}</li>)}
                      </ol>
                    </Rubrique>
                  )}
                  {p.url && (
                    <a href={p.url} target="_blank" rel="noopener noreferrer" className="text-xs text-blue-600 hover:underline">
                      Voir l&apos;offre sur agence402.com
                    </a>
                  )}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}

// ─────────────────────────────────────────
// Rapprochement (privé)
// ─────────────────────────────────────────

const STATUTS: Record<string, { libelle: string; classe: string }> = {
  couvert: { libelle: 'couvert', classe: 'bg-emerald-100 text-emerald-800' },
  partiel: { libelle: 'partiel', classe: 'bg-amber-100 text-amber-800' },
  absent: { libelle: 'absent', classe: 'bg-red-50 text-red-700' },
  hors_score: { libelle: 'hors score', classe: 'bg-gray-100 text-gray-500' },
};

function BadgeStatut({ statut }: { statut: string | null }) {
  const s = STATUTS[statut ?? ''] ?? { libelle: statut ?? '—', classe: 'bg-gray-100 text-gray-600' };
  return <Badge texte={s.libelle} classe={s.classe} />;
}

function BadgeScore({ score, niveau }: { score: number | null; niveau: string | null }) {
  const classe = niveau === 'fort'
    ? 'bg-emerald-100 text-emerald-800'
    : niveau === 'moyen' ? 'bg-amber-100 text-amber-800' : 'bg-gray-100 text-gray-600';
  return (
    <div className="text-right shrink-0">
      <span className={`text-sm font-semibold px-2 py-0.5 rounded ${classe}`}>{score ?? '—'}</span>
      {niveau && <p className="text-xs text-gray-500 mt-1">{niveau}</p>}
    </div>
  );
}

function Criteres({ titre, criteres }: { titre: string; criteres?: Critere[] }) {
  const lignes = (criteres ?? []).filter(c => c.critere);
  if (!lignes.length) return null;
  return (
    <Rubrique titre={titre}>
      <div className="divide-y border rounded-lg">
        {lignes.map((c, i) => (
          <div key={`${c.critere}-${i}`} className="p-3 space-y-1">
            <div className="flex items-start justify-between gap-3">
              <p className="text-sm text-gray-900">{c.critere}</p>
              <BadgeStatut statut={c.statut_retenu} />
            </div>
            {c.statut !== c.statut_retenu && c.statut_retenu !== 'hors_score' && (
              <p className="text-xs text-amber-700">
                Proposé « {STATUTS[c.statut ?? '']?.libelle ?? c.statut} » par le LLM, rétrogradé par le contrôle des preuves.
              </p>
            )}
            {c.preuve && <p className="text-xs text-gray-700 whitespace-pre-line">Preuve : « {c.preuve} »</p>}
            {c.justification && <p className="text-xs text-gray-500 leading-relaxed">{c.justification}</p>}
          </div>
        ))}
      </div>
    </Rubrique>
  );
}

function CarteRapprochement({ p, ouvertInitial }: { p: RapprochementItem; ouvertInitial: boolean }) {
  const [ouvert, setOuvert] = useState(ouvertInitial);
  const r = p.resultat;
  const exp = r.experience;

  return (
    <div className="border rounded-lg bg-white">
      <button onClick={() => setOuvert(o => !o)} className="w-full text-left px-4 py-3 flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-sm font-semibold text-gray-900">{p.titre}</p>
          <p className="text-xs text-gray-500 mt-1">
            profil couvert {pourcent(r.score_profil)} · atouts {pourcent(r.score_atouts)} · {ouvert ? 'réduire' : 'détail'}
          </p>
        </div>
        <BadgeScore score={p.score} niveau={p.niveau} />
      </button>

      {ouvert && (
        <div className="px-4 pb-4 pt-4 border-t space-y-5">
          {exp && (
            <p className="text-xs text-gray-500">
              Expérience demandée : {exp.exigence ?? '—'} ; mon parcours : {exp.annees_hors_stages ?? '—'} ans hors stages
              et {exp.annees_recherche ?? '—'} ans de recherche (pour information, hors score).
            </p>
          )}
          <Criteres titre="Profil demandé" criteres={r.criteres_profil} />
          <Criteres titre="Atouts" criteres={r.criteres_atouts} />
          <div className="grid md:grid-cols-2 gap-4">
            {!!r.points_forts?.length && <Rubrique titre="Points forts"><Liste items={r.points_forts} /></Rubrique>}
            {!!r.ecarts?.length && <Rubrique titre="Écarts"><Liste items={r.ecarts} /></Rubrique>}
          </div>
          {r.angle_candidature && (
            <Rubrique titre="Angle de candidature">
              <p className="text-sm text-gray-700 leading-relaxed">{r.angle_candidature}</p>
            </Rubrique>
          )}
          {!!r.preparation?.length && (
            <Rubrique titre="Préparation par étape">
              <ol className="space-y-2">
                {r.preparation.filter(e => e.etape).map((e, i) => (
                  <li key={`${e.etape}-${i}`} className="text-sm">
                    <p className="font-medium text-gray-900">{i + 1}. {e.etape}</p>
                    {e.conseil && <p className="text-xs text-gray-600 mt-0.5 leading-relaxed">{e.conseil}</p>}
                  </li>
                ))}
              </ol>
            </Rubrique>
          )}
        </div>
      )}
    </div>
  );
}

export function RapprochementView() {
  const [data, setData] = useState<RapprochementResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchAgence402Rapprochement().then(setData).catch(e => setError(messageErreur(e)));
  }, []);

  if (error) return <Erreur message={error} />;
  if (!data) return <Chargement />;

  return (
    <div className="space-y-4">
      <p className="text-sm text-gray-500">
        Adéquation de chaque poste ouvert à mon profil. Un LLM local ({data.modele ?? '—'}) évalue chaque critère de
        l&apos;offre et cite une preuve tirée de mon profil ; une preuve absente, introuvable ou sans lien avec le critère
        fait rétrograder « couvert » en « partiel ». Le score est calculé par règle (profil pondéré 3, atouts 1), jamais
        par le LLM · calculé le {formatDate(data.genere_le)}.
      </p>
      {data.postes.map((p, i) => <CarteRapprochement key={p.id_poste} p={p} ouvertInitial={i === 0} />)}
    </div>
  );
}

// ─────────────────────────────────────────
// Sources
// ─────────────────────────────────────────

export function SourcesView({ entreprise }: { entreprise: EntrepriseResponse }) {
  const [data, setData] = useState<SourcesResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchAgence402Sources().then(setData).catch(e => setError(messageErreur(e)));
  }, []);

  if (error) return <Erreur message={error} />;
  if (!data) return <Chargement />;

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <div className="border rounded-lg p-4 bg-white">
          <p className="text-2xl font-bold text-gray-900">{data.nb_pages}</p>
          <p className="text-xs text-gray-500">pages collectées</p>
        </div>
        <div className="border rounded-lg p-4 bg-white">
          <p className="text-2xl font-bold text-gray-900">{formatDate(data.derniere_collecte)}</p>
          <p className="text-xs text-gray-500">dernière collecte</p>
        </div>
        <div className="border rounded-lg p-4 bg-white">
          <p className="text-2xl font-bold text-gray-900">
            {entreprise.valeurs_ancrees ?? '—'}/{entreprise.valeurs_controlees ?? '—'}
          </p>
          <p className="text-xs text-gray-500">valeurs extraites retrouvées mot pour mot dans les pages</p>
        </div>
        <div className="border rounded-lg p-4 bg-white">
          <p className="text-2xl font-bold text-gray-900">{entreprise.modele ?? '—'}</p>
          <p className="text-xs text-gray-500">LLM local d&apos;extraction</p>
        </div>
      </div>

      <Bloc titre="Pages collectées">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-xs text-gray-500 border-b">
                <th className="py-2 pr-4 font-medium">Type</th>
                <th className="py-2 pr-4 font-medium">Page</th>
                <th className="py-2 font-medium text-right">Caractères</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {data.pages.map(p => (
                <tr key={p.url}>
                  <td className="py-2 pr-4 text-xs text-gray-500 whitespace-nowrap">{p.type_page ?? '—'}</td>
                  <td className="py-2 pr-4">
                    <a href={p.url} target="_blank" rel="noopener noreferrer" className="text-blue-600 hover:underline">
                      {p.titre || p.url}
                    </a>
                  </td>
                  <td className="py-2 text-right text-xs text-gray-500">{p.longueur?.toLocaleString('fr-FR') ?? '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Bloc>

      <Bloc titre="Dernières exécutions du pipeline">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-xs text-gray-500 border-b">
                <th className="py-2 pr-4 font-medium">Début</th>
                <th className="py-2 pr-4 font-medium">Étape</th>
                <th className="py-2 pr-4 font-medium">Statut</th>
                <th className="py-2 pr-4 font-medium text-right">Durée</th>
                <th className="py-2 pr-4 font-medium text-right">Éléments</th>
                <th className="py-2 font-medium">LLM</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {data.executions.map(e => (
                <tr key={`${e.etape}-${e.debut}`}>
                  <td className="py-2 pr-4 text-xs text-gray-500 whitespace-nowrap">{formatDateHeure(e.debut)}</td>
                  <td className="py-2 pr-4">{e.etape}</td>
                  <td className="py-2 pr-4">
                    <Badge
                      texte={e.statut ?? '—'}
                      classe={e.statut === 'ok' ? 'bg-emerald-50 text-emerald-700' : 'bg-red-50 text-red-700'}
                    />
                  </td>
                  <td className="py-2 pr-4 text-right text-xs text-gray-500 whitespace-nowrap">
                    {e.duree_s !== null ? `${e.duree_s.toFixed(1)} s` : '—'}
                  </td>
                  <td className="py-2 pr-4 text-right text-xs text-gray-500">{e.nb_elements ?? '—'}</td>
                  <td className="py-2 text-xs text-gray-500 whitespace-nowrap">
                    {e.modele ? `${e.modele} · ${e.nb_appels ?? 0} appels · ${e.llm_s?.toFixed(1) ?? '—'} s` : '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Bloc>
    </div>
  );
}