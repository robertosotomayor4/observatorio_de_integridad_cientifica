/* Optional install UX, no analytics, no changes to SW or caches. */
(() => {
  'use strict';
  const button = document.getElementById('f312Install');
  const status = document.getElementById('f312InstallStatus');
  if (!button || !status) return;
  let deferred = null;
  const installed = () => window.matchMedia('(display-mode: standalone)').matches || navigator.standalone === true;
  if (installed()) status.textContent = 'Estás utilizando el Observatorio como aplicación.';
  window.addEventListener('beforeinstallprompt', event => {
    if (installed()) return;
    event.preventDefault();
    deferred = event;
    button.hidden = false;
  });
  button.addEventListener('click', async () => {
    if (!deferred) return;
    const event = deferred;
    deferred = null;
    button.hidden = true;
    try {
      await event.prompt();
      const result = await event.userChoice;
      status.textContent = result.outcome === 'accepted'
        ? 'Confirma la instalación según las indicaciones de tu dispositivo.'
        : 'Puedes instalarlo más adelante desde las opciones del navegador.';
    } catch {
      status.textContent = 'Utiliza las instrucciones de instalación de tu dispositivo.';
    }
  });
  window.addEventListener('appinstalled', () => {
    deferred = null;
    button.hidden = true;
    status.textContent = 'El navegador ha confirmado la instalación.';
  });
})();
