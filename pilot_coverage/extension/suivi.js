// Pilote de couverture : page de suivi d'usage (X5). Tableau calculé par le service local (POST /suivi, report.py) à
// partir des fichiers locaux : synthèse, usage par jour, extraction par site, couverture, runs, avis contre l'Analyste.
// Le texte des offres vient de pages web : toujours inséré en texte (textContent), jamais en HTML.
const URL_SERVICE = 'http://127.0.0.1:8765';
const RECOMMANDATIONS = ['forte', 'moyenne', 'faible'];

// --- Utilitaires (mêmes que avis.js) ---
function el(balise, props = {}, ...enfants) {
  const noeud = document.createElement(balise);
  for (const [cle, valeur] of Object.entries(props)) {
    if (cle === 'classe') noeud.className = valeur;
    else if (cle.startsWith('on')) noeud.addEventListener(cle.slice(2), valeur);
    else noeud[cle] = valeur;
  }
  for (const enfant of enfants.flat(Infinity)) {
    if (enfant === null || enfant === undefined || enfant === false) continue;
    noeud.append(enfant instanceof Node ? enfant : String(enfant));
  }
  return noeud;
}

async function appel(chemin) {
  const { jeton } = await chrome.storage.local.get('jeton');
  if (!jeton) throw new Error('Jeton absent : le renseigner dans les options de l\'extension.');
  let reponse;
  try {
    // Toujours en POST : Edge n'envoie pas d'en-tête Origin sur un GET depuis une page d'extension (refus du service)
    reponse = await fetch(`${URL_SERVICE}${chemin}`, {
      method: 'POST',
      body: '{}',
      headers: { 'Content-Type': 'application/json', 'X-Jeton-Capture': jeton },
    });
  } catch {
    throw new Error('Service local injoignable : lancer service_capture.bat.');
  }
  const corps = await reponse.json();
  if (!reponse.ok) throw new Error(`${reponse.status} : ${corps.motif || JSON.stringify(corps.detail) || 'erreur'}`);
  return corps;
}

// --- Formats ---
const vide = v => v === null || v === undefined;
const fmt = v => {
  if (vide(v)) return '—';
  if (typeof v === 'boolean') return v ? 'oui' : '';
  if (typeof v === 'object') return Object.entries(v).map(([k, n]) => `${k} ${n}`).join(', ');
  return String(v);
};
const pct = v => (vide(v) ? '—' : `${(v * 100).toFixed(1)} %`);
const signe = v => (vide(v) ? '—' : `${v > 0 ? '+' : ''}${v}`);
const barre = (...cles) => (_, l) => cles.map(c => l[c] ?? 0).join(' / ');

// colonnes : [clé, libellé, format (valeur, ligne) facultatif] ; première colonne alignée à gauche (pages.css)
function tableau(colonnes, lignes) {
  if (!lignes || !lignes.length) return el('p', { classe: 'discret' }, 'Aucune donnée.');
  return el('table', {},
    el('thead', {}, el('tr', {}, colonnes.map(([, libelle]) => el('th', {}, libelle)))),
    el('tbody', {}, lignes.map(l => el('tr', {},
      colonnes.map(([cle, , format]) => el('td', {}, (format || fmt)(l[cle], l)))))));
}

function bloc(titre, aide, ...contenu) {
  return el('section', { classe: 'carte' },
    el('h2', {}, titre),
    aide ? el('p', { classe: 'discret' }, aide) : null,
    contenu);
}

// --- Blocs ---
function blocSynthese(s) {
  return bloc(`Synthèse (depuis le ${s.debut_suivi})`, null, tableau(
    [['libelle', 'Indicateur'], ['valeur', 'Valeur']],
    [
      { libelle: 'Jours d\'utilisation (au moins une capture)', valeur: s.jours_utilisation },
      { libelle: 'Captures', valeur: s.captures },
      { libelle: 'Offres distinctes capturées', valeur: s.offres_distinctes },
      { libelle: 'Couverture moyenne (offres du jour capturées)', valeur: pct(s.couverture_moyenne) },
      { libelle: 'Accord sur la recommandation, avis à l\'aveugle', valeur: pct(s.accord_aveugle) },
      { libelle: 'Accord sur la recommandation, avis corrigé', valeur: pct(s.accord_corrige) },
    ]));
}

function blocUsage(lignes) {
  return bloc('1. Usage par jour', 'Rattachement : onglet / choix manuel / sans offre. Recapture : offre déjà capturée avant.',
    tableau([['jour', 'Jour'], ['captures', 'Captures'], ['offres', 'Offres distinctes'],
      ['rattachement', 'Rattachement', barre('onglet', 'choix_manuel', 'aucun')], ['recaptures', 'Recaptures']], lignes));
}

function blocExtraction(lignes) {
  return bloc('2. Extraction par site', 'Source de la description au clic : règle de site / JSON-LD / bloc principal / échec.',
    tableau([['site', 'Site'], ['captures', 'Captures'],
      ['sources', 'Règle / JSON-LD / bloc / échec', barre('regle_site', 'jsonld', 'bloc_principal', 'echec')],
      ['expirees', 'Expirées'], ['a_verifier', 'À vérifier'], ['longueur_mediane', 'Longueur médiane']], lignes));
}

function blocCouverture(lignes) {
  return bloc('3. Couverture par jour',
    'Offres du jour : offers_sample.csv du dernier lot du jour (fenêtre veille + jour même). Hors liste : capturées mais absentes de cette liste.',
    tableau([['jour', 'Jour'], ['offres_du_jour', 'Offres du jour'], ['capturees', 'Capturées'],
      ['hors_liste', 'Hors liste'], ['taux', 'Taux', pct]], lignes));
}

function blocRuns(lignes) {
  return bloc('4. Runs et agents', 'Passages de traiter_captures.py ; durées médianes par offre lues dans le CSV du passage.',
    tableau([['fin', 'Fin'], ['duree_s', 'Durée (s)'], ['traitees', 'Offres traitées'], ['statuts', 'Statuts'],
      ['mediane_extraction_s', 'Extraction méd. (s)'], ['mediane_analyste_s', 'Analyste méd. (s)'],
      ['interrompu', 'Interrompu']], lignes));
}

function tableauCroise(croise) {
  return tableau([['mien', 'Mon avis ↓ / Analyste →'], ...RECOMMANDATIONS.map(r => [r, r])],
    RECOMMANDATIONS.map(mien => ({ mien, ...croise[mien] })));
}

function blocAvis(a) {
  const lignes = [['aveugle', 'À l\'aveugle'], ['corrige', 'Corrigé']].map(([temps, libelle]) => ({ libelle, ...a[temps] }));
  const ecarts = a.plus_gros_ecarts.map(e => ({
    ...e,
    offre: el('a', { href: `avis.html#${encodeURIComponent(e.id_unique)}` }, e.titre || '(sans titre)'),
  }));
  return bloc(`5. Avis contre l'Analyste (${a.offres_avec_avis} offres avec avis)`,
    'Avis à l\'aveugle comparé à l\'analyse actuelle ; avis corrigé comparé à l\'analyse vue au moment de l\'avis. Écart = mon score − score de l\'Analyste.',
    tableau([['libelle', 'Avis'], ['donnes', 'Donnés'], ['compares', 'Comparés'], ['accord', 'Accord', pct],
      ['ecart_median', 'Écart médian', signe], ['ecart_absolu_moyen', 'Écart absolu moyen']], lignes),
    el('h3', {}, 'Recommandation, avis à l\'aveugle'), tableauCroise(a.aveugle.croise),
    el('h3', {}, 'Recommandation, avis corrigé'), tableauCroise(a.corrige.croise),
    el('h3', {}, `Plus gros écarts de score (${ecarts.length})`),
    tableau([['offre', 'Offre', v => v], ['entreprise', 'Entreprise'], ['temps', 'Avis'],
      ['mon_score', 'Moi', (v, l) => `${v} · ${l.ma_recommandation}`],
      ['score_analyste', 'Analyste', (v, l) => `${v} · ${l.recommandation_analyste}`],
      ['ecart', 'Écart', signe]], ecarts));
}

// --- Chargement ---
async function charger() {
  const etat = document.getElementById('etat');
  const bouton = document.getElementById('recalculer');
  bouton.disabled = true;
  etat.textContent = 'Calcul en cours…';
  try {
    const s = await appel('/suivi');
    document.getElementById('suivi').replaceChildren(
      blocSynthese(s.synthese),
      blocUsage(s.usage_par_jour),
      blocExtraction(s.extraction_par_site),
      blocCouverture(s.couverture_par_jour),
      blocRuns(s.runs),
      blocAvis(s.avis),
    );
    etat.textContent = `Calculé le ${s.calcule_le}`;
  } catch (e) {
    etat.textContent = e.message;
  } finally {
    bouton.disabled = false;
  }
}

document.getElementById('recalculer').addEventListener('click', charger);
charger();
