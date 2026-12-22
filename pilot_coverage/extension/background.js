// Pilote de couverture : rattache l'onglet ouvert depuis une carte du Top du jour à son offre (id_unique).
// État dans storage.session (le service worker peut être arrêté à tout moment) :
//   clics[ongletSource]  = dernière carte dont le lien a été cliqué
//   cibles[ongletSource] = dernier onglet ouvert depuis cet onglet, pas encore rattaché
//   onglets[ongletCible] = offre rattachée à l'onglet (lue par le popup)
// storage.local : offres_recentes (liste de repli du popup).

const DELAI_RAPPROCHEMENT_MS = 10000;   // écart maximal entre le clic et l'ouverture de l'onglet
const MAX_OFFRES_RECENTES = 100;

async function lire(cle) {
  const r = await chrome.storage.session.get(cle);
  return r[cle] || {};
}

async function rapprocher(source) {
  const clics = await lire('clics');
  const cibles = await lire('cibles');
  const clic = clics[source];
  const cible = cibles[source];
  if (!clic || !cible || Math.abs(clic.t - cible.t) > DELAI_RAPPROCHEMENT_MS) return;
  const onglets = await lire('onglets');
  onglets[cible.tabId] = { ...clic.offre, rattachement: 'onglet' };
  delete clics[source];
  delete cibles[source];
  await chrome.storage.session.set({ clics, cibles, onglets });
}

async function memoriserOffres(offres) {
  const { offres_recentes = [] } = await chrome.storage.local.get('offres_recentes');
  const vues = new Set(offres.map(o => o.id_unique));
  const liste = [...offres, ...offres_recentes.filter(o => !vues.has(o.id_unique))].slice(0, MAX_OFFRES_RECENTES);
  await chrome.storage.local.set({ offres_recentes: liste });
}

// Le clic (script de page) et l'ouverture de l'onglet (navigateur) arrivent dans un ordre quelconque :
// chacun est mémorisé, puis le rapprochement est tenté.
chrome.runtime.onMessage.addListener((message, expediteur) => {
  const source = expediteur.tab?.id;
  if (source === undefined) return;
  if (message.type === 'clic_offre') {
    (async () => {
      const clics = await lire('clics');
      clics[source] = { offre: message.offre, t: Date.now() };
      await chrome.storage.session.set({ clics });
      await rapprocher(source);
    })();
  } else if (message.type === 'cartes_vues') {
    memoriserOffres(message.offres);
  }
});

// Fourni même avec rel="noopener noreferrer" : onglet source, onglet créé ; l'identifiant reste stable après redirections
chrome.webNavigation.onCreatedNavigationTarget.addListener(async ({ sourceTabId, tabId }) => {
  const cibles = await lire('cibles');
  cibles[sourceTabId] = { tabId, t: Date.now() };
  await chrome.storage.session.set({ cibles });
  await rapprocher(sourceTabId);
});

chrome.tabs.onRemoved.addListener(async tabId => {
  const clics = await lire('clics');
  const cibles = await lire('cibles');
  const onglets = await lire('onglets');
  delete clics[tabId];
  delete cibles[tabId];
  delete onglets[tabId];
  await chrome.storage.session.set({ clics, cibles, onglets });
});