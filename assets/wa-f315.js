/* F315: Cloudflare Web Analytics. Public site identifier, not an API credential. */
(() => {
  'use strict';
  const config = Object.freeze({
    enabled: false, // Change only after GO, payload validation and exclusion of tests.
    verifierValidated: false, // Search URL changes require independent payload validation.
    token: 'e95e73c7fb984ba387fcc17e1efb8e2f'
  });
  const prefix = '/observatorio_de_integridad_cientifica/';
  const staticPages = new Set(['', 'index.html', 'alcance.html', 'metodologia.html']);
  const privacy = document.getElementById('oic-analytics-privacy');
  const toggle = document.getElementById('oic-analytics-toggle');
  const state = document.getElementById('oic-analytics-state');
  if (!config.enabled || !/^[a-f0-9]{32}$/i.test(config.token)) return;
  if (location.protocol !== 'https:' || location.hostname !== 'robertosotomayor4.github.io' ||
      !location.pathname.startsWith(prefix)) return;
  const page = location.pathname.slice(prefix.length);
  const isVerifier = page === 'verificador.html';
  if (!staticPages.has(page) && !isVerifier) return;
  const privacySignal = navigator.globalPrivacyControl === true || navigator.doNotTrack === '1' || window.doNotTrack === '1';
  let optedOut, internalTest;
  try {
    optedOut = localStorage.getItem('oic_analytics_optout') === '1';
    internalTest = sessionStorage.getItem('oic_analytics_test') === '1';
  } catch {
    // If privacy preferences cannot be consulted, fail closed.
    return;
  }
  let referrerQuery = false;
  if (document.referrer) {
    try { const r = new URL(document.referrer); referrerQuery = Boolean(r.search || r.hash); }
    catch { referrerQuery = true; }
  }
  const eligible = !location.search && !referrerQuery && !internalTest && (!isVerifier || config.verifierValidated);
  if (privacy && toggle && state) {
    privacy.hidden = false;
    state.textContent = privacySignal ? 'Se respeta tu preferencia de privacidad del navegador.'
      : optedOut ? 'La medición está desactivada en este navegador.'
      : !eligible ? 'Esta consulta no se incluye en la medición.'
      : 'La medición estadística está permitida en este navegador.';
    toggle.hidden = privacySignal;
    toggle.textContent = optedOut ? 'Permitir medición' : 'Excluir mis visitas';
    toggle.addEventListener('click', () => {
      try {
        if (optedOut) localStorage.removeItem('oic_analytics_optout');
        else localStorage.setItem('oic_analytics_optout', '1');
        location.reload();
      } catch { state.textContent = 'No se pudo guardar la preferencia. Usa los controles de privacidad de tu navegador.'; }
    });
  }
  if (!eligible || optedOut || privacySignal || document.getElementById('oic-wa-beacon')) return;
  const script = document.createElement('script');
  script.id = 'oic-wa-beacon';
  script.type = 'module';
  script.src = 'https://static.cloudflareinsights.com/beacon.min.js';
  script.referrerPolicy = 'no-referrer';
  script.setAttribute('data-cf-beacon', JSON.stringify({token: config.token, spa: false}));
  document.head.appendChild(script);
})();
