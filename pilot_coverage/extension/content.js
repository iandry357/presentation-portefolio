// Pilote de couverture : sur Top Offres, signale la carte dont on ouvre le lien, et la liste des cartes affichées
// (liste de repli du popup). Lit les attributs data-* posés par TopOffreCard.tsx.
const DELAI_SCAN_MS = 1000;

function offreDeCarte(carte) {
  return {
    id_unique: carte.dataset.idUnique,
    titre: carte.dataset.titre || '',
    entreprise: carte.dataset.entreprise || '',
    source: carte.dataset.source || '',   // source du mart (data-source), relayée jusqu'à la capture
  };
}

function envoyer(message) {
  try {
    chrome.runtime.sendMessage(message);
  } catch {
    // extension rechargée : recharger la page Top Offres
  }
}

function surClic(evenement) {
  if (!(evenement.target instanceof Element)) return;
  const lien = evenement.target.closest('a[href]');
  const carte = lien?.closest('[data-id-unique]');
  if (!carte) return;
  envoyer({ type: 'clic_offre', offre: { ...offreDeCarte(carte), url_cliquee: lien.href } });
}

// --- Badges (état des offres lu par le service local, via background.js) ---
const CLASSE_BADGES = 'pc-badges';
const COULEURS = {
  gris: ['#f3f4f6', '#374151', '#d1d5db'],
  ambre: ['#fffbeb', '#92400e', '#fcd34d'],
  bleu: ['#eff6ff', '#1e40af', '#93c5fd'],
  vert: ['#ecfdf5', '#065f46', '#6ee7b7'],
  rouge: ['#fef2f2', '#991b1b', '#fca5a5'],
};

function jourCourt(jour) {
  const [, mois, j] = (jour || '').split('-');
  return j && mois ? `${j}/${mois}` : '';
}

function badges(e) {
  const liste = [];   // [texte, couleur, cliquable (ouvre la fiche)]
  const c = e.capture;
  const a = e.analyse;
  if (c) liste.push([`Capturé ${jourCourt(c.jour)}${c.nb_captures > 1 ? ` ×${c.nb_captures}` : ''}`, 'gris', true]);
  if (e.offre_expiree) liste.push([a?.a_surveiller ? '⚠ Expirée · à surveiller' : '⚠ Expirée', 'ambre', false]);
  if (a?.statut === 'ok' && a.match_score != null) {
    liste.push([`Scoré ${a.match_score} · ${a.recommendation}`, 'bleu', true]);
    if (a.a_rescorer) liste.push(['À rescorer', 'gris', false]);
  } else if (a?.statut === 'erreur') {
    liste.push(['Analyse en erreur', 'rouge', true]);
  } else if (a?.statut === 'sans_description') {
    liste.push(['Sans description', 'ambre', true]);
  } else if (a?.statut === 'description_indisponible'
    || (!a && c?.france_travail === 'injoignable')) {
    liste.push(['Description FT indisponible', 'ambre', true]);   // panne : retentée à chaque run ; « indisponible » : repli sur la page au run
  } else if (c) {
    liste.push(['En attente du run', 'gris', false]);
  }
  const avis = e.avis?.corrige || e.avis?.aveugle;
  if (avis) liste.push([`Avis ${avis.score} · ${avis.recommandation}${e.avis?.corrige ? '' : ' (aveugle)'}`, 'vert', true]);
  return liste;
}

function construireBadges(idUnique, liste) {
  const bloc = document.createElement('div');
  bloc.className = CLASSE_BADGES;
  bloc.style.cssText = 'display:flex;flex-wrap:wrap;gap:6px;padding-top:8px;border-top:1px dashed #e5e7eb;';
  for (const [texte, couleur, cliquable] of liste) {
    const [fond, encre, bord] = COULEURS[couleur];
    const badge = document.createElement(cliquable ? 'button' : 'span');
    badge.textContent = texte;
    badge.style.cssText = `font-size:12px;line-height:18px;padding:1px 8px;border-radius:9999px;background:${fond};`
      + `color:${encre};border:1px solid ${bord};${cliquable ? 'cursor:pointer;' : ''}`;
    if (cliquable) {
      badge.type = 'button';
      badge.title = 'Ouvrir la fiche (avis)';
      badge.addEventListener('click', evenement => {
        evenement.preventDefault();
        evenement.stopPropagation();
        envoyer({ type: 'ouvrir_avis', id_unique: idUnique });
      });
    }
    bloc.append(badge);
  }
  return bloc;
}

function poserBadges(etats) {
  for (const carte of document.querySelectorAll('[data-id-unique]')) {
    const id = carte.dataset.idUnique;
    const liste = etats[id] ? badges(etats[id]) : [];
    const signature = JSON.stringify(liste);
    const existant = carte.querySelector(`:scope > .${CLASSE_BADGES}`);
    if (existant?.dataset.signature === signature) continue;   // rien de changé : pas de réécriture
    existant?.remove();
    if (!liste.length) continue;
    const bloc = construireBadges(id, liste);
    bloc.dataset.signature = signature;
    carte.append(bloc);
  }
}

function rafraichirBadges() {
  const ids = [...document.querySelectorAll('[data-id-unique]')].map(c => c.dataset.idUnique);
  if (!ids.length) return;
  try {
    chrome.runtime.sendMessage({ type: 'etat_offres', ids }, reponse => {
      if (chrome.runtime.lastError || !reponse) return;
      if (reponse.erreur) {
        console.warn(`[pilote] badges indisponibles : ${reponse.erreur}`);
        return;
      }
      poserBadges(reponse.etats);
    });
  } catch {
    // extension rechargée : recharger la page Top Offres
  }
}

function scanner() {
  const offres = [...document.querySelectorAll('[data-id-unique]')].map(offreDeCarte);
  if (offres.length) envoyer({ type: 'cartes_vues', offres });
  rafraichirBadges();
}

function mutationPropre(m) {
  // Mutation causée par les badges eux-mêmes : ignorée (sinon chaque pose relancerait un scan)
  const noeuds = [...m.addedNodes, ...m.removedNodes];
  return noeuds.length > 0 && noeuds.every(n => n instanceof Element && n.classList.contains(CLASSE_BADGES));
}

document.addEventListener('click', surClic, true);
document.addEventListener('auxclick', surClic, true);   // clic molette (onglet en arrière-plan)
document.addEventListener('visibilitychange', () => {
  if (document.visibilityState === 'visible') rafraichirBadges();   // retour sur le Top après une capture
});

let minuteur = null;
new MutationObserver(mutations => {
  if (mutations.every(mutationPropre)) return;
  clearTimeout(minuteur);
  minuteur = setTimeout(scanner, DELAI_SCAN_MS);
}).observe(document.body, { childList: true, subtree: true });
scanner();