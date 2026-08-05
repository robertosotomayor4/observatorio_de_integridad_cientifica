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

const dependency = context.jifDependencyMetric({
  jif_current: 2.5,
  jif_without_self: 1.3,
  jif_self_dependency: 0.48,
  jif_self_signal: "Moderate",
});
assert.strictEqual(dependency.label, "Dependencia del JIF respecto de autocitas");
assert.strictEqual(dependency.value, "48.0 %");
assert(dependency.note.includes("JIF reportado: 2.5"));
assert(dependency.note.includes("JIF sin autocitas: 1.3"));

assert.strictEqual(
  context.cleanEditorialDisplayTitle("RETRACTED ARTICLE: Example title"),
  "Example title"
);
assert.strictEqual(
  context.cleanEditorialDisplayTitle("Expression of concern: Example title"),
  "Example title"
);

// Regression: human_reviews.json is the only public authority for human review.
const legacyMonitorReview = context.effectiveHumanReview({
  qualitative_review_status: "Completed",
  qualitative_review_result: "Monitor",
  review_date: "2026-06-13",
}, null);
assert.strictEqual(legacyMonitorReview.status, "No iniciado");
assert.strictEqual(legacyMonitorReview.review_date, "");
const explicitHumanReview = {
  status: "En proceso",
  result: "",
  review_date: "2026-08-01",
  evidence: [],
};
assert.strictEqual(context.effectiveHumanReview({}, explicitHumanReview), explicitHumanReview);
const cardWithReason = context.automatedFindingCardHtml({
  tone: "high",
  type: "Retractación",
  title: "RETRACTED ARTICLE: Example title",
  date: "2021-08-17",
  source: "Retraction Watch / Crossref",
  workDoi: "10.1000/example",
  noticeDoi: "10.1000/notice",
  reason: "  Motivo verificado   con espacios.  ",
  url: "https://doi.org/10.1000/notice",
});
assert(cardWithReason.includes("Motivo comunicado"));
assert(cardWithReason.includes("Motivo verificado con espacios."));

assert(cardWithReason.includes("Fecha del aviso"));
// Regression: single-record events use event date, not notice date.
const singleRecordCard = context.automatedFindingCardHtml({
  tone: "high",
  type: "Retiro",
  title: "WITHDRAWN: Example title",
  date: "2023-04",
  source: "Editorial / Crossref",
  workDoi: "10.1000/single-record",
  noticeDoi: "",
  reason: "",
  url: "https://doi.org/10.1000/single-record",
});
assert(singleRecordCard.includes("Fecha del evento"));
assert(!singleRecordCard.includes("Fecha del aviso"));
const cardWithoutReason = context.automatedFindingCardHtml({
  tone: "high",
  type: "Retractación",
  title: "Example title",
  source: "Crossref",
  reason: "   ",
});
assert(!cardWithoutReason.includes("Motivo comunicado"));

const oa = context.openAlexComplementaryEvaluationHtml({
  production_by_year: [],
  top: {},
  retracted_works: [],
}, { incomplete: false });
assert(oa.includes("Este estado se refiere únicamente a la consulta mediante OpenAlex"));
assert(oa.includes("Crossref, Retraction Watch o fuentes editoriales"));

const historicalJournal = {
  scopus_status: "Inactive",
  scopus_coverage: "2010-2023",
  wos_status: "Historical",
  doaj_status: "Not indexed",
  production_persistent_years: 1,
  production_persistence_status: "Single-year signal",
};
const historicalDetail = {
  sjr: [
    { year: 2019, total_docs_year: 11 },
    { year: 2020, total_docs_year: 25 },
    { year: 2021, total_docs_year: 143 },
    { year: 2022, total_docs_year: 163 },
    { year: 2023, total_docs_year: 61 },
  ],
  incites: [
    { year: 2016, wos_documents: 12 },
    { year: 2017, wos_documents: 6 },
  ],
};
const historicalPersistence = context.scimagoPersistenceMetric(historicalJournal, historicalDetail);
assert.strictEqual(historicalPersistence.label, "Expansión histórica de la producción");
assert.strictEqual(historicalPersistence.value, "2021–2022");
assert(historicalPersistence.note.includes("se mantuvo en un nivel elevado hasta 2022"));
assert(historicalPersistence.note.includes("En 2023, la producción descendió a 61 documentos"));
assert(historicalPersistence.note.includes("no constituye una evaluación del periodo actual"));

const historicalOpenAlex = {
  production_by_year: [
    { year: 2018, works_count: 4 },
    { year: 2019, works_count: 11 },
    { year: 2020, works_count: 26 },
    { year: 2021, works_count: 166 },
    { year: 2022, works_count: 163 },
    { year: 2023, works_count: 70 },
  ],
  top: {},
  retracted_works: [],
};
const historicalAssessment = context.openAlexCoverageAssessment(historicalOpenAlex, historicalJournal, historicalDetail);
assert.strictEqual(historicalAssessment.incomplete, false);
assert.strictEqual(historicalAssessment.historicalOnly, true);
const historicalOpenAlexHtml = context.openAlexComplementaryEvaluationHtml(historicalOpenAlex, historicalAssessment);
assert(historicalOpenAlexHtml.includes("Producción histórica OpenAlex 2023"));
assert(historicalOpenAlexHtml.includes("70 documentos"));
assert(historicalOpenAlexHtml.includes("2.69 veces"));
assert(historicalOpenAlexHtml.includes("Cobertura histórica OpenAlex"));
assert(historicalOpenAlexHtml.includes("Serie histórica disponible"));

const currentOpenAlex = {
  production_by_year: [
    { year: 2020, works_count: 100 },
    { year: 2021, works_count: 110 },
    { year: 2022, works_count: 120 },
    { year: 2023, works_count: 130 },
    { year: 2024, works_count: 140 },
    { year: 2025, works_count: 150 },
  ],
  top: {},
  retracted_works: [],
};
const currentOpenAlexHtml = context.openAlexComplementaryEvaluationHtml(currentOpenAlex, { incomplete: false, historicalOnly: false });
assert(currentOpenAlexHtml.includes("Producción OpenAlex 2025"));
assert(currentOpenAlexHtml.includes("150 documentos"));
assert(currentOpenAlexHtml.includes("El valor equivale a"));
assert(!currentOpenAlexHtml.includes("Producción histórica OpenAlex 2025"));

const thirteenConsecutiveYears = Array.from({ length: 13 }, (_, index) => ({
  year: 2013 + index,
  works_count: 20 + index,
}));
const consecutiveNarrative = context.openAlexNarrative(thirteenConsecutiveYears, null);
assert(consecutiveNarrative.includes("cinco años completos más recientes"));
assert(!consecutiveNarrative.includes("No se dispone de dos periodos consecutivos"));

const thirteenNonConsecutiveYears = thirteenConsecutiveYears.map((item, index) => (
  index === 5 ? { ...item, year: 2008 } : item
));
const nonConsecutiveNarrative = context.openAlexNarrative(thirteenNonConsecutiveYears, null);
assert(nonConsecutiveNarrative.includes("No se dispone de dos periodos consecutivos"));

console.log("OK: dependencia del JIF, títulos, motivos, persistencia histórica y alcance de OpenAlex verificados.");
