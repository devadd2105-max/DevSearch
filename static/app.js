const $ = (id) => document.getElementById(id);
const TYPES = ["Systematic review", "Review or survey", "Experimental study",
  "Observational study", "Thesis", "Other research"];
const PAGE = 10;
let results = [];
let visible = PAGE;
let latest = 0;
let controller = null;
let lastQuery = "";

// textContent only: paper data is never treated as HTML.
function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function citation(p) {
  const authors = p.authors.length > 6 ? `${p.authors.slice(0, 6).join(", ")}, et al.` : p.authors.join(", ");
  const parts = [authors, p.year ? `(${p.year})` : "", p.title, p.venue, p.url];
  return parts.filter(Boolean).map((s) => s.replace(/\.$/, "")).join(". ");
}

function card(p) {
  const item = el("li", "", "paper");
  item.dataset.type = p.study_type;

  const labels = el("p", "", "labels");
  const published = p.status.startsWith("Published");
  labels.append(el("span", p.study_type, "kind"), el("span", p.status, published ? "status" : "status caution"));

  const heading = el("h3");
  if (p.url) {
    const link = el("a", p.title);
    link.href = p.url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    heading.append(link);
  } else {
    heading.textContent = p.title;
  }

  const meta = el("p", "", "meta");
  const names = p.authors.slice(0, 3).join(", ") + (p.authors.length > 3 ? " and others" : "");
  for (const value of [names, p.year, p.venue, `${p.citations.toLocaleString()} citation${p.citations === 1 ? "" : "s"}`]) {
    if (value) meta.append(el("span", String(value)));
  }

  item.append(labels, heading, meta);
  if (p.evidence) {
    const quote = el("figure");
    quote.append(el("figcaption", "Closest sentence in the abstract"), el("blockquote", p.evidence));
    item.append(quote);
  } else {
    item.append(el("p", "No abstract sentence to show. Open the paper to read it.", "meta"));
  }

  const copy = el("button", "Copy citation", "copy");
  copy.type = "button";
  copy.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(citation(p));
      copy.textContent = "Citation copied";
    } catch {
      copy.textContent = "Could not copy";
    }
    setTimeout(() => { copy.textContent = "Copy citation"; }, 2000);
  });
  item.append(copy);
  return item;
}

function filtered() {
  const type = $("type").value;
  const span = Number($("since").value);
  const from = span ? new Date().getFullYear() - span + 1 : 0;
  const sort = $("sort").value;
  return results
    .filter((p) => (!type || p.study_type === type)
      && (!from || (p.year || 0) >= from)
      && (!$("published").checked || p.status.startsWith("Published")))
    .sort((a, b) => (b[sort] || 0) - (a[sort] || 0));
}

function showNotice(text, label, action) {
  $("notice").hidden = !text;
  $("notice-text").textContent = text;
  $("notice-action").textContent = label || "";
  $("notice-action").hidden = !label;
  $("notice-action").onclick = action || null;
}

function resetFilters() {
  $("type").value = "";
  $("since").value = "";
  $("sort").value = "score";
  $("published").checked = false;
}

// The bar shows the mix of evidence in the whole result set and doubles as a filter.
function drawMix() {
  const buttons = TYPES.map((type) => [type, results.filter((p) => p.study_type === type).length])
    .filter(([, n]) => n)
    .map(([type, n]) => {
      const button = el("button");
      button.type = "button";
      button.dataset.type = type;
      button.setAttribute("aria-pressed", String($("type").value === type));
      button.style.flexGrow = n;
      button.append(el("b", String(n)), el("span", type));
      button.addEventListener("click", () => {
        $("type").value = $("type").value === type ? "" : type;
        update();
        $("mix").querySelector(`[data-type="${type}"]`).focus();
      });
      return button;
    });
  $("mix").replaceChildren(...buttons);
}

function render() {
  const shown = filtered();
  drawMix();
  $("results").replaceChildren(...shown.slice(0, visible).map(card));
  $("more").hidden = shown.length <= visible;
  const noun = results.length === 1 ? "result" : "results";
  $("count").textContent = shown.length === results.length
    ? `${results.length} ${noun} for “${lastQuery}”`
    : `${shown.length} of ${results.length} ${noun} for “${lastQuery}”`;
  $("controls").hidden = !results.length;
  if (!results.length) {
    showNotice("No cybersecurity research found for this search. Try broader words or check the spelling.");
  } else if (!shown.length) {
    showNotice("No results match these filters.", "Clear filters", () => { resetFilters(); update(); });
  } else {
    showNotice("");
  }
}

function update() {
  visible = PAGE;
  render();
}

function setBusy(busy) {
  $("results").setAttribute("aria-busy", String(busy));
  $("results").replaceChildren(...(busy ? [0, 1, 2].map(() => el("li", "", "paper skeleton")) : []));
}

function showHome() {
  latest++;
  controller?.abort();
  results = [];
  $("q").value = "";
  document.body.classList.remove("searched");
  $("intro").hidden = false;
  $("output").hidden = true;
  document.title = "DevSearch: cybersecurity evidence search";
}

async function search(raw, remember = true) {
  const query = raw.trim().replace(/\s+/g, " ");
  $("q").value = query;
  const ticket = ++latest;
  controller?.abort();
  controller = new AbortController();
  results = [];
  lastQuery = query;
  resetFilters();
  document.body.classList.add("searched");
  $("intro").hidden = true;
  $("output").hidden = false;
  $("controls").hidden = true;
  $("more").hidden = true;
  $("mix").replaceChildren();
  showNotice("");
  setBusy(true);
  $("count").textContent = "Searching...";
  document.title = `${query} - DevSearch`;
  if (remember) history.pushState(null, "", `?q=${encodeURIComponent(query)}`);

  const fail = (message) => {
    setBusy(false);
    $("count").textContent = "Search did not finish";
    showNotice(message, "Try again", () => search(query, false));
  };

  try {
    const response = await fetch(`/api/search?q=${encodeURIComponent(query)}`, { signal: controller.signal });
    const data = await response.json();
    if (ticket !== latest) return;
    if (!response.ok) return fail(data.error);
    results = data.results;
    setBusy(false);
    update();
  } catch {
    if (ticket === latest) fail("DevSearch could not complete the search. Check that the server is still running.");
  }
}

function fromAddress() {
  const query = new URLSearchParams(location.search).get("q");
  if (query && query.trim().length >= 3) search(query.slice(0, 200), false);
  else showHome();
}

for (const type of TYPES) $("type").append(el("option", type));
$("form").addEventListener("submit", (event) => {
  event.preventDefault();
  if ($("q").value.trim().length < 3) {
    $("q").setCustomValidity("Enter at least 3 characters.");
    $("q").reportValidity();
    return;
  }
  search($("q").value);
});
$("q").addEventListener("input", () => $("q").setCustomValidity(""));
$("examples").addEventListener("click", (event) => {
  if (event.target.tagName === "BUTTON") search(event.target.textContent);
});
for (const id of ["type", "since", "sort", "published"]) $(id).addEventListener("change", update);
$("more").addEventListener("click", () => {
  const first = visible;
  visible += PAGE;
  render();
  $("results").children[first]?.querySelector("a, button")?.focus();
});
document.addEventListener("keydown", (event) => {
  if (event.key === "/" && !event.ctrlKey && !event.metaKey && !/^(INPUT|SELECT|TEXTAREA)$/.test(event.target.tagName)) {
    event.preventDefault();
    $("q").focus();
  }
});
window.addEventListener("popstate", fromAddress);
fromAddress();
