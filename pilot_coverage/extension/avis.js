// Pilote de couverture : page d'avis. Liste des offres capturées (service local, GET /offres), fiche de l'offre
// choisie (GET /fiche : description, analyse, orientation) et avis (POST /avis). L'offre choisie est dans l'ancre de
// l'URL (avis.html#<id_unique encodé>), posée par les badges du Top du jour.
// Temps de l'avis : « corrige » si l'analyse existe (score de l'Analyste vu), sinon « aveugle ».
// Le texte des offres vient de pages web : toujours inséré en texte (textContent), jamais en HTML.
const URL_SERVICE = 'http://127.0.0.1:8765';
const LIBELLES_PARSER = {
  contract_type: 'Contrat', experience_level: 'Niveau', experience_years: "Années d'expérience",
  salary_min: 'Salaire min.', salary_max: 'Salaire max.', salary_period: 'Période', remote: 'Télétravail',
  tech_stack: 'Technologies', key_responsibilities: 'Responsabilités', soft_skills: 'Qualités', benefits: 'Avantages',
};

let offres = [];

// --- Utilitaires ---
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

async function appel(chemin, options = {}) {
  const { jeton } = await chrome.storage.local.get('jeton');
  if (!jeton) throw new Error('Jeton absent : le renseigner dans les options de l\'extension.');
  let reponse;
  try {
    // Toujours en POST : Edge n'envoie pas d'en-tête Origin sur un GET depuis une page d'extension (refus du service)
    reponse = await fetch(`${URL_SERVICE}${chemin}`, {
      method: 'POST',
      body: '{}',
      ...options,
      headers: { 'Content-Type': 'application/json', 'X-Jeton-Capture': jeton, ...(options.headers || {}) },
    });
  } catch {
    throw new Error('Service local injoignable : lancer service_capture.bat.');
  }
  const corps = await reponse.json();
  if (!reponse.ok) throw new Error(`${reponse.status} : ${corps.motif || JSON.stringify(corps.detail) || 'erreur'}`);
  return corps;
}

function jourCourt(jour) {
  const [, mois, j] = (jour || '').split('-');
  return j && mois ? `${j}/${mois}` : '';
}

function idChoisi() {
  return decodeURIComponent(location.hash.slice(1));
}

function avisRetenu(o) {
  return o.avis?.corrige || o.avis?.aveugle || null;
}

// --- Badges (mêmes règles que content.js) ---
function badges(o) {
  const liste = [];
  const c = o.capture;
  const a = o.analyse;
  if (c) liste.push([`Capturé ${jourCourt(c.jour)}${c.nb_captures > 1 ? ` ×${c.nb_captures}` : ''}`, '']);
  if (o.offre_expiree) liste.push([a?.a_surveiller ? '⚠ Expirée · à surveiller' : '⚠ Expirée', 'ambre']);
  if (a?.statut === 'ok' && a.match_score != null) {
    liste.push([`Scoré ${a.match_score} · ${a.recommendation}`, 'bleu']);
    if (a.a_rescorer) liste.push(['À rescorer', '']);
  } else if (a?.statut === 'erreur') liste.push(['Analyse en erreur', 'rouge']);
  else if (a?.statut === 'sans_description') liste.push(['Sans description', 'ambre']);
  else if (a?.statut === 'description_indisponible'
    || (!a && c?.france_travail === 'injoignable')) liste.push(['Description FT indisponible', 'ambre']);
  else if (c) liste.push(['En attente du run', '']);
  if (o.avis?.aveugle) liste.push([`Aveugle ${o.avis.aveugle.score} · ${o.avis.aveugle.recommandation}`, 'vert']);
  if (o.avis?.corrige) liste.push([`Corrigé ${o.avis.corrige.score} · ${o.avis.corrige.recommandation}`, 'vert']);
  return el('div', { classe: 'badges' }, liste.map(([texte, couleur]) => el('span', { classe: `badge ${couleur}` }, texte)));
}

// --- Liste ---
const FILTRES = {
  toutes: () => true,
  scorees_sans_avis_corrige: o => o.analyse?.statut === 'ok' && !o.avis?.corrige,
  sans_avis: o => !avisRetenu(o),
  avec_avis: o => !!avisRetenu(o),
  expirees: o => !!o.offre_expiree,
};

// Filtres de la liste (lot C) : état, titre, entreprise, score Analyste ou mon avis ; cumulés, calculés dans la page,
// gardés dans chrome.storage.local d'une ouverture à l'autre.
const CLE_FILTRES = 'filtres_avis';
const CHAMPS_FILTRES = ['filtre', 'filtre-titre', 'filtre-entreprise', 'filtre-score-source', 'filtre-score-min', 'filtre-score-max'];
const VALEURS_DEFAUT = { 'filtre': 'toutes', 'filtre-score-source': 'analyste' };   // les autres : vide
let filtresPrets = false;   // pas d'enregistrement avant la relecture des filtres gardés

function sansAccents(texte) {
  return (texte || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim();
}

function valeurFiltre(id) {
  return document.getElementById(id).value;
}

function borne(id) {
  const v = valeurFiltre(id).trim();
  if (v === '') return null;
  const n = Number(v);
  return Number.isFinite(n) ? n : null;
}

// Mon avis : le corrigé, sinon l'aveugle (comme avisRetenu)
function scoreFiltre(o, source) {
  if (source === 'avis') return avisRetenu(o)?.score ?? null;
  return o.analyse?.statut === 'ok' ? (o.analyse.match_score ?? null) : null;
}

function passeFiltres(o) {
  if (!(FILTRES[valeurFiltre('filtre')] || FILTRES.toutes)(o)) return false;
  const titre = sansAccents(valeurFiltre('filtre-titre'));
  if (titre && !sansAccents(o.titre).includes(titre)) return false;
  const entreprise = sansAccents(valeurFiltre('filtre-entreprise'));
  if (entreprise && !sansAccents(o.entreprise).includes(entreprise)) return false;
  const min = borne('filtre-score-min');
  const max = borne('filtre-score-max');
  if (min === null && max === null) return true;
  const score = scoreFiltre(o, valeurFiltre('filtre-score-source'));   // sans score : écartée dès qu'une borne est saisie
  if (score === null) return false;
  return (min === null || score >= min) && (max === null || score <= max);
}

async function restaurerFiltres() {
  const { [CLE_FILTRES]: enregistres } = await chrome.storage.local.get(CLE_FILTRES);
  for (const id of CHAMPS_FILTRES) {
    const v = enregistres?.[id];
    if (typeof v === 'string') document.getElementById(id).value = v;
    if (document.getElementById(id).value === '' && VALEURS_DEFAUT[id]) document.getElementById(id).value = VALEURS_DEFAUT[id];
  }
}

function enregistrerFiltres() {
  if (!filtresPrets) return;
  chrome.storage.local.set({ [CLE_FILTRES]: Object.fromEntries(CHAMPS_FILTRES.map(id => [id, valeurFiltre(id)])) });
}

function surFiltre() {
  enregistrerFiltres();
  afficherListe();
}

function reinitialiserFiltres() {
  for (const id of CHAMPS_FILTRES) document.getElementById(id).value = VALEURS_DEFAUT[id] ?? '';
  surFiltre();
}

const filtresRestaures = restaurerFiltres()
  .catch(() => {})   // filtres gardés illisibles : valeurs par défaut
  .finally(() => { filtresPrets = true; });
for (const id of ['filtre-titre', 'filtre-entreprise', 'filtre-score-min', 'filtre-score-max']) {
  document.getElementById(id).addEventListener('input', surFiltre);
}
document.getElementById('filtre-score-source').addEventListener('change', surFiltre);
document.getElementById('filtre').addEventListener('change', enregistrerFiltres);   // l'affichage : écouteur plus bas
document.getElementById('reinitialiser').addEventListener('click', reinitialiserFiltres);

function afficherListe() {
  const choisi = idChoisi();
  const visibles = offres.filter(passeFiltres);
  document.getElementById('liste').replaceChildren(
    el('p', { classe: 'discret' }, `${visibles.length} offre(s) sur ${offres.length}`),
    ...visibles.map(o => el('a', {
      classe: `ligne${o.id_unique === choisi ? ' choisie' : ''}`,
      href: `#${encodeURIComponent(o.id_unique)}`,
    },
    el('div', { classe: 'titre' }, o.titre || '(sans titre)'),
    el('div', { classe: 'discret' }, [o.entreprise, o.capture?.site].filter(Boolean).join(' · ')),
    badges(o))),
  );
}

async function chargerListe() {
  offres = await appel('/offres');
  const avecAvis = offres.filter(avisRetenu).length;
  document.getElementById('etat').textContent = `${offres.length} offres capturées · ${avecAvis} avec avis`;
  const entreprises = [...new Set(offres.map(o => o.entreprise).filter(Boolean))].sort((a, b) => a.localeCompare(b, 'fr'));
  document.getElementById('entreprises').replaceChildren(...entreprises.map(e => el('option', { value: e })));
  await filtresRestaures;   // filtres gardés relus avant le premier affichage
  afficherListe();
}

// --- Fiche ---
function blocListe(titre, elements) {
  if (!elements || !elements.length) return null;
  return [el('h3', {}, titre), el('ul', {}, elements.map(e => el('li', {}, e)))];
}

function blocChamps(parser) {
  const lignes = Object.entries(LIBELLES_PARSER)
    .map(([cle, libelle]) => [libelle, parser?.[cle]])
    .filter(([, v]) => v !== null && v !== undefined && v !== '' && !(Array.isArray(v) && !v.length));
  if (!lignes.length) return null;
  return [el('h3', {}, 'Champs extraits'),
    el('dl', { classe: 'champs' }, lignes.map(([l, v]) => [el('dt', {}, l), el('dd', {}, Array.isArray(v) ? v.join(', ') : v)]))];
}

function formulaire(f) {
  const analyseVue = f.analyse?.statut === 'ok';
  const temps = analyseVue ? 'corrige' : 'aveugle';
  const depart = f.avis?.[temps] || f.avis?.aveugle || null;
  const score = depart?.score ?? f.analyse?.match_score ?? 50;
  const nom = `reco-${Date.now()}`;
  const recos = ['forte', 'moyenne', 'faible'].map(r => el('label', {},
    el('input', { type: 'radio', name: nom, value: r, checked: depart?.recommandation === r }), r));
  const curseur = el('input', { type: 'range', min: 0, max: 100, value: score });
  const nombre = el('input', { type: 'number', min: 0, max: 100, value: score });
  curseur.addEventListener('input', () => { nombre.value = curseur.value; });
  nombre.addEventListener('input', () => { curseur.value = nombre.value; });
  const commentaire = el('textarea', { placeholder: 'Commentaire (facultatif)', value: depart?.commentaire || '' });
  const retour = el('span', { classe: 'discret' });
  const bouton = el('button', { type: 'button' }, temps === 'corrige' ? 'Enregistrer l\'avis corrigé' : 'Enregistrer l\'avis');

  bouton.addEventListener('click', async () => {
    const choix = recos.map(l => l.querySelector('input')).find(i => i.checked);
    const valeur = Number(nombre.value);
    if (!choix) { retour.textContent = 'Choisir une recommandation.'; retour.className = 'erreur'; return; }
    if (!Number.isInteger(valeur) || valeur < 0 || valeur > 100) {
      retour.textContent = 'Score : entier de 0 à 100.'; retour.className = 'erreur'; return;
    }
    bouton.disabled = true;
    try {
      await appel('/avis', { method: 'POST', body: JSON.stringify({
        id_unique: f.id_unique, temps, recommandation: choix.value, score: valeur, commentaire: commentaire.value,
      }) });
      await chargerListe();
      await afficherFiche();
    } catch (e) {
      retour.textContent = e.message; retour.className = 'erreur';
      bouton.disabled = false;
    }
  });

  const aveugle = f.avis?.aveugle;
  return el('div', { classe: 'formulaire' },
    el('strong', {}, temps === 'corrige' ? 'Mon avis, après l\'analyse' : 'Mon avis (analyse pas encore faite : avis à l\'aveugle)'),
    temps === 'corrige' && aveugle
      ? el('span', { classe: 'discret' }, `Avis à l'aveugle du ${aveugle.date} : ${aveugle.score} · ${aveugle.recommandation}`
        + (aveugle.commentaire ? ` — « ${aveugle.commentaire} »` : ''))
      : null,
    el('div', { classe: 'recos' }, recos),
    el('div', { classe: 'score' }, curseur, nombre),
    commentaire,
    el('div', {}, bouton, ' ', retour));
}

// --- Onglets de la fiche : l'onglet choisi est gardé d'une offre à l'autre ; touches 1, 2, 3 ---
const ONGLETS = [['analyse', 'Analyse'], ['description', 'Description'], ['details', 'Détails']];
let ongletChoisi = null;   // null : Analyse si l'offre est analysée, sinon Description
let ficheCourante = null;

function contenuOnglet(f, onglet) {
  const an = f.analysis || {};
  const orientation = an.orientation || {};
  const ext = f.extracteur || {};
  if (onglet === 'analyse') {
    return [
      el('h3', {}, `Analyse : ${an.match_score} · ${an.recommendation}`),
      f.analyse.a_verifier?.length ? el('p', { classe: 'discret' }, `À vérifier : ${f.analyse.a_verifier.join(', ')}`) : null,
      orientation.angle ? [el('h3', {}, 'Angle de candidature'), el('p', {}, orientation.angle)] : null,
      blocListe('À mettre en avant', orientation.a_mettre_en_avant),
      blocListe('Points à préparer', orientation.points_a_preparer),
      blocListe('Points forts', an.strengths),
      blocListe('Écarts', an.gaps),
      blocListe('Différenciants', an.differentiators),
    ];
  }
  if (onglet === 'description') {
    return [
      el('h3', {}, `Description${f.source_description ? ` (${f.source_description})` : ''}`),
      f.description ? el('div', { classe: 'description' }, f.description) : el('p', { classe: 'discret' }, 'Aucune description.'),
    ];
  }
  const details = [
    f.offre_expiree ? el('p', { classe: 'erreur' }, `Offre expirée : « ${f.offre_expiree} »`) : null,
    ext.presentation_entreprise ? [el('h3', {}, 'Entreprise'), el('p', {}, ext.presentation_entreprise)] : null,
    blocChamps(f.parser),
  ].filter(Boolean);
  return details.length ? details : [el('p', { classe: 'discret' }, 'Aucun détail extrait.')];
}

function afficherOnglets() {
  const f = ficheCourante;
  const barre = document.getElementById('onglets');
  if (!f || !barre) return;
  const analyseOk = f.analyse?.statut === 'ok';
  let onglet = ongletChoisi || (analyseOk ? 'analyse' : 'description');
  if (onglet === 'analyse' && !analyseOk) onglet = 'description';   // choix gardé pour les offres suivantes
  barre.replaceChildren(
    ...ONGLETS.map(([cle, libelle], i) => el('button', {
      type: 'button',
      classe: `onglet${cle === onglet ? ' actif' : ''}`,
      disabled: cle === 'analyse' && !analyseOk,
      title: `Touche ${i + 1}`,
      onclick: () => { ongletChoisi = cle; afficherOnglets(); },
    }, libelle)),
    el('span', { classe: 'discret raccourci' }, 'touches 1 2 3'),
  );
  document.getElementById('contenu-onglet').replaceChildren(el('div', {}, contenuOnglet(f, onglet)));
}

function resumeAvis(f) {
  const c = f.avis?.corrige;
  const a = f.avis?.aveugle;
  if (c) return `Mon avis : corrigé ${c.score} · ${c.recommandation}`;
  if (a) return `Mon avis : à l'aveugle ${a.score} · ${a.recommandation}${f.analyse?.statut === 'ok' ? ', à corriger' : ''}`;
  return 'Mon avis : à donner';
}

async function afficherFiche() {
  const zone = document.getElementById('fiche');
  const id = idChoisi();
  afficherListe();
  if (!id) {
    ficheCourante = null;
    zone.replaceChildren(el('p', { classe: 'discret' }, 'Choisir une offre dans la liste.'));
    return;
  }
  let f;
  try {
    f = await appel('/fiche', { body: JSON.stringify({ id_unique: id }) });
  } catch (e) {
    ficheCourante = null;
    zone.replaceChildren(el('p', { classe: 'erreur' }, e.message));
    return;
  }
  ficheCourante = f;
  const ext = f.extracteur || {};
  zone.replaceChildren(el('div', {},   // el() écarte les blocs absents (replaceChildren écrirait « null »)
    el('h2', {}, f.titre || '(sans titre)'),
    el('div', { classe: 'discret' }, [f.entreprise, ext.lieu, f.capture?.site].filter(Boolean).join(' · ')),
    f.url ? el('a', { href: f.url, target: '_blank', rel: 'noopener noreferrer' }, 'Ouvrir l\'offre') : null,
    badges(f),
    el('details', { classe: 'bloc-avis', open: !f.avis?.corrige },   // replié une fois l'avis corrigé donné
      el('summary', {}, resumeAvis(f)),
      formulaire(f)),
    el('div', { id: 'onglets', classe: 'barre-onglets' }),
    el('div', { id: 'contenu-onglet' }),
  ));
  afficherOnglets();
}

document.addEventListener('keydown', e => {
  if (e.ctrlKey || e.altKey || e.metaKey) return;
  if (e.target instanceof Element && e.target.closest('textarea, select, input[type=number], input[type=text]')) return;
  const i = ['1', '2', '3'].indexOf(e.key);
  if (i < 0 || !ficheCourante) return;
  const bouton = document.querySelectorAll('#onglets .onglet')[i];
  if (bouton && !bouton.disabled) bouton.click();
});
document.getElementById('filtre').addEventListener('change', afficherListe);
window.addEventListener('hashchange', afficherFiche);
chargerListe()
  .then(afficherFiche)
  .catch(e => { document.getElementById('etat').textContent = e.message; });
