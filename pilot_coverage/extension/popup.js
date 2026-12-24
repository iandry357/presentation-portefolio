// Pilote de couverture : popup « Capturer ». Offre rattachée à l'onglet actif (sinon choix dans la liste de repli),
// HTML rendu de la page, envoi au service local.
const URL_SERVICE = 'http://127.0.0.1:8765/captures';
const MAX_CHOIX = 50;

const el = id => document.getElementById(id);
let onglet = null;
let offreRattachee = null;

function afficher(texte, classe = '') {
  el('resultat').textContent = texte;
  el('resultat').className = classe;
}

function ligne(texte, classe) {
  const div = document.createElement('div');
  div.textContent = texte;
  div.className = classe;
  return div;
}

// Retour du service : enregistrement, puis résumé de l'extraction (erreur > expirée > à vérifier > ok).
function afficherCapture(corps, rattachement) {
  const x = corps.extraction || {};
  const longueur = (x.longueur_description ?? 0).toLocaleString('fr-FR');
  let detail;
  if (x.statut === 'erreur') {
    detail = ligne(`✗ Extraction en erreur : ${x.erreur}`, 'erreur');
  } else if (x.offre_expiree) {
    detail = ligne(`⚠ Offre expirée : « ${x.offre_expiree} »`, 'alerte');
  } else if (x.statut === 'vide' || x.a_verifier) {
    detail = ligne(`⚠ À vérifier : ${longueur} caractères (${x.source_description || 'aucune source'})`, 'alerte');
  } else {
    detail = ligne(`Description : ${longueur} caractères (${x.source_description})`, 'ok');
  }
  el('resultat').className = '';
  el('resultat').replaceChildren(ligne(`✓ Enregistrée (${rattachement})`, 'ok'), detail);
}

async function initialiser() {
  [onglet] = await chrome.tabs.query({ active: true, currentWindow: true });
  const { onglets = {} } = await chrome.storage.session.get('onglets');
  offreRattachee = onglets[onglet.id] || null;
  if (offreRattachee) {
    el('rattachement').textContent = `Rattachée : ${offreRattachee.titre} — ${offreRattachee.entreprise}`
      + (offreRattachee.capturee ? ' (déjà capturée)' : '');
  } else {
    el('rattachement').textContent = 'Onglet non rattaché à une carte du Top du jour.';
    const { offres_recentes = [] } = await chrome.storage.local.get('offres_recentes');
    const choix = el('choix');
    choix.append(new Option('— Aucune offre (capture sans rattachement) —', ''));
    for (const o of offres_recentes.slice(0, MAX_CHOIX)) {
      choix.append(new Option(`${o.titre} — ${o.entreprise}`, o.id_unique));
    }
    el('repli').hidden = false;
  }
  el('capturer').disabled = false;
}

async function offreChoisie() {
  if (offreRattachee) return { offre: offreRattachee, rattachement: 'onglet' };
  const id = el('choix').value;
  const { offres_recentes = [] } = await chrome.storage.local.get('offres_recentes');
  const offre = offres_recentes.find(o => o.id_unique === id) || null;
  return { offre, rattachement: offre ? 'choix_manuel' : 'aucun' };
}

async function marquerCapturee(offre, rattachement) {
  if (!offre) return;
  const { onglets = {} } = await chrome.storage.session.get('onglets');
  onglets[onglet.id] = { ...offre, rattachement, capturee: true };
  await chrome.storage.session.set({ onglets });
}

async function capturer() {
  el('capturer').disabled = true;
  afficher('Capture en cours…');
  try {
    const { jeton } = await chrome.storage.local.get('jeton');
    if (!jeton) throw new Error('Jeton absent : le renseigner dans les options.');
    const [{ result: html }] = await chrome.scripting.executeScript({
      target: { tabId: onglet.id },
      func: () => {
        // HTML rendu, shadow DOM ouvert compris (descriptions affichées par des composants web, ex. France Travail)
        const racines = [];
        const parcourir = noeud => {
          for (const element of noeud.querySelectorAll('*')) {
            if (element.shadowRoot) {
              racines.push(element.shadowRoot);
              parcourir(element.shadowRoot);
            }
          }
        };
        parcourir(document);
        return document.documentElement.getHTML
          ? document.documentElement.getHTML({ shadowRoots: racines })
          : document.documentElement.outerHTML;
      },
    });
    const { offre, rattachement } = await offreChoisie();
    let reponse;
    try {
      reponse = await fetch(URL_SERVICE, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Jeton-Capture': jeton },
        body: JSON.stringify({
          html,
          url_finale: onglet.url,
          titre_onglet: onglet.title,
          id_unique: offre?.id_unique ?? null,
          rattachement,
          titre_carte: offre?.titre ?? null,
          entreprise_carte: offre?.entreprise ?? null,
          url_cliquee: offre?.url_cliquee ?? null,
          navigateur: navigator.userAgent,
        }),
      });
    } catch {
      throw new Error('Service local injoignable : lancer service_capture.bat.');
    }
    const corps = await reponse.json();
    if (!reponse.ok) {
      throw new Error(`Refusée (${reponse.status}) : ${corps.motif || JSON.stringify(corps.detail) || 'cause inconnue'}`);
    }
    afficherCapture(corps, rattachement);
    await marquerCapturee(offre, rattachement);
  } catch (e) {
    afficher(e.message, 'erreur');
  } finally {
    el('capturer').disabled = false;
  }
}

el('capturer').addEventListener('click', capturer);
el('options').addEventListener('click', e => {
  e.preventDefault();
  chrome.runtime.openOptionsPage();
});
initialiser().catch(e => afficher(e.message, 'erreur'));