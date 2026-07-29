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
  window: { location: { hostname: "localhost" }, scrollTo() {} },
  location: { protocol: "http:", hostname: "localhost", href: "http://localhost/", search: "" },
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

const integrated = JSON.parse(fs.readFileSync(path.join(root, "data", "complementary", "pilot_integrated.json"), "utf8")).records;

function stats(journalId) {
  return context.automatedPriorityStats(integrated[journalId]);
}

const acta = stats("J00015385");
assert.strictEqual(acta.total, 2, "Acta Cardiologica debe tener dos eventos prioritarios");
assert.strictEqual(acta.counts.retraction, 1);
assert.strictEqual(acta.counts.expression_of_concern, 1);

const actaFindings = context.collectAutomatedFindings(integrated.J00015385, {});
assert.strictEqual(actaFindings.length, 2);
assert(actaFindings.some(item => item.type === "Expresión de preocupación"));
assert(actaFindings.some(item => item.workDoi === "10.1080/00015385.2020.1800963"));

const currentProblems = stats("J00113840");
assert.strictEqual(currentProblems.total, 5, "La retractación duplicada entre Crossref y OpenAlex debe contarse una sola vez");
assert.deepStrictEqual(
  JSON.parse(JSON.stringify(currentProblems.counts)),
  { removal: 1, retraction: 1, withdrawal: 3 }
);

const fixture = {
  crossref: {
    events: [{
      event_type: "addendum",
      severity: "informational",
      notice_title: "Expresion of concern",
      notice_doi: "10.1000/notice",
      work_doi: "10.1000/work",
      notice_date: "2024-01-02",
      metadata_source: "publisher"
    }]
  },
  openalex: {
    retracted_works: [{ doi: "https://doi.org/10.1000/work2", title: "Duplicated work", year: 2024 }]
  }
};
assert.strictEqual(context.normalizedEditorialEventType(fixture.crossref.events[0]), "expression_of_concern");

const duplicateFixture = {
  crossref: { events: [{ event_type: "retraction", severity: "high_signal", work_doi: "10.1000/duplicate", notice_doi: "10.1000/notice2" }] },
  openalex: { retracted_works: [{ doi: "https://doi.org/10.1000/duplicate", title: "Same work", year: 2023 }] }
};
assert.strictEqual(context.automatedPriorityStats(duplicateFixture).total, 1);

assert.strictEqual(context.openAlexChunkAvailable({ enriched_chunks: ["00", "01"] }, "enriched", "ff"), false);
assert.strictEqual(context.openAlexChunkAvailable({ enriched_chunks: ["00", "01"] }, "enriched", "01"), true);

const timeline = context.combinedTimelineEvents({}, { events: [], incites: [], sjr: [] }, integrated.J00015385);
assert.strictEqual(timeline.filter(item => item.automated_evidence).length, 2);

console.log("OK: deduplicación, clasificación y cronología automatizada verificadas.");
