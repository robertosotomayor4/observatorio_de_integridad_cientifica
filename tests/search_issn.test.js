"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const app = fs.readFileSync(path.join(__dirname, "../assets/app.js"), "utf8");
const context = vm.createContext({ document: { addEventListener() {} } });
vm.runInContext(app, context, { filename: "assets/app.js" });
const search = vm.runInContext("({ hydrate, matches, matchRank, exactMatch, renderSuggestions, STATE, $ })", context);

const fields = ["journal_id", "preferred_title", "issns", "search_text"];
const rows = [
  ["J00015385", "Acta Cardiologica", "0001-5385; 1784-973X", "Acta Cardiologica 0001-5385 1784-973X 8517 8497"],
  ["J03737934", "Acta Cardiologica. Supplementum", "0373-7934", "Acta Cardiologica Supplementum 0373-7934"],
  ["J23321091", "Civil Engineering and Architecture", "2332-1091, 2332-1121", "Civil Engineering and Architecture 2332-1091 2332-1121"],
  ["J20133294", "452ºF", "2013-3294", "452ºF 2013-3294"],
  ["JTEST", "Revista de Educación", "", "Revista de Educación alias histórico"]
];
const catalog = Array.from(search.hydrate(fields, rows));
search.STATE.catalog = catalog;
search.STATE.loaded = true;
const [acta, supplement, civil, numeric, alias] = catalog;
const ids = query => catalog.filter(j => search.matches(j, query))
  .sort((a,b) => search.matchRank(a,query)-search.matchRank(b,query))
  .map(j => j.journal_id);
let count = 0;
function check(label, actual, expected) {
  assert.deepEqual(actual, expected, label);
  count++;
}
for (const query of ["8517-8497", "85178497", "8517 8497"]) {
  check("false ISSN suggestions: " + query, ids(query), []);
  check("false ISSN exact: " + query, search.exactMatch(query), undefined);
  check("false ISSN not ranked exact: " + query, search.matchRank(acta, query) === 0, false);
}
for (const query of ["0001-5385", "00015385", "0001 5385", "1784-973X", "1784973x", "1784 973x"]) {
  check("valid ISSN suggestions: " + query, ids(query), [acta.journal_id]);
  check("valid ISSN exact: " + query, search.exactMatch(query), acta);
  check("valid ISSN rank: " + query, search.matchRank(acta, query), 0);
}
check("title exact", search.exactMatch("Acta Cardiologica"), acta);
check("title suggestions", ids("Acta Cardiologica"), [acta.journal_id, supplement.journal_id]);
check("partial first ISSN", ids("0001"), [acta.journal_id]);
check("partial second ISSN", ids("973x"), [acta.journal_id]);
check("partial cross-boundary", ids("8517"), []);
check("supplement identity", search.exactMatch("0373-7934"), supplement);
check("comma-separated ISSN", search.exactMatch("2332-1121"), civil);
check("numeric title", search.exactMatch("452ºF"), numeric);
check("diacritics and alias", ids("educacion historico"), [alias.journal_id]);

// Exercise the actual suggestion renderer with minimal DOM doubles.
search.$.query = { value: "", setAttribute() {} };
search.$.suggestions = { hidden: true, innerHTML: "", querySelectorAll() { return []; } };
for (const query of ["8517-8497", "0001-5385", "1784-973X", "Acta Cardiologica"]) {
  search.$.query.value = query;
  search.renderSuggestions();
  check("rendered suggestion: " + query,
    search.STATE.suggestions.some(j => j.journal_id === acta.journal_id),
    query !== "8517-8497");
}
check("empty message", (() => {
  search.$.query.value = "8517-8497";
  search.renderSuggestions();
  return search.$.suggestions.innerHTML.includes("No se encontraron coincidencias");
})(), true);
console.log("A21: " + count + " checks passed");
