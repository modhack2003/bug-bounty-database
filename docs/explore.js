"use strict";

const byId = id => document.getElementById(id);
const form = byId("query");
const selection = new Set();
const chunks = new Map();
const limit = 24;
const watchKey = "scopefold-watchlist-v1";
const params = new URLSearchParams(location.search);
let data;
let column;
let ids;
let page = 0;
let onlyWatched = params.get("watchlist") === "1";
let watchlist = new Set();

try {
  const saved = JSON.parse(localStorage.getItem(watchKey) || "[]");
  if (Array.isArray(saved)) watchlist = new Set(saved.filter(value => typeof value === "string"));
} catch {
  // The session can still use a watchlist when local storage is unavailable.
}

function node(tag, text) {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  return element;
}

function append(parent, tag, text) {
  const element = node(tag, text);
  parent.append(element);
  return element;
}

function link(text, href) {
  const element = node("a", text);
  element.href = href;
  return element;
}

function sourceLink(container, label, href) {
  if (typeof href === "string" && /^https?:\/\//i.test(href)) container.append(link(label, href));
}

const profileHref = id => "?" + new URLSearchParams({program: id}) + "#profile";
const label = key => key.replaceAll("_", " ");
const status = value => value == null || value === "" ? "Unknown" : label(String(value));

function format(value) {
  if (value == null || value === "") return "Unknown";
  if (Array.isArray(value)) return value.length ? value.map(format).join(", ") : "None recorded";
  if (typeof value === "object") return Object.entries(value).map(([key, val]) => label(key) + " · " + format(val)).join("; ");
  return typeof value === "string" ? value : String(value);
}

function addField(list, title, value) {
  append(list, "dt", title);
  append(list, "dd", format(value));
}

function updateURL(key, value) {
  if (value) params.set(key, value);
  else params.delete(key);
  history.replaceState(null, "", location.pathname + (params.size ? "?" + params : "") + location.hash);
}

function filterInput(key, spec) {
  const field = node("label");
  append(field, "span", spec.description);
  let input;
  if (spec.type === "bool") {
    input = append(field, "select");
    input.append(new Option("Any", ""), new Option("Yes", "true"), new Option("No", "false"));
  } else {
    input = append(field, "input");
    if (spec.type === "date") input.type = "date";
    if (spec.type === "integer" || spec.type === "percent") {
      input.type = "number";
      input.min = 0;
      if (spec.type === "percent") input.max = 100;
    } else if (input.type === "text") {
      input.maxLength = spec.type === "currency" ? 3 : 200;
      const entries = new Set(data.rows.flatMap(row => row[column.get(key)] ?? []));
      if (entries.size && entries.size <= 40) {
        const list = append(field, "datalist");
        list.id = "options-" + key;
        for (const value of [...entries].sort()) list.append(new Option(value, value));
        input.setAttribute("list", list.id);
      }
    }
  }
  input.name = key;
  input.value = params.get(key) ?? "";
  return field;
}

function query() {
  const filters = new Map([...new FormData(form)].filter(([, value]) => value.trim()));
  for (const [key, value] of filters) filters.set(key, value.trim());
  if (filters.has("max_participants") && !filters.has("participation_period")) {
    throw new Error("Choose a measurement period to filter by participant count.");
  }
  return filters;
}

function matches(row, filters) {
  for (const [key, target] of filters) {
    if (key === "q") {
      const term = target.toLowerCase();
      if (![row[0], row[1], ...row[2]].some(value => value.toLowerCase().includes(term))) return false;
      continue;
    }
    const actual = row[column.get(key)];
    if (actual == null) return false;
    const spec = data.filters[key];
    let expected = target;
    if (spec.type === "bool") expected = Number(target === "true");
    if (spec.type === "integer" || spec.type === "percent") expected = Number(target);
    if (spec.type === "currency" || key === "publisher_country") expected = target.toUpperCase();
    if (spec.operator === "contains" && !actual.includes(expected)) return false;
    if (spec.operator === "=" && actual !== expected) return false;
    if (spec.operator === ">=" && actual < expected) return false;
    if (spec.operator === "<=" && actual > expected) return false;
  }
  return true;
}

function isWatched(row) {
  return [row[0], ...row[2]].some(id => watchlist.has(id));
}

function render() {
  if (!data) return;
  let filters;
  try {
    filters = query();
  } catch (error) {
    byId("notice").textContent = error.message;
    return;
  }
  byId("notice").textContent = "";
  if ((filters.has("min_bounty") || filters.has("max_bounty")) && !filters.has("reward_currency")) {
    filters.set("reward_currency", "USD");
  }
  const rows = data.rows.filter(row => (!onlyWatched || isWatched(row)) && matches(row, filters));
  page = Math.min(page, Math.max(0, Math.ceil(rows.length / limit) - 1));
  const displayed = rows.slice(page * limit, (page + 1) * limit);
  const list = byId("results");
  list.replaceChildren(...displayed.map(result));
  byId("result-status").textContent = rows.length
    ? `${(page * limit + 1).toLocaleString()}–${(page * limit + displayed.length).toLocaleString()} of ${rows.length.toLocaleString()} programs`
    : "No matching programs.";
  byId("next").disabled = (page + 1) * limit >= rows.length;
  byId("previous").disabled = page === 0;
  byId("watch-toggle").setAttribute("aria-pressed", onlyWatched);
  byId("compare").textContent = selection.size ? `Compare selected (${selection.size})` : "Compare selected";
  byId("compare").disabled = selection.size < 2;
  for (const [key, value] of new FormData(form)) {
    if (value.trim()) params.set(key, value.trim());
    else params.delete(key);
  }
  updateURL("watchlist", onlyWatched ? "1" : "");
}

function result(row) {
  const [id, name] = row;
  const entry = node("article");
  entry.className = "result";
  const summary = append(entry, "div");
  const title = link(name, profileHref(id));
  title.addEventListener("click", event => {
    if (event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    openProfile(id);
  });
  summary.append(title);
  append(summary, "p", [row[column.get("platform")], row[column.get("reward")],
    row[column.get("evidence")]].map(status).join(" · "));
  const actions = append(entry, "div");
  actions.className = "row";
  const checkboxLabel = append(actions, "label");
  const checkbox = append(checkboxLabel, "input");
  checkbox.type = "checkbox";
  checkbox.checked = selection.has(id);
  checkbox.setAttribute("aria-label", "Select " + name + " for comparison");
  checkboxLabel.append("Compare");
  checkbox.addEventListener("change", event => {
    if (event.target.checked && selection.size === 3) {
      event.target.checked = false;
      byId("notice").textContent = "Compare up to three programs at a time.";
      return;
    }
    if (event.target.checked) selection.add(id);
    else selection.delete(id);
    byId("compare").disabled = selection.size < 2;
    byId("compare").textContent = `Compare selected (${selection.size})`;
  });
  const watch = append(actions, "button", isWatched(row) ? "Watching" : "Watch");
  watch.className = "secondary";
  watch.type = "button";
  watch.setAttribute("aria-label", "Watch " + name);
  watch.setAttribute("aria-pressed", isWatched(row));
  watch.addEventListener("click", () => {
    if (isWatched(row)) [id, ...row[2]].forEach(value => watchlist.delete(value));
    else watchlist.add(id);
    let saved = true;
    try { localStorage.setItem(watchKey, JSON.stringify([...watchlist])); }
    catch { saved = false; }
    render();
    if (!saved) byId("notice").textContent = "Watchlist is available for this session.";
  });
  return entry;
}

async function getJSON(path) {
  const response = await fetch(path);
  if (!response.ok) throw new Error("The catalog file could not be loaded. Refresh to retry.");
  if (!("DecompressionStream" in window)) {
    throw new Error("Update your browser to open the compressed catalog, or use the offline CLI.");
  }
  const stream = response.body.pipeThrough(new DecompressionStream("gzip"));
  return new Response(stream).json();
}

async function getProfile(id) {
  const position = ids.get(id);
  if (position === undefined) return null;
  const chunk = Math.floor(position / data.page_size);
  if (!chunks.has(chunk)) {
    chunks.set(chunk, getJSON(`catalog-data/programs-${chunk}.json.gz?v=${encodeURIComponent(data.snapshot_at)}`).catch(error => {
      chunks.delete(chunk);
      throw error;
    }));
  }
  const results = await chunks.get(chunk);
  const record = results[data.rows[position][0]];
  return {...record, sources: Object.fromEntries(record.source_ids.map(key => [key, data.coverage[key]]))};
}

function card(container, title) {
  const card = append(container, "div");
  append(card, "h3", title);
  return card;
}

function fileDownload(records, type) {
  const name = records.length === 1 ? records[0].id.replace(/[^a-z0-9_-]+/gi, "-") : "scopefold-shortlist";
  const content = type === "json" ? JSON.stringify(records.length === 1 ? records[0] : records, null, 2)
    : records.map(record => {
      const fence = "`".repeat(Math.max(3, ...Array.from(JSON.stringify(record).matchAll(/`+/g), m => m[0].length + 1)));
      return `# ${record.name.replace(/[\r\n]+/g, " ")}\n\nSnapshot ${record.snapshot_at}\n\n${fence}json\n${JSON.stringify(record, null, 2)}\n${fence}\n`;
    }).join("\n");
  const href = URL.createObjectURL(new Blob([content], {type: type === "json" ? "application/json" : "text/markdown"}));
  const download = link("Download", href);
  download.download = name + "." + type;
  download.click();
  setTimeout(() => URL.revokeObjectURL(href), 1000);
}

function downloads(container, records) {
  const actions = append(container, "div");
  actions.className = "row";
  for (const type of ["json", "md"]) {
    const button = append(actions, "button", type === "md" ? "Download Markdown" : "Download JSON");
    button.className = "secondary";
    button.addEventListener("click", () => fileDownload(records, type));
  }
}

let requested;
async function openProfile(id) {
  requested = id;
  updateURL("program", id);
  const panel = byId("profile");
  panel.hidden = false;
  const title = byId("profile-title");
  title.textContent = "Loading program…";
  const detail = byId("detail");
  detail.replaceChildren();
  panel.scrollIntoView();
  title.tabIndex = -1;
  title.focus({preventScroll: true});
  try {
    const record = await getProfile(id);
    if (requested !== id) return;
    if (record === null) {
      title.textContent = "Program absent from this snapshot";
      for (const event of data.events.filter(item => item.program_id === id)) {
        append(detail, "p", `${event.name} · ${event.kind} · ${event.at}`);
      }
      return;
    }
    title.textContent = record.name;
    append(detail, "p", [record.id, status(record.evidence), record.snapshot_at].join(" · "));
    downloads(detail, [record]);
    const grid = append(detail, "div");
    grid.className = "detail-grid";

    const policy = card(grid, "Published policy");
    sourceLink(policy, "Official policy", record.policy.url);
    const rules = append(policy, "dl");
    addField(rules, "Last checked", record.policy.review?.checked_at);
    addField(rules, "Review status", status(record.policy.review?.status));
    addField(rules, "Summary", record.policy.summary);
    addField(rules, "Restrictions", record.policy.restrictions ?? record.policy.rule_summary);
    addField(rules, "Disclosure", status(record.policy.disclosure));
    addField(rules, "Safe harbor", status(record.policy.safe_harbor));
    for (const excerpt of record.policy.sections ?? []) {
      const section = append(policy, "details");
      append(section, "summary", excerpt.title);
      append(section, "p", excerpt.text);
      append(section, "p", excerpt.checked_at ?? "Review date unknown");
      sourceLink(section, "Source", excerpt.url ?? record.policy.url);
    }

    const scope = card(grid, "Scope evidence");
    sourceLink(scope, "Published scope", record.scope.url);
    const assets = append(scope, "dl");
    addField(assets, "Last checked", record.scope.checked_at);
    addField(assets, "Evidence", status(record.scope.evidence));
    addField(assets, "Summary", record.scope.summary);
    addField(assets, "Published in-scope rows", record.scope.in_scope_count);
    addField(assets, "Published out-of-scope rows", record.scope.out_of_scope_count);
    addField(assets, "Inclusions by category", record.scope.in_scope_by_category);
    addField(assets, "Exclusions by category", record.scope.out_of_scope_by_category);
    addField(assets, "Distinct domains", record.scope.unique_domains);
    addField(assets, "Explicit wildcard entries", record.scope.wildcard_entries);
    if (record.scope.published_entries?.length) {
      const entries = append(scope, "details");
      append(entries, "summary", "Captured scope entries");
      const list = append(entries, "ul");
      for (const value of record.scope.published_entries) append(list, "li", `${status(value.status)} · ${value.value}`);
    }

    const access = card(grid, "Test accounts and rewards");
    sourceLink(access, "Account instructions", record.test_accounts.url);
    const terms = append(access, "dl");
    addField(terms, "Account access", status(record.test_accounts.mode));
    addField(terms, "Account instructions", record.test_accounts.summary ?? record.test_accounts.observed_modes);
    addField(terms, "Listed reward range", money(record));
    addField(terms, "Owner-published technologies", record.published?.technologies);
    addField(terms, "Owner-reported launch", record.published?.launch_date);
    addField(terms, "Published participation", record.published?.participation);

    append(detail, "h3", "Snapshot history");
    const historyLabel = record.history?.initial_baseline ? "Baseline record" : "First observed";
    append(detail, "p", `${historyLabel} · ${record.history?.first_seen ?? "Unknown"}`);
    if (!record.changes.length) append(detail, "p", "No recorded changes.");
    for (const change of record.changes) {
      const item = append(detail, "details");
      append(item, "summary", `${change.at} · ${change.kind}`);
      if (change.changes.length) {
        const list = append(item, "dl");
        for (const diff of change.changes) {
          append(list, "dt", diff.field);
          append(list, "dd", "Before · " + format(diff.before));
          append(list, "dd", "After · " + format(diff.after));
        }
      } else append(item, "p", "First observed in this snapshot.");
    }

    if (record.related_listings.length) {
      append(detail, "h3", "Listings with the same policy URL");
      const list = append(detail, "ul");
      for (const other of record.related_listings) {
        append(list, "li").append(link(data.rows[ids.get(other)][1], profileHref(other)));
      }
    }
    append(detail, "h3", "Sources");
    const sources = append(detail, "ul");
    for (const [key, source] of Object.entries(record.sources)) {
      const item = append(sources, "li");
      sourceLink(item, label(key), source.url);
      item.append(` · ${source.source_date ?? "Source date unknown"}`);
    }
  } catch (error) {
    if (requested === id) title.textContent = error.message;
  }
}

function money(record) {
  const reward = record.reward ?? {};
  const values = [reward.min_amount, reward.max_amount].filter(value => value != null);
  return values.length
    ? `${values.map(value => value.toLocaleString()).join("–")} ${reward.currency ?? ""}`.trim()
    : status(reward.type);
}

async function compare() {
  const panel = byId("comparison");
  panel.hidden = false;
  panel.replaceChildren();
  const heading = append(panel, "h2", "Compare programs");
  heading.id = "comparison-title";
  panel.scrollIntoView();
  try {
    const chosen = await Promise.all([...selection].map(getProfile));
    const fields = [
      ["Platform", record => record.platform],
      ["Listed reward", money],
      ["Account access", record => status(record.test_accounts.mode)],
      ["Disclosure", record => status(record.policy.disclosure)],
      ["Safe harbor", record => status(record.policy.safe_harbor)],
      ["Published scope rows", record => record.scope.in_scope_count],
      ["Excluded scope rows", record => record.scope.out_of_scope_count],
      ["Exclusions by category", record => record.scope.out_of_scope_by_category],
      ["Last policy review", record => record.policy.review?.checked_at],
    ];
    const wrapper = append(panel, "div");
    wrapper.className = "table-wrap";
    const table = append(wrapper, "table");
    const header = append(append(table, "thead"), "tr");
    append(header, "th", "Field").scope = "col";
    for (const record of chosen) append(header, "th").append(link(record.name, profileHref(record.id)));
    const body = append(table, "tbody");
    for (const [name, get] of fields) {
      const row = append(body, "tr");
      append(row, "th", name).scope = "row";
      const values = chosen.map(record => format(get(record)));
      if (new Set(values).size > 1) row.className = "diff";
      for (const value of values) append(row, "td", value);
    }
    downloads(panel, chosen);
  } catch (error) {
    append(panel, "p", error.message);
  }
}

function renderCoverage() {
  const container = byId("report");
  append(container, "h2", "Source coverage");
  append(container, "p", "Input rows are counted by the source. Linked programs can appear under more than one source.");
  const wrapper = append(container, "div");
  wrapper.className = "table-wrap";
  const table = append(wrapper, "table");
  const header = append(append(table, "thead"), "tr");
  for (const title of ["Source", "Input rows", "Linked programs", "Skipped", "Unavailable", "Source date", "Last directory refresh"]) {
    append(header, "th", title).scope = "col";
  }
  const body = append(table, "tbody");
  for (const [key, source] of Object.entries(data.coverage)) {
    const row = append(body, "tr");
    const title = append(row, "th");
    title.scope = "row";
    sourceLink(title, label(key), source.url);
    if (!title.textContent) title.textContent = label(key);
    const refresh = data.refresh_sources?.[key];
    const checked = refresh?.last_success_at ?? "Unknown";
    const freshness = !refresh ? "—" : (
      refresh.status === "failed" ? `Failed · last success ${checked}` : checked);
    for (const value of [refresh?.input_rows ?? source.input_rows, source.linked_programs, source.skipped,
      source.unavailable, source.source_date, freshness]) {
      append(row, "td", format(value));
    }
  }
}

function renderChanges() {
  const container = byId("changes");
  append(container, "h2", "Change feed");
  container.append(link("Subscribe via RSS", "changes.xml"));
  if (!data.events.length) {
    append(container, "p", data.previous_snapshot_at ? "No recorded changes." : "Initial snapshot baseline. Changes appear after the next comparison.");
    return;
  }
  const toggle = append(container, "label");
  const control = append(toggle, "input");
  control.type = "checkbox";
  toggle.append(" Watchlist changes only");
  const list = append(container, "ul");
  control.addEventListener("change", () => fillChanges(list, control.checked));
  fillChanges(list, false);
}

function fillChanges(list, watchedOnly) {
  list.replaceChildren();
  for (const event of data.events) {
    const row = data.rows[ids.get(event.program_id)];
    if (watchedOnly && !(row ? isWatched(row) : watchlist.has(event.program_id))) continue;
    const entry = append(list, "li");
    entry.append(link(event.name, profileHref(event.program_id)), ` · ${event.kind} · ${event.at}`);
  }
}

form.addEventListener("submit", event => { event.preventDefault(); page = 0; render(); });
form.addEventListener("reset", () => setTimeout(() => {
  for (const input of form.elements) if (input.name) input.value = "";
  page = 0;
  render();
}));
form.addEventListener("input", () => { if (form.reportValidity()) { page = 0; render(); } });
byId("watch-toggle").addEventListener("click", () => { onlyWatched = !onlyWatched; page = 0; render(); });
byId("previous").addEventListener("click", () => { page -= 1; render(); });
byId("next").addEventListener("click", () => { page += 1; render(); });
byId("compare").addEventListener("click", compare);

getJSON("catalog-data/index.json.gz").then(index => {
  data = index;
  column = new Map(data.keys.map((key, i) => [key, i + 3]));
  ids = new Map(data.rows.flatMap((row, i) => [row[0], ...row[2]].map(id => [id, i])));
  byId("name").value = params.get("q") ?? "";
  byId("platform").value = params.get("platform") ?? "";
  for (const [key, spec] of Object.entries(data.filters)) {
    if (key !== "platform") byId("filters").append(filterInput(key, spec));
    if (key !== "platform" && params.has(key)) byId("more").open = true;
  }
  render();
  renderCoverage();
  renderChanges();
  if (params.has("program")) openProfile(params.get("program"));
}).catch(error => { byId("result-status").textContent = error.message; });
