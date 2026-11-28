const $ = (id) => document.getElementById(id);
let results = [];
let latest = 0;

// textContent only: paper data is never treated as HTML.
function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function card(paper) {
  const item = el("li");
  const heading = el("h2");
  const link = el("a", paper.title);
  if (paper.url) { link.href = paper.url; link.target = "_blank"; link.rel = "noopener noreferrer"; }
  heading.append(link);

  const names = paper.authors.slice(0, 3).join(", ") + (paper.authors.length > 3 ? " et al." : "");
  const meta = [names, paper.year, paper.venue, `${paper.citations} citations`].filter(Boolean).join(" · ");

  const badges = el("div", "", "badges");
  const warn = !paper.status.startsWith("Published");
  badges.append(el("span", paper.study_type, "badge"), el("span", paper.status, warn ? "badge warn" : "badge ok"));

  item.append(heading, el("p", meta, "meta"), badges);
  if (paper.evidence) item.append(el("blockquote", paper.evidence));
  return item;
}

function render() {
  const type = $("type").value;
  const shown = results.filter((p) =>
    (!type || p.study_type === type) && (!$("published").checked || p.status.startsWith("Published")));
  $("results").replaceChildren(...shown.map(card));
  $("message").textContent = shown.length
    ? `${shown.length} results`
    : "No research source found for this search. Try other words or remove a filter.";
}

async function search(query) {
  const ticket = ++latest;
  results = [];
  $("results").replaceChildren();
  $("message").textContent = "Searching...";
  try {
    const response = await fetch(`/api/search?q=${encodeURIComponent(query)}`);
    const data = await response.json();
    if (ticket !== latest) return;
    if (!response.ok) { $("message").textContent = data.error; return; }
    results = data.results;
    render();
  } catch {
    if (ticket === latest) $("message").textContent = "DevSearch could not complete the search.";
  }
}

$("form").addEventListener("submit", (event) => { event.preventDefault(); search($("q").value); });
for (const id of ["type", "published"]) $(id).addEventListener("change", () => results.length && render());
