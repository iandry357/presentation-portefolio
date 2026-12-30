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

// Offre France Travail (lot B) : description lue dans BigQuery ou l'API, à la place de l'extraction de la page.
function ligneFranceTravail(ft) {
  const longueur = (ft.longueur_description ?? 0).toLocaleString('fr-FR');
  if (ft.statut === 'bigquery') return ligne(`Description France Travail : ${longueur} caractères (collecte BigQuery)`, 'ok');
  if (ft.statut === 'api') return ligne(`Description France Travail : ${longueur} caractères (API France Travail)`, 'ok');
  if (ft.statut === 'indisponible') {
    return ligne('⚠ Description France Travail absente de la collecte et de l\'API : analyse sur le texte de la page au prochain run', 'alerte');
  }
  return ligne(`⚠ BigQuery et API France Travail injoignables : nouvel essai au prochain run`
    + (ft.erreurs?.length ? ` (${ft.erreurs[0]})` : ''), 'alerte');
}

// Retour du service : enregistrement, puis résumé de l'extraction (erreur > expirée > règle en échec > à vérifier > ok).
// Offre France Travail non trouvée (BigQuery, API) : la page sert au run, alerte si sa règle a échoué.
function afficherCapture(corps, rattachement) {
  const x = corps.extraction || {};
  const longueur = (x.longueur_description ?? 0).toLocaleString('fr-FR');
  const details = [];
  if (corps.france_travail) {
    details.push(ligneFranceTravail(corps.france_travail));
    if (!['bigquery', 'api'].includes(corps.france_travail.statut) && x.regle_en_echec) {
      details.push(ligne('⚠ Description absente de la page capturée : recharger la page, attendre l\'affichage de la '
        + 'description et recapturer, ou capturer sur le site du partenaire', 'alerte'));
    }
  } else if (x.statut === 'erreur') {
    details.push(ligne(`✗ Extraction en erreur : ${x.erreur}`, 'erreur'));
  } else if (x.offre_expiree) {
    details.push(ligne(`⚠ Offre expirée : « ${x.offre_expiree} »`, 'alerte'));
  } else if (x.regle_en_echec) {
    details.push(ligne(`⚠ Règle du site en échec : ${longueur} caractères (${x.source_description || 'aucune source'}) : `
      + 'recharger la page puis recapturer', 'alerte'));
  } else if (x.statut === 'vide' || x.a_verifier) {
    details.push(ligne(`⚠ À vérifier : ${longueur} caractères (${x.source_description || 'aucune source'})`, 'alerte'));
  } else {
    details.push(ligne(`Description : ${longueur} caractères (${x.source_description})`, 'ok'));
  }
  el('resultat').className = '';
  el('resultat').replaceChildren(ligne(`✓ Enregistrée (${rattachement})`, 'ok'), ...details);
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
          source: offre?.source || null,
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

// --- Avis à l'aveugle : affiché dès que l'onglet est marqué capturé (marquerCapturee), ou à l'ouverture du popup
// sur un onglet déjà capturé. Envoyé au service (POST /avis, temps « aveugle ») ; corrigé ensuite dans avis.html.
const URL_AVIS = 'http://127.0.0.1:8765/avis';

function afficherFormulaireAvis(offre) {
  const zone = el('avis');
  if (!offre?.id_unique || !zone.hidden) return;
  const recos = ['forte', 'moyenne', 'faible'].map(r => {
    const label = document.createElement('label');
    const radio = Object.assign(document.createElement('input'), { type: 'radio', name: 'reco', value: r });
    label.append(radio, r);
    return label;
  });
  const curseur = Object.assign(document.createElement('input'), { type: 'range', min: 0, max: 100, value: 50 });
  const nombre = Object.assign(document.createElement('input'), { type: 'number', min: 0, max: 100, value: 50 });
  curseur.addEventListener('input', () => { nombre.value = curseur.value; });
  nombre.addEventListener('input', () => { curseur.value = nombre.value; });
  const commentaire = Object.assign(document.createElement('textarea'), { placeholder: 'Commentaire (facultatif)' });
  const bouton = Object.assign(document.createElement('button'), { type: 'button', textContent: 'Enregistrer mon avis' });
  const retour = ligne('', 'discret');

  bouton.addEventListener('click', async () => {
    const choix = recos.map(l => l.querySelector('input')).find(i => i.checked);
    const score = Number(nombre.value);
    if (!choix) { retour.textContent = 'Choisir une recommandation.'; retour.className = 'erreur'; return; }
    if (!Number.isInteger(score) || score < 0 || score > 100) {
      retour.textContent = 'Score : entier de 0 à 100.'; retour.className = 'erreur'; return;
    }
    bouton.disabled = true;
    try {
      const { jeton } = await chrome.storage.local.get('jeton');
      const reponse = await fetch(URL_AVIS, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Jeton-Capture': jeton || '' },
        body: JSON.stringify({ id_unique: offre.id_unique, temps: 'aveugle', recommandation: choix.value, score,
                               commentaire: commentaire.value }),
      });
      const corps = await reponse.json();
      if (!reponse.ok) throw new Error(`Refusé (${reponse.status}) : ${corps.motif || JSON.stringify(corps.detail)}`);
      retour.textContent = `✓ Avis enregistré : ${score} · ${choix.value}`;
      retour.className = 'ok';
    } catch (e) {
      retour.textContent = e.message.startsWith('Refusé') ? e.message : 'Service local injoignable.';
      retour.className = 'erreur';
    } finally {
      bouton.disabled = false;
    }
  });

  const recosBloc = Object.assign(document.createElement('div'), { className: 'recos' });
  recosBloc.append(...recos);
  const scoreBloc = Object.assign(document.createElement('div'), { className: 'score' });
  scoreBloc.append(curseur, nombre);
  const formulaire = Object.assign(document.createElement('div'), { className: 'formulaire' });
  formulaire.append(ligne('Mon avis (à l\'aveugle)', ''), recosBloc, scoreBloc, commentaire, bouton, retour);
  zone.replaceChildren(formulaire);
  zone.hidden = false;
}

chrome.storage.onChanged.addListener((changements, espace) => {
  if (espace !== 'session' || !changements.onglets || !onglet) return;
  const offre = changements.onglets.newValue?.[onglet.id];
  if (offre?.capturee) afficherFormulaireAvis(offre);
});

el('capturer').addEventListener('click', capturer);
el('options').addEventListener('click', e => {
  e.preventDefault();
  chrome.runtime.openOptionsPage();
});
initialiser()
  .then(() => { if (offreRattachee?.capturee) afficherFormulaireAvis(offreRattachee); })
  .catch(e => afficher(e.message, 'erreur'));