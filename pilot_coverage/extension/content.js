// Pilote de couverture : sur Top Offres, signale la carte dont on ouvre le lien, et la liste des cartes affichées
// (liste de repli du popup). Lit les attributs data-* posés par TopOffreCard.tsx.
const DELAI_SCAN_MS = 1000;

function offreDeCarte(carte) {
  return {
    id_unique: carte.dataset.idUnique,
    titre: carte.dataset.titre || '',
    entreprise: carte.dataset.entreprise || '',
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

function scanner() {
  const offres = [...document.querySelectorAll('[data-id-unique]')].map(offreDeCarte);
  if (offres.length) envoyer({ type: 'cartes_vues', offres });
}

document.addEventListener('click', surClic, true);
document.addEventListener('auxclick', surClic, true);   // clic molette (onglet en arrière-plan)

let minuteur = null;
new MutationObserver(() => {
  clearTimeout(minuteur);
  minuteur = setTimeout(scanner, DELAI_SCAN_MS);
}).observe(document.body, { childList: true, subtree: true });
scanner();