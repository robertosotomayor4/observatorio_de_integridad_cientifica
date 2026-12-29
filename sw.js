/* F271: network-only navigation. No persisted results, no background queries. */
'use strict';
const scope = new URL(self.registration.scope);
const pages = new Set(['', 'index.html', 'verificador.html', 'metodologia.html', 'alcance.html']);
const offline = '<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="theme-color" content="#071e33"><title>Sin conexión · Observatorio de Integridad Científica</title><style>body{margin:0;background:#f7f6f2;color:#071e33;font:1rem/1.6 system-ui,sans-serif}main{max-width:38rem;margin:12vh auto;padding:1.5rem}h1{line-height:1.2}a{display:inline-block;color:#fff;background:#071e33;padding:.65rem 1rem;border-radius:.4rem;text-decoration:none}a:focus-visible{outline:3px solid #087da0;outline-offset:4px}</style></head><body><main><p>Observatorio de Integridad Científica</p><h1>Sin conexión</h1><p>Conéctese a internet para consultar las revistas y acceder a los datos vigentes. No se muestran fichas almacenadas.</p><a href="">Volver a intentar</a></main></body></html>';
self.addEventListener('activate', event => event.waitUntil(self.clients.claim()));
self.addEventListener('fetch', event => {
  const request = event.request;
  if (request.method !== 'GET' || request.mode !== 'navigate') return;
  const url = new URL(request.url);
  if (url.origin !== scope.origin || !url.pathname.startsWith(scope.pathname)) return;
  if (!pages.has(url.pathname.slice(scope.pathname.length))) return;
  event.respondWith(fetch(request, {cache: 'no-store'}).catch(() => new Response(offline, {
    status: 503,
    headers: {
      'Content-Type': 'text/html; charset=utf-8',
      'Cache-Control': 'no-store',
      'Content-Security-Policy': "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"
    }
  })));
});
