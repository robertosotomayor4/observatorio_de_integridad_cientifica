/* The search button reuses the existing Enter handler; no independent data logic. */
document.addEventListener("DOMContentLoaded", () => {
  const form = document.getElementById("oicSearchForm");
  const query = document.getElementById("query");
  if (!form || !query) return;
  form.addEventListener("submit", event => {
    event.preventDefault();
    query.dispatchEvent(new KeyboardEvent("keydown", {key:"Enter", bubbles:true, cancelable:true}));
  });
});
