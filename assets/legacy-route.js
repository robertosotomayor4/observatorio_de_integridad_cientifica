/* Keep existing incoming journal/search URLs functional. Own-origin fixed destination. */
(() => {
  const incoming = new URL(location.href);
  if (incoming.searchParams.get("j") || incoming.searchParams.get("q")) {
    const target = new URL("verificador.html", incoming);
    target.search = incoming.search;
    target.hash = incoming.hash;
    location.replace(target.href);
  }
})();
