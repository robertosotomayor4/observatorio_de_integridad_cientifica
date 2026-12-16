"use strict";

const fs = require("fs");
const path = require("path");
const vm = require("vm");
const assert = require("assert");
const zlib = require("zlib");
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
const catalogPayload = readJson("data/catalog.json");
const catalog = new Map(catalogPayload.rows.map(row => {
  const record = Object.fromEntries(catalogPayload.fields.map((field, index) => [field, row[index]]));
  return [record.journal_id, record];
}));
const pilot = readJson("data/complementary/pilot_integrated.json").records;
const humans = JSON.parse(fs.readFileSync(path.join(root, "data", "human_reviews.json"), "utf8")).records;
function readJson(relative) {
  const target = path.join(root, relative);
  return fs.existsSync(target + ".gz") ? JSON.parse(zlib.gunzipSync(fs.readFileSync(target + ".gz"))) : fs.existsSync(target) ? JSON.parse(fs.readFileSync(target, "utf8")) : { records: {} };
}
function render(journalId) {
  const journal = catalog.get(journalId);
  assert(journal, `No existe ${journalId} en catálogo`);
  const detail = readJson(path.join("data", "details", `${journal.detail_chunk}.json`)).journals[journalId] || { events: [], sjr: [], incites: [], sources: [] };
  const core = readJson(path.join("data", "openalex_full", "core", `${journal.detail_chunk}.json`)).records[journalId] || null;
  const enriched = readJson(path.join("data", "openalex_full", "enriched", `${journal.detail_chunk}.json`)).records[journalId] || null;
  const complementary = { ...(pilot[journalId] || {}) };
  const openalex = context.activeOpenAlexRecord(core, enriched);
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
// A14.3: actual fixtures representing the data availability modes.
const examples = {};
for (const name of fs.readdirSync(path.join(root, "data", "openalex_full", "core"))) {
  if (!name.endsWith(".json.gz")) continue;
  for (const [id, record] of Object.entries(readJson(path.join("data", "openalex_full", "core", name.slice(0, -3))).records)) {
    let mode = record.integration_mode;
    if (mode === "R") mode += record.antecedent?.available ? "_with" : "_without";
    else if (["P", "F6"].includes(mode) && record.shared_source) mode += "_shared";
    examples[mode] ??= id;
  }
  if (["C","R_with","R_without","N","P","F6","P_shared","F6_shared"].every(k => examples[k])) break;
}
for (const [mode, phrase] of Object.entries({C:"Vínculo con alcance condicionado",R_with:"Correspondencia por confirmar",R_without:"Correspondencia por confirmar",N:"Sin correspondencia vigente",P:"Vínculo favorable con información básica disponible",F6_shared:"Fuente compartida en OpenAlex",P_shared:"Fuente compartida en OpenAlex"})) {
  assert(examples[mode], `Missing example ${mode}`);
  const html = render(examples[mode]);
  assert(html.includes(phrase), `${mode}: ${phrase}`);
  if (["C","R_with","R_without","N"].includes(mode)) {
    assert(!html.includes("Ver registro en OpenAlex"));
    assert(!html.includes("Documentos registrados"));
  }
  if (["C","R_with"].includes(mode)) assert(html.includes("Fecha de actualización del registro anterior"));
  if (["R_without","N"].includes(mode)) assert(!html.includes("Fecha de actualización del registro anterior"));
  if (["P","F6_shared","P_shared"].includes(mode)) assert(html.includes("Consulta exhaustiva pendiente"));
}
assert.strictEqual(context.activeOpenAlexRecord(null, {source_id:"S1",retracted_works:[{}]}), null);
const wrong = context.activeOpenAlexRecord({source:{id:"https://openalex.org/S1"},integration_mode:"F6",top:{topics:[]}}, {source_id:"S2",top:{topics:[{name:"Incorrecto"}]},retracted_works:[{}]});
assert(!JSON.stringify(wrong).includes("Incorrecto"));
assert(!wrong.retracted_works);
const shared = context.activeOpenAlexRecord({source:{id:"https://openalex.org/S1"},integration_mode:"F6",shared_source:true,retracted_works:[{doi:"10.1/test"}]},null);
assert.strictEqual(shared.retracted_works,null);
const emptyEvidence = context.automatedQualitativeSectionHtml({openalex:{integration_mode:"P"}},{});
assert(emptyEvidence.includes("Consulta de eventos editoriales pendiente"));
assert(!emptyEvidence.includes('section-result-badge positive'));
const crossrefEvidence = context.automatedQualitativeSectionHtml({openalex:{integration_mode:"F6"},crossref:{status:"complete_no_findings",events:[]}},{});
assert(crossrefEvidence.includes("Sin eventos prioritarios en las consultas realizadas. Búsqueda exhaustiva pendiente"));
assert(!crossrefEvidence.includes('section-result-badge positive'));
assert(!context.humanEvidenceCardHtml({url:"javascript:alert(1)\nhttps://example.org/\nhttps://example.org/"}).includes("javascript:"));
console.log("OK: modos C/R/N/P/F6 compartidos, reservas con/sin fecha, ausencia de afirmaciones favorables sin consulta, protección de identidad y enlaces.",JSON.stringify(examples));

// 140: fechas desconocidas al final; no inventar fecha de descontinuación.
const espacios = render("J07981015");
const time = espacios.match(/<div class="timeline">[\s\S]*?<!--never-->/)?.[0] || espacios.slice(espacios.indexOf('<div class="timeline">'), espacios.indexOf('<div class="timeline">')+9000);
assert(time.indexOf('Scopus · Inicio de cobertura') >= 0);
assert(time.indexOf('Scopus · Descontinuación') > time.indexOf('Scopus · Inicio de cobertura'));
assert(time.includes('Fecha no disponible'));
assert(time.includes('Fin de cobertura consignado: 2019'));
const dated = context.timelineHtml([{source:"DOAJ",event_type:"Added",event_date:"2025-10-29"},{source:"DOAJ",event_type:"Withdrawn",event_date:"2025-04-17"}]);
assert(dated.indexOf('Retiro') < dated.indexOf('Reincorporación'));
const unknown = context.timelineHtml([{source:"DOAJ",event_type:"Added",event_date:"2025-10-29"},{source:"DOAJ",event_type:"Withdrawn"}]);
assert(!unknown.includes('Reincorporación'));
assert(unknown.indexOf('Fecha no disponible') > unknown.indexOf('29 de octubre de 2025'));
assert(crossrefEvidence.includes('Consultar datos bibliométricos no equivale a buscar retractaciones.'));
assert(crossrefEvidence.includes('No encontrar eventos no demuestra su inexistencia ni avala a la revista.'));
console.log('OK 140: Espacios, DOAJ con fechas conocidas/desconocidas y advertencias.');
