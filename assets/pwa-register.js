/* F271: optional, project-scoped PWA; the website works without it. */
(() => {
  if (!window.isSecureContext || !('serviceWorker' in navigator)) return;
  const worker = new URL('../sw.js', document.currentScript.src);
  navigator.serviceWorker.register(worker, {
    scope: new URL('./', worker).href,
    updateViaCache: 'none'
  }).catch(error => console.warn('OIC: PWA no disponible.', error));
})();
