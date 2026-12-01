const $ = (id) => document.getElementById(id);
const TYPES = ["Systematic review", "Review or survey", "Experimental study",
  "Observational study", "Proposed method", "Thesis", "Other research"];
const PAGE = 10;
const FILTERS = ["type", "since", "sort"];
let cards = 0;
let results = [];
let visible = PAGE;
let latest = 0;
let controller = null;
let lastQuery = "";
let seconds = "0.00";
let suggestion = "";
// Common words are not worth bolding.
const SKIP = new Set(("a an and are as at be by can do does for from how in is it of on or that the this to " +
  "was were what when which who why will with").split(" "));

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

// Bold the searched words, building text nodes so nothing is read as HTML.
function highlight(node, text) {
  const words = (lastQuery.toLowerCase().match(/[a-z0-9]{3,}/g) || []).filter((w) => !SKIP.has(w));
  if (!words.length) { node.textContent = text; return node; }
  const pattern = new RegExp(`\\b((?:${words.join("|")})[a-z]*)`, "gi");
  text.split(pattern).forEach((part, i) => node.append(i % 2 ? el("b", part) : part));
  return node;
}

function card(p) {
  const item = el("li", "", "paper");
  item.dataset.type = p.study_type;

  const labels = el("p", "", "labels");
  const published = p.status.startsWith("Published");
  labels.append(el("span", p.study_type, "kind"), el("span", p.status, published ? "status" : "status caution"));

  const heading = el("h3");
  heading.id = `paper-${++cards}`;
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
  for (const value of [names, p.year, `${p.citations.toLocaleString()} citation${p.citations === 1 ? "" : "s"}`]) {
    if (value) meta.append(el("span", String(value)));
  }

  const source = el("div", "", "source");
  const venue = el("div");
  let host = "";
  try { host = new URL(p.url).hostname.replace(/^www\./, ""); } catch { /* no link */ }
  venue.append(el("span", p.venue || "Source not named", "venue"), el("span", host, "host"));
  const mark = el("span", (p.venue || p.title).trim().charAt(0).toUpperCase(), "mark");
  mark.setAttribute("aria-hidden", "true");
  source.append(mark, venue);

  item.append(source, heading);
  if (p.evidence) {
    item.append(highlight(el("p", "", "snippet"), p.evidence));
  } else {
    item.append(el("p", "No abstract sentence to show. Open the paper to read it.", "snippet missing"));
  }
  item.append(labels, meta);

  const copy = el("button", "Copy citation", "copy");
  copy.type = "button";
  // Screen readers announce which paper each button belongs to.
  copy.setAttribute("aria-describedby", heading.id);
  copy.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(citation(p));
      copy.textContent = "Citation copied";
    } catch {
      copy.textContent = "Could not copy";
    }
    setTimeout(() => { copy.textContent = "Copy citation"; }, 2000);
  });
  meta.after(copy);
  return item;
}

// Date and publication filters, before any evidence type is chosen.
function narrowed() {
  const span = Number($("since").value);
  const from = span ? new Date().getFullYear() - span + 1 : 0;
  return results.filter((p) => (!from || (p.year || 0) >= from)
    && (!$("published").checked || p.status.startsWith("Published")));
}

function filtered() {
  const type = $("type").value;
  const sort = $("sort").value;
  return narrowed()
    .filter((p) => !type || p.study_type === type)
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

// The bar shows the mix of evidence under the other filters and doubles as a filter.
function drawMix() {
  const pool = narrowed();
  const counts = TYPES.map((type) => [type, pool.filter((p) => p.study_type === type).length]);
  // The chosen tab stays, even at zero, so it can always be switched off.
  const buttons = [["", pool.length], ...counts]
    .filter(([type, n]) => n || type === $("type").value)
    .map(([type, n]) => {
      const button = el("button");
      button.type = "button";
      button.dataset.type = type;
      button.setAttribute("aria-pressed", String($("type").value === type));
      button.append(el("span", type || "All"), el("small", String(n)));
      button.addEventListener("click", () => {
        $("type").value = $("type").value === type ? "" : type;
        update();
        saveFilters();
        $("mix").querySelector(`[data-type="${type}"]`).focus();
      });
      return button;
    });
  const scrolled = $("mix").scrollLeft;
  $("mix").replaceChildren(...buttons);
  $("mix").scrollLeft = scrolled;
}

function render() {
  const shown = filtered();
  drawMix();
  $("results").replaceChildren(...shown.slice(0, visible).map(card));
  $("more").hidden = shown.length <= visible;
  const noun = results.length === 1 ? "result" : "results";
  const total = shown.length === results.length ? `${results.length}` : `${shown.length} of ${results.length}`;
  $("count").textContent = `${total} ${noun} for “${lastQuery}” (${seconds} seconds)`;
  $("controls").hidden = !results.length;
  $("mix").hidden = !results.length;
  const retry = suggestion && [`Search for “${suggestion}”`, () => search(suggestion)];
  if (!results.length) {
    showNotice("No cybersecurity research found for this search. Try broader words or check the spelling.", ...(retry || []));
  } else if (!shown.length) {
    showNotice("No results match these filters.", "Clear filters", () => { resetFilters(); update(); saveFilters(); });
  } else if (retry) {
    showNotice("Few results. Did you mean something else?", ...retry);
  } else {
    showNotice("");
  }
}

function update() {
  visible = PAGE;
  render();
}

// The filters live in the address, so a reload or a shared link keeps them.
function saveFilters() {
  const params = new URLSearchParams({ q: lastQuery });
  for (const id of FILTERS) {
    const value = $(id).value;
    if (value && value !== "score") params.set(id, value);
  }
  if ($("published").checked) params.set("published", "1");
  history.replaceState(null, "", `?${params}`);
}

// Only values the menus offer are accepted.
function readFilters(params) {
  resetFilters();
  for (const id of FILTERS) {
    const value = params.get(id);
    if ([...$(id).options].some((option) => option.value === value)) $(id).value = value;
  }
  $("published").checked = params.get("published") === "1";
}

function showHint(text) {
  $("hint").textContent = text;
  $("hint").hidden = !text;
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
  $("clear").hidden = true;
  showHint("");
  document.body.classList.remove("searched");
  $("intro").hidden = false;
  $("output").hidden = true;
  document.title = "DevSearch: cybersecurity evidence search";
}

async function search(raw, remember = true, filters = null) {
  const query = raw.trim().replace(/\s+/g, " ");
  $("q").value = query;
  $("clear").hidden = !query;
  const ticket = ++latest;
  controller?.abort();
  controller = new AbortController();
  results = [];
  suggestion = "";
  $("mix").hidden = false;
  lastQuery = query;
  resetFilters();
  showHint("");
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
  // Repeating the current search adds no new history entry.
  if (remember) {
    const same = new URLSearchParams(location.search).get("q") === query;
    history[same ? "replaceState" : "pushState"](null, "", `?q=${encodeURIComponent(query)}`);
  }

  const started = performance.now();
  const fail = (message) => {
    setBusy(false);
    $("mix").hidden = true;
    $("count").textContent = "Search did not finish";
    showNotice(message, "Try again", () => search(query, false, filters));
  };

  try {
    const response = await fetch(`/api/search?q=${encodeURIComponent(query)}`, { signal: controller.signal });
    const data = await response.json();
    if (ticket !== latest) return;
    if (!response.ok) return fail(data.error);
    results = data.results;
    suggestion = data.suggestion || "";
    seconds = ((performance.now() - started) / 1000).toFixed(2);
    setBusy(false);
    if (filters) readFilters(filters);
    update();
  } catch {
    if (ticket === latest) fail("Could not reach DevSearch. Check your connection and try again.");
  }
}

function fromAddress() {
  const params = new URLSearchParams(location.search);
  const query = (params.get("q") || "").trim();
  if (query.length >= 3) {
    search(query.slice(0, 200), false, params);
    return;
  }
  showHome();
  if (query) {
    $("q").value = query;
    $("clear").hidden = false;
    showHint("Enter at least 3 characters.");
  }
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
$("q").addEventListener("input", () => {
  $("q").setCustomValidity("");
  showHint("");
  $("clear").hidden = !$("q").value;
});
$("clear").addEventListener("click", () => {
  $("q").value = "";
  $("clear").hidden = true;
  $("q").focus();
});
$("examples").addEventListener("click", (event) => {
  if (event.target.tagName === "BUTTON") search(event.target.textContent);
});
for (const id of [...FILTERS, "published"]) {
  $(id).addEventListener("change", () => { update(); saveFilters(); });
}
$("more").addEventListener("click", () => {
  const first = visible;
  visible += PAGE;
  render();
  $("results").children[first]?.querySelector("a, button")?.focus();
});
document.addEventListener("keydown", (event) => {
  // A shortcut with a modifier key cannot be set off by typing or dictation.
  if (event.key.toLowerCase() === "k" && (event.ctrlKey || event.metaKey) && !event.altKey) {
    event.preventDefault();
    $("q").focus();
  }
});
window.addEventListener("popstate", fromAddress);
fromAddress();
