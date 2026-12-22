// Pilote de couverture : saisie du jeton partagé avec le service local (storage.local de l'extension).
const champ = document.getElementById('jeton');
const etat = document.getElementById('etat');

chrome.storage.local.get('jeton').then(({ jeton }) => {
  etat.textContent = jeton ? 'Jeton enregistré.' : 'Aucun jeton enregistré.';
});

document.getElementById('enregistrer').addEventListener('click', async () => {
  const jeton = champ.value.trim();
  if (!jeton) {
    etat.textContent = "Jeton vide : rien d'enregistré.";
    return;
  }
  await chrome.storage.local.set({ jeton });
  champ.value = '';
  etat.textContent = 'Jeton enregistré.';
});