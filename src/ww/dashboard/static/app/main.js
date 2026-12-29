// Shell: navigation, the global filter bar, routing and data access.
import { h, fmt, failed } from "./ui.js";
import { sign, overview, livePage, sessionsPage, toolsPage, filesPage, projectsPage, healthPage } from "./pages-core.js";
import { insightsPage } from "./pages-insights.js";
import { memoryPage, evolutionPage } from "./pages-memory.js";
import { rulesPage } from "./pages-rules.js";
import { settingsPage } from "./pages-settings.js";
import { lookPage } from "./pages-look.js";

// In the order of the left column. Pages of one group stand under its name.
// `filtered`: whether all filters apply; "mine" when only "Only mine" does.
const PAGES = [
  { path: "", label: "Overview", render: overview, filtered: true },
  { path: "live", label: "Live", render: livePage, filtered: false, group: "Session" },
  { path: "sessions", label: "Session history", render: sessionsPage, filtered: true, group: "Session" },
  { path: "memory", label: "Memory", render: memoryPage, filtered: "mine", group: "Analysis" },
  { path: "tools", label: "Tools and skills", render: toolsPage, filtered: true, group: "Analysis" },
  { path: "files", label: "Files", render: filesPage, filtered: true, group: "Analysis" },
  { path: "projects", label: "Projects", render: projectsPage, filtered: true, group: "Analysis" },
  { path: "rules", label: "Rules", render: rulesPage, filtered: false, group: "Analysis" },
  { path: "settings", label: "Settings", render: settingsPage, filtered: false, group: "Analysis" },
  { path: "health", label: "Data health", render: healthPage, filtered: "mine", group: "Analysis" },
  { path: "insights", label: "Insights", render: insightsPage, filtered: true, group: "Insight" },
  { path: "evolution", label: "Evolution", render: evolutionPage, filtered: "mine", group: "Insight" },
];
// Every part of the pages in every state, with made-up data (ui DSGN-D). It is not in the left column; /dashboard/look leads to it.
const SAMPLE = { path: "look", label: "Look", filtered: false, render: lookPage };
const MOVED = { flags: "settings" }; // a page that another took in; an old address leads there
const RANGES = [[0, "All time"], [7, "7 days"], [30, "30 days"], [90, "90 days"]];
const FILTER_KEYS = ["ide", "model", "project", "days", "mine"];

const NO_FILTERS = { ide: "", model: "", project: "", days: 0, mine: false };

export const state = { filters: NO_FILTERS };

// ── Data access ──────────────────────────────────────────────────────────────

function query(params) {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(params || {})) if (v !== "" && v != null && v !== 0 && v !== false) q.set(k, v);
  const s = q.toString();
  return s ? "?" + s : "";
}

async function read(res) {
  if (!res.ok) {
    let detail = res.statusText;
    try { detail = (await res.json()).detail || detail; } catch { /* body was not JSON */ }
    // A refusal that a page reacts to has a name beside its sentence, and more that the page needs.
    if (detail.error) throw Object.assign(new Error(detail.message), detail);
    throw new Error(`${res.status} ${detail}`);
  }
  return res.json();
}

// Requests are built from the origin, not the page address. A page opened as
// http://user:password@host/ has credentials in its address, and the browser
// refuses to build a relative request from such an address, so every call
// failed. The origin never carries credentials; the browser still sends the
// login it already holds for this site.
const API = location.origin + "/api/";

// A browser gives no reason of its own when no answer comes ("Failed to fetch").
const ask = (path, options) => fetch(API + path, options)
  .catch(() => { throw new Error("The dashboard's server does not answer."); }).then(read);

// GET /api/<path>. `filtered` adds the global filters, or "mine" only that one; `params` can override them.
export function api(path, params = {}, { filtered = false } = {}) {
  const all = !filtered ? params : { ...(filtered === "mine" ? { mine: state.filters.mine } : state.filters), ...params };
  return ask(path + query(all));
}

// State-changing calls carry the header the server requires on every POST.
// A `body` goes as JSON.
export function post(path, params = {}, body = undefined) {
  const headers = { "X-Coworker-Dashboard": "1", ...(body === undefined ? {} : { "Content-Type": "application/json" }) };
  return ask(path + query(params), { method: "POST", headers, body: body === undefined ? undefined : JSON.stringify(body) });
}

// ── Routing ──────────────────────────────────────────────────────────────────

function parseHash() {
  const raw = location.hash.replace(/^#\/?/, "");
  const [path, qs] = raw.split("?");
  const q = new URLSearchParams(qs || "");
  const filters = { ide: q.get("ide") || "", model: q.get("model") || "", project: q.get("project") || "", days: Number(q.get("days")) || 0, mine: q.get("mine") === "true" };
  const extra = {};
  for (const [k, v] of q) if (!FILTER_KEYS.includes(k)) extra[k] = v;
  return { path: MOVED[path] || path || "", filters, extra };
}

export function href(path, extra = {}) {
  return "#/" + path + query({ ...state.filters, ...extra });
}

function setFilters(next) {
  state.filters = { ...state.filters, ...next };
  const { path, extra } = parseHash();
  location.hash = "/" + path + query({ ...state.filters, ...extra });
}

let renderToken = 0;

async function render() {
  const { path, filters, extra } = parseHash();
  state.filters = filters;
  const page = [...PAGES, SAMPLE].find((p) => p.path === path) || PAGES[0];
  const token = ++renderToken;
  drawNav(page);
  drawFilters(page, token);
  const main = document.getElementById("main");
  main.replaceChildren(h("p", { class: "note loading" }, "Loading…"));
  document.title = `${page.label} · walter-worker`;
  try {
    const node = await page.render(extra);
    if (token !== renderToken) return; // the user moved on while this loaded
    main.replaceChildren(node);
    main.scrollTop = 0;
    if (extra.at) document.getElementById(extra.at)?.scrollIntoView();
  } catch (e) {
    if (token !== renderToken) return;
    main.replaceChildren(failed("This page could not load.", e.message, render));
  }
}

// The dashboard is one part of the site: the link above its name goes up to the
// home page, where the other part is chosen. What the server offers beside the
// dashboard is the spec pages of every project (web/README.md). It is asked
// once; the link to them appears when the answer arrives.
let site = null, navPage = null;

// The left column is a tree: a group is a folder, and its pages hang below it. Overview and Spec stand beside the folders.
const FOLDER = "M1.5 12.5v-9H6l1.5 2h7v7z", SHEET = "M3.5 1.5h6l3 3v10h-9zM9.5 1.5v3h3";

function drawNav(current) {
  navPage = current;
  const nav = document.getElementById("nav");
  nav.replaceChildren(
    h("a", { class: "up", href: "/" }, "← Home"),
    h("a", { class: "brand", href: href("") }, h("span", { class: "brand-mark", "aria-hidden": "true" }), "walter-worker"),
    ...[...new Set(PAGES.map((p) => p.group))].map((group) => h("div", { class: "nav-group" },
      group ? h("h2", null, sign(FOLDER), group) : null,
      h("ul", null, PAGES.filter((p) => p.group === group).map((p) =>
        h("li", null, h("a", { href: href(p.path), "aria-current": p === current ? "page" : null }, group ? null : sign(SHEET), p.label)))))),
    site?.specs ? h("div", { class: "nav-group nav-last" }, h("ul", null, h("li", null, h("a", { href: site.specs }, sign(SHEET), "Spec")))) : "");
  if (site === null) {
    site = {};
    api("v2/site").then((s) => { site = s; drawNav(navPage); }, () => {});
  }
}

const options = {}; // with "Only mine" on and off: the values each filter can take

function select(label, key, items) {
  const el = h("select", { "aria-label": label, onchange: (e) => setFilters({ [key]: e.target.value }) },
    h("option", { value: "" }, "All " + label.toLowerCase() + "s"),
    items.map((i) => h("option", { value: i.value, selected: state.filters[key] === i.value }, `${i.value} (${i.count})`)));
  return h("label", { class: "filter" }, h("span", null, label), el);
}

// A session of a script or a trial counts everywhere; this leaves them out and says how many (DSGN-CS).
function onlyMine(page) {
  const { mine } = state.filters, left = h("p", { class: "note" });
  if (mine) api("v2/filters", {}, { filtered: page.filtered }).then(({ left_out: n }) => {
    left.textContent = `Leaves out ${fmt.n(n)} ${n === 1 ? "session" : "sessions"} run by a script or in a temporary folder.`;
  }, () => {});
  return [h("div", { class: "seg" }, h("button", { type: "button", "aria-pressed": String(mine),
    title: "Leaves out the sessions a script ran, and those in a temporary folder", onclick: () => setFilters({ mine: !mine }) }, "Only mine")),
  mine ? left : null];
}

async function drawFilters(page, token) {
  const bar = document.getElementById("filters");
  if (!page.filtered) {
    bar.replaceChildren(h("p", { class: "note" }, "This page always shows everything; the filters apply to the other pages."));
    return;
  }
  if (page.filtered === "mine") {
    bar.replaceChildren(...onlyMine(page).filter(Boolean),
      h("p", { class: "note" }, "Every agent, model and project over all time: no other filter applies here."));
    return;
  }
  const { mine } = state.filters;
  if (!options[mine]) {
    try { options[mine] = await api("v2/filters", { mine }); } catch { /* the filters stand without values; the next page asks again */ }
    if (token !== renderToken) return; // the user moved on while this loaded
  }
  const { ides = [], models = [], projects = [] } = options[mine] || {};
  const active = FILTER_KEYS.some((k) => state.filters[k]);
  bar.replaceChildren(...[
    select("Agent", "ide", ides),
    select("Model", "model", models),
    select("Project", "project", projects),
    h("div", { class: "seg", role: "group", "aria-label": "Time range" }, RANGES.map(([d, label]) =>
      h("button", { type: "button", "aria-pressed": String(state.filters.days === d), onclick: () => setFilters({ days: d }) }, label))),
    ...onlyMine(page),
    active ? h("button", { type: "button", class: "clear", onclick: () => setFilters(NO_FILTERS) }, "Clear filters") : null].filter(Boolean));
}

window.addEventListener("hashchange", render);
render();
