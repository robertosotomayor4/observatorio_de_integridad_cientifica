"use strict";

const fs = require("fs");
const path = require("path");
const vm = require("vm");
const assert = require("assert");
const root = path.resolve(__dirname, "..");
const source = fs.readFileSync(path.join(root, "assets", "app.js"), "utf8");
const context = {
  console,
  document: { addEventListener() {}, querySelector() { return null; } },
  window: { location: { hostname: "example.org" }, scrollTo() {} },
  location: { protocol: "https:", hostname: "example.org", href: "https://example.org/", search: "" },
  history: { replaceState() {} },
  fetch: async () => ({ ok: false }),
  URL,
  URLSearchParams,
  Intl,
  Response,
  DecompressionStream: undefined,
  CSS: { escape(value) { return String(value); } },
  setTimeout,
  clearTimeout,
};
vm.createContext(context);
vm.runInContext(source, context, { filename: "assets/app.js" });
const catalogPayload = JSON.parse(fs.readFileSync(path.join(root, "data", "catalog.json"), "utf8"));
const catalog = new Map(catalogPayload.rows.map(row => {
  const record = Object.fromEntries(catalogPayload.fields.map((field, index) => [field, row[index]]));
  return [record.journal_id, record];
}));
const pilot = JSON.parse(fs.readFileSync(path.join(root, "data", "complementary", "pilot_integrated.json"), "utf8")).records;
const humans = JSON.parse(fs.readFileSync(path.join(root, "data", "human_reviews.json"), "utf8")).records;
function readJson(relative) {
  const target = path.join(root, relative);
  return fs.existsSync(target) ? JSON.parse(fs.readFileSync(target, "utf8")) : { records: {} };
}
function render(journalId) {
  const journal = catalog.get(journalId);
  assert(journal, `No existe ${journalId} en catálogo`);
  const detail = readJson(path.join("data", "details", `${journal.detail_chunk}.json`)).journals[journalId] || { events: [], sjr: [], incites: [], sources: [] };
  const core = readJson(path.join("data", "openalex_full", "core", `${journal.detail_chunk}.json`)).records[journalId] || null;
  const enriched = readJson(path.join("data", "openalex_full", "enriched", `${journal.detail_chunk}.json`)).records[journalId] || null;
  const complementary = { ...(pilot[journalId] || {}) };
  const openalex = context.mergeOpenAlexRecords(complementary.openalex, core, enriched);
  if (openalex) complementary.openalex = openalex;
  return context.journalHtml(journal, detail, Object.keys(complementary).length ? complementary : null, humans[journalId] || null);
}
// Approved completed reviews: public summary, evidence and independent links.
function assertCompletedNoFindings(journalId, html, expectedLinks) {
  const record = humans[journalId];
  assert.strictEqual(record.status, "Culminada");
  assert.strictEqual(record.result, "Sin hallazgos");
  assert(html.includes('<span class="section-result-badge positive">Sin hallazgos</span>'));
  assert(html.includes('<strong>Revisión humana:</strong> Sin hallazgos'));
  const section = html.match(/<section class="journal-section qualitative-human-section">[\s\S]*?<\/section>/)[0];
  assert(section.includes("Conclusión de la revisión humana"));
  assert(section.includes(context.multilineHtml(record.public_summary)));
  assert.strictEqual((section.match(/class="human-evidence-card"/g) || []).length, 2);
  const links = [...section.matchAll(/<a href="([^"]+)"/g)].map(match => match[1]);
  assert.strictEqual(links.length, expectedLinks);
  assert.deepStrictEqual(links, record.evidence.flatMap(item =>
    item.url.split(/\r?\n/).map(url => context.escapeHtml(url.trim()))));
  assert(!section.includes("No iniciado"));
}
const acta = render("J00015385");
assert(acta.includes("Se localizaron 2 eventos editoriales prioritarios: 1 retractación y 1 expresión de preocupación"));
assert(acta.includes("Usefulness of real-time three-dimensional echocardiography"));
assert.strictEqual((acta.match(/class="automated-finding high"/g) || []).length, 2);
assert(!acta.includes("No iniciado No iniciado"));
assertCompletedNoFindings("J00015385", acta, 9);
const currentProblems = render("J00113840");
assert(currentProblems.includes("Se localizaron 5 eventos editoriales prioritarios"));
assert.strictEqual((currentProblems.match(/class="automated-finding high"/g) || []).length, 5);
// Regression: automated priority does not start a human review.
assert(currentProblems.includes("<strong>No iniciado</strong>"));
assert(!currentProblems.includes("<strong>En proceso</strong>"));
assert(currentProblems.includes("<dt>Fecha del aviso</dt>"));
assert(currentProblems.includes("<dt>Fecha del evento</dt>"));
const biotech = render("J2190572X");
// Regression: legacy catalog fields cannot replace an explicit human review record.
assert(biotech.includes('<span class="section-result-badge neutral">No iniciado</span>'));
assert(biotech.includes("<strong>No iniciado</strong>"));
assert(!biotech.includes("Sin hallazgos en la revisión humana"));
assert(!biotech.includes("No iniciado No iniciado"));

const zygote = render("J09671994");
assertCompletedNoFindings("J09671994", zygote, 5);

const f452 = render("J20133294");
assert(f452.includes("No requiere por ahora"));

const civil = render("J23321091");
assert(civil.includes("Revista observada"));
assert(civil.includes("Conclusión de la revisión humana"));
console.log("OK: seis fichas representativas renderizadas sin duplicaciones ni pérdida de estados.");
