// Overview, Sessions, Tools and skills, Files, Projects, Data health.
import { api, href, post, state } from "./main.js";
import { h, fmt, section, finding, strong, note, empty, failed, pill, meter, disclosure, table, bars, columns, spark, heatmap, ledger, link, pre, pretty, closing, flow } from "./ui.js";

const AGENT_TONE = { "claude-code": "accent", opencode: "blue", codex: "green" };
const agentTone = (ide) => AGENT_TONE[ide] || "muted";

function scopeText() {
  const f = state.filters, parts = [];
  if (f.ide) parts.push(f.ide);
  if (f.model) parts.push(f.model);
  if (f.project) parts.push("project " + f.project);
  parts.push(f.days ? `last ${f.days} days` : "all time");
  if (f.mine) parts.push("only your own sessions");
  return parts.join(", ");
}

// A total of tokens or cost that only some of the sessions have says so; it is not what all of them used.
export const some = (having, all) => (having && having < all ? `${fmt.n(having)} of ${fmt.n(all)} sessions` : null);
export const partly = (r, having, text) => (some(having, r.sessions) ? [text, h("div", { class: "part" }, some(having, r.sessions))] : text);

export function pageHead(title, ...lead) {
  return h("header", { class: "page-head" }, h("h1", null, title), lead.length ? h("p", { class: "lead" }, lead) : null);
}

// ── Session detail (shared by every table that lists sessions) ───────────────

const KIND = { message: "said", tool_call: "tool", file_op: "file" };

// Writes to the clipboard. A page opened over plain HTTP from another machine has
// no clipboard object, so the older way through a selected field is the fallback.
async function copyText(text) {
  try { await navigator.clipboard.writeText(text); return true; } catch { /* not allowed here: the older way */ }
  const field = h("textarea", { readonly: true, class: "copy-field" });
  field.value = text;
  document.body.append(field);
  field.select();
  const done = document.execCommand("copy");
  field.remove();
  return done;
}

function copyButton(label, text) {
  const button = h("button", { type: "button", class: "copy", title: text }, label);
  button.addEventListener("click", async () => {
    button.textContent = (await copyText(text)) ? "Copied" : "Not copied: open the row and select it";
    setTimeout(() => { button.textContent = label; }, 2000);
  });
  return button;
}

// The command that continues a session, as text to select and with a button. The page never runs it.
function resumeLine(resume) {
  if (!resume) return null; // an agent without such a command
  if (!resume.command) return h("p", { class: "note resume" }, resume.reason);
  return h("p", { class: "resume" }, copyButton("Copy", resume.command), " ", h("code", null, resume.command),
    resume.reason ? h("span", { class: "note" }, " ", resume.reason) : null);
}

// A method worth keeping. Accepted, it waits on the Evolution page, where it is approved or rejected.
function offer(at, o) {
  const line = h("p", { class: "offer" });
  const draw = (o) => {
    const msg = h("span", { class: "note", role: "status" });
    const waits = { pending: ["Waits for your approval on the ", link("Evolution page", href("evolution")), "."] };
    const button = h("button", { type: "button", class: "copy", title: "Puts it with the skills that wait for your approval", onclick: async () => {
      button.disabled = true;
      try { draw(await post(`sessions/${at}/offers`, { name: o.name })); }
      catch (err) { msg.textContent = err.message; button.disabled = false; }
    } }, "Keep as a skill");
    line.replaceChildren(strong(o.name), " ", o.question, " ",
      ...(o.state ? [h("span", { class: "note" }, waits[o.state] || `This draft was ${o.state}.`)] : [button, " ", msg]));
  };
  draw(o);
  return line;
}

// What the session did. It is written when the session ends; the button writes it at once.
// Either way the prompts and the first sentence of each reply go to Claude Haiku (with the cloud model cloud_llm allows as backup).
function summaryBlock(at, summary) {
  const box = h("div", { class: "outcome" });
  const draw = (s) => {
    const msg = h("span", { class: "note", role: "status" });
    const label = s ? "Regenerate" : "Write a summary";
    const button = h("button", { type: "button", title: "Sends your prompts and the first sentence of each reply to Claude Haiku (and to the cloud model cloud_llm allows, if any)", onclick: async () => {
      button.disabled = true;
      button.textContent = "Writing…";
      msg.textContent = "";
      try { draw(await post(`sessions/${at}/summary`)); }
      catch (err) { msg.textContent = err.message; button.textContent = label; button.disabled = false; }
    } }, label);
    box.replaceChildren(
      h("p", null, s ? s.outcome : "No summary yet."),
      ...(s?.offers || []).map((o) => offer(at, o)),
      h("p", { class: "actions" }, button, s ? h("span", { class: "note" }, `${fmt.date(s.at)}, ${s.model}`) : null, msg));
  };
  draw(summary);
  return box;
}

// What `ww knowledge summarize` kept of the session for later ones. It is no summary, so it stands apart.
function notesBlock(n) {
  if (!n) return null;
  return disclosure(`Notes for later sessions, from ${fmt.day(n.generated_at)}`, () => h("div", null,
    n.context_to_remember ? h("p", null, n.context_to_remember) : null,
    n.efficiency_tip ? h("p", null, h("b", null, "Tip: "), n.efficiency_tip) : null,
    n.memory_keywords ? h("p", { class: "note" }, n.memory_keywords) : null), { open: true });
}

export async function sessionDetail(row) {
  const id = row.id || row.session_id;
  const at = encodeURIComponent(id);
  const [events, resume, summary, notes] = await Promise.all([api(`sessions/${at}/timeline`), api(`v2/sessions/${at}/resume`), api(`sessions/${at}/summary`), api(`sessions/${at}/notes`)]);
  const prompts = events.filter((e) => e.prompt);
  const rows = events.filter((e) => e.kind !== "file_op");
  return h("div", { class: "detail-body" },
    h("p", { class: "note" }, "Session ", h("code", null, id), row.branch ? [" on branch ", h("code", null, row.branch)] : null),
    summaryBlock(at, summary),
    notesBlock(notes),
    resumeLine(resume),
    prompts.length ? disclosure(`${prompts.length} ${prompts.length === 1 ? "prompt" : "prompts"} you wrote`, () =>
      h("ol", { class: "prompt-list" }, prompts.map((p) => h("li", null, h("time", null, fmt.date(p.ts), p.seconds ? `, worked ${fmt.mins(p.seconds / 60)}` : null), h("p", null, p.prompt)))), { open: prompts.length <= 4 }) : null,
    disclosure(`Full timeline, ${fmt.n(rows.length)} events`, () => table({
      limit: 60,
      cols: [
        { key: "ts", label: "When", render: (e) => fmt.date(e.ts), width: "9.5rem" },
        { key: "subtype", label: "What", render: (e) => e.kind === "tool_call" ? [pill(e.subtype), e.sub_agent ? h("div", { class: "note" }, "in a subagent") : null] : pill(e.prompt ? "you" : e.subtype === "user" ? "system" : "agent", e.prompt ? "accent" : null), width: "9rem" },
        { key: "detail", label: KIND.message, render: (e) => h("span", { class: "clip" }, (e.prompt || e.detail || "").slice(0, 180)) },
      ],
      rows,
      expand: (e) => pre(e.kind === "tool_call" ? pretty(e.detail) : e.prompt || e.detail),
    })));
}

// What a session is about: its name, as on the Live page, over its opening prompt.
const WHAT_COL = { key: "first_prompt", label: "Name and opening prompt", render: (r) => [
  r.name ? h("div", { class: "session-name" }, r.name) : null, h("span", { class: "clip" }, r.first_prompt)] };

export function sessionCols(extra = []) {
  return [
    { key: "created_at", label: "Started", render: (r) => fmt.date(r.created_at), width: "9.5rem" },
    { key: "project", label: "Project" },
    { key: "ide", label: "Agent", render: (r) => pill(r.ide || "unknown", agentTone(r.ide)) },
    { key: "model", label: "Model", render: (r) => (r.model === "unknown" ? null : h("span", { class: "model-id", title: r.model }, r.model)) },
    ...extra,
  ];
}

// ── Overview ─────────────────────────────────────────────────────────────────

function busiestWindow(cells) {
  const byHour = Array(24).fill(0);
  let total = 0;
  for (const c of cells) { byHour[c.hour] += c.c; total += c.c; }
  if (!total) return null;
  let best = 0, sum = -1;
  for (let s = 0; s < 24; s++) {
    const w = byHour[s] + byHour[(s + 1) % 24] + byHour[(s + 2) % 24];
    if (w > sum) { sum = w; best = s; }
  }
  const hh = (x) => String(x % 24).padStart(2, "0") + ":00";
  return { from: hh(best), to: hh(best + 3), share: sum / total };
}

function standouts(fr, ad) {
  const out = [];
  const known = fr.tools.filter((t) => t.known >= 20);
  const most = known[0];
  if (most) out.push(finding("warn", strong(most.tool), ` fails more than any other tool: ${fmt.n(most.errors)} of ${fmt.n(most.known)} calls (${fmt.pct(most.rate)}). `, link("See why", href("insights", { at: "sec-where-tools-fail" }))));
  const worst = known.filter((t) => t.known >= 100).sort((a, b) => b.rate - a.rate)[0];
  if (worst && worst !== most && worst.rate >= 0.05) out.push(finding("warn", strong(worst.tool), ` has the highest failure rate: ${fmt.pct(worst.rate)} of ${fmt.n(worst.known)} calls. `, link("See why", href("insights", { at: "sec-where-tools-fail" }))));
  const rare = ad.features.filter((f) => ["plan", "subagents", "workflows", "memory", "worktrees"].includes(f.key) && f.share != null && f.share < 0.05);
  for (const f of rare.slice(0, 3)) out.push(finding("plain", strong(f.label), ` shows up in ${fmt.n(f.sessions)} of ${fmt.n(ad.total_sessions)} sessions (${fmt.pct(f.share)}). `, link("Compare features", href("insights", { at: "sec-features-you-use" }))));
  return out;
}

const REFRESH_MS = 60000;

// A part of a page that has a route of its own: when it fails, the rest of the page is still shown.
const orNothing = (asked) => asked.catch(() => null);
const NOT_LOADED = "This part could not load. The rest of the page is complete.";

// The Overview follows the work while it is open: it is drawn again when its figures have changed.
export async function overview() {
  const memory = api("v2/memory-roi", {}, { filtered: "mine" }); // takes about a second, so it is asked once and kept
  memory.catch(() => {});
  const ask = (part) => api("v2/" + part, {}, { filtered: true });
  const load = (usage) => Promise.all([ask("pulse"), ask("friction"), ask("adoption"), usage]);
  const first = await load(orNothing(ask("usage")));
  const root = h("div", null, overviewParts(...first, memory));
  let shown = JSON.stringify(first), busy = false;
  // Not while the user reads an opened row, has text selected, or moves through the page with the keyboard.
  const inUse = () => root.querySelector("tr.detail:not([hidden]), :focus-visible") || (!getSelection().isCollapsed && root.contains(getSelection().anchorNode));
  const refresh = async () => {
    if (!root.isConnected) {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", refresh);
      return;
    }
    if (busy || document.hidden || inUse()) return;
    busy = true;
    try {
      const next = await load(ask("usage")), now = JSON.stringify(next);
      if (now !== shown && !inUse()) { // the user may have opened a row meanwhile
        root.replaceChildren(overviewParts(...next, memory));
        shown = now;
      }
    } catch { /* keep what is shown; the next try may get through */ }
    busy = false;
  };
  const timer = setInterval(refresh, REFRESH_MS);
  document.addEventListener("visibilitychange", refresh);
  return root;
}

function usageSection(us) {
  return section("Use by period", "A prompt or a call counts in the period it happened in, whenever its session began. The time range above does not change this table; the other filters do.",
    !us ? note(NOT_LOADED) : table({
      cols: [
        { key: "label", label: "Period" },
        { key: "sessions", label: "Active sessions", num: true, title: "Sessions with a prompt or a tool call in the period", render: (r) => fmt.n(r.sessions) },
        { key: "prompts", label: "Prompts", num: true, render: (r) => fmt.n(r.prompts) },
        { key: "tool_calls", label: "Tool calls", num: true, render: (r) => fmt.n(r.tool_calls) },
        { key: "skill_uses", label: "Skill uses", num: true, title: "Loaded by the agent or typed by you, as on Tools and skills", render: (r) => fmt.n(r.skill_uses) },
        { key: "mcp_calls", label: "MCP calls", num: true, title: "Tool calls that went to a connected MCP server", render: (r) => fmt.n(r.mcp_calls) },
      ],
      rows: us.periods,
    }));
}

function overviewParts(p, fr, ad, us, memory) {
  const k = p.kpis;
  const from = (having) => (some(having, k.sessions) ? "from " + some(having, k.sessions) : null);
  // The time range picks sessions by when they began; a long session can be at work today and not be among them.
  if (!k.sessions) return h("div", null, pageHead("Nothing matches these filters"), empty("No sessions were recorded for this combination.", "Clear a filter above to widen the view."),
    us && us.periods.some((r) => r.sessions || r.skill_uses) ? usageSection(us) : null);
  const win = busiestWindow(p.heatmap);
  const cacheShare = k.tokens_cache_read ? k.tokens_cache_read / (k.tokens_cache_read + (k.tokens_input || 0)) : null;
  const series = (key) => p.daily.map((d) => d[key]);

  const stand = h("div", { class: "findings" }, standouts(fr, ad));
  // Memory evidence comes from another store; add it when it arrives.
  memory.then((m) => {
    for (const v of m.verdicts.filter((x) => x.tone === "bad").slice(0, 2)) stand.append(finding("bad", v.text + " ", link("Open Memory", href("memory"))));
  }).catch(() => {});

  const ides = [...new Set(p.by_ide.map((r) => r.ide))].sort();
  const dayMap = {};
  for (const r of p.by_ide) (dayMap[r.day] ||= {})[r.ide] = r.c;
  const daily = p.daily.map((d) => ({ x: d.day, parts: ides.map((i) => ({ value: dayMap[d.day]?.[i] || 0, tone: agentTone(i), name: i })) }));

  return h("div", null,
    pageHead(`${fmt.n(k.sessions)} sessions, ${fmt.n(k.prompts)} prompts, ${fmt.n(k.tool_calls)} tool calls`,
      `Across ${fmt.n(k.projects)} projects. Showing ${scopeText()}.`, k.active ? ` ${k.active} active in the last 30 minutes.` : null),
    h("section", { class: "sec hero" },
      h("h2", null, "When you work"),
      win ? h("p", { class: "lead" }, `${fmt.pct(win.share, 0)} of your prompts are written between ${win.from} and ${win.to}.`) : null,
      heatmap(p.heatmap),
      note("Each square is one hour of one weekday, in your local time. Brighter means more prompts.")),
    ledger([
      { label: "Sessions", value: fmt.n(k.sessions), spark: spark(series("sessions")) },
      { label: "Prompts", value: fmt.n(k.prompts), spark: spark(series("prompts")) },
      { label: "Tool calls", value: fmt.n(k.tool_calls), spark: spark(series("tools")) },
      { label: "Active time", value: fmt.mins(k.active_minutes), sub: "idle gaps over 30 min left out" },
      { label: "Output tokens", value: fmt.compact(k.tokens_output), sub: from(k.sessions_with_tokens) },
      { label: "Served from cache", value: fmt.pct(cacheShare, 1), sub: "of input tokens" },
      { label: "Cost", value: fmt.money(k.cost), sub: k.sessions_with_cost ? from(k.sessions_with_cost) : "Claude Code tells it only through the status line: ww setup" },
      { label: "Tool failures", value: fmt.pct(k.error_rate), sub: `${fmt.n(k.errors)} of ${fmt.n(k.calls_known)} with a known outcome` },
    ]),
    section("What stands out", null, stand),
    usageSection(us),
    section("Sessions per day", `The last ${p.daily.length} days.`,
      columns(daily),
      h("p", { class: "legend" }, ides.map((i) => h("span", null, h("i", { class: "swatch fill-" + agentTone(i) }), i)))),
    section("Latest sessions", null,
      table({
        cols: sessionCols([
          WHAT_COL,
          { key: "prompts", label: "Prompts", num: true, render: (r) => fmt.n(r.prompts) },
          { key: "tool_count", label: "Tool calls", num: true, render: (r) => fmt.n(r.tool_count) },
          { key: "duration_min", label: "Active", num: true, render: (r) => fmt.mins(r.duration_min) },
        ]),
        rows: p.recent, expand: sessionDetail,
      }),
      h("p", null, link("All sessions", href("sessions")))));
}

// ── Sessions ─────────────────────────────────────────────────────────────────

const SORTS = [["recent", "Newest"], ["longest", "Longest"], ["tools", "Most tool calls"], ["errors", "Most failures"], ["cost", "Highest cost"]];

// ── Live states ──────────────────────────────────────────────────────────────
// The hook scripts record each session's state at every Claude Code event. The
// page asks for the states every few seconds and redraws the clocks every
// second, so a working session is seen to move without a reload. On the Live
// page the running sessions stand in one group per project, and in it under the
// checkout each runs in, or in one column per state: a session that opens comes
// in with a movement, and one that closes greys and later leaves. The Session
// history table shows the same states.

const LIVE_LABEL = { working: "working", waiting: "waiting for you", idle: "idle", ready: "ready", unknown: "unknown", ended: "closed" };
const LIVE_SHORT = { ...LIVE_LABEL, waiting: "waiting" };
// The owner's choice of 2026-12-16: a farmer at work for idle, a raised hand for waiting, OK for ready.
const LIVE_FIGURE = { working: "🧑‍💻", idle: "🧑‍🌾", waiting: "🙋", ready: "🙆" };
const READY_FOR = { merge: " to merge", pr: " for a PR", commit: " to commit", review: " for review", done: "" };
const COLUMNS = ["idle", "working", "waiting", "ready"]; // from left to right: the nearer to its end, the further right
const VIEWS = [["project", "By project"], ["state", "By state"]];
const VIEW_KEY = "coworker.sessions.view";
const POLL_S = 3;
const LINGER_S = 600; // a closed session stays in its group this long
const ENTER_MS = 3000, LEAVE_MS = 400; // the lengths of the two movements in app.css
const MOVE_MS = 1400, TRAIL = 3; // a card that changes place glides there on an arc, a few fading outlines behind it
const WAITING_IN_TITLE = /^\(\d+\) /; // the count of waiting sessions the Live page puts before the tab's title

function age(seconds) {
  const s = Math.max(0, Math.round(seconds));
  if (s < 60) return s + "s";
  if (s < 3600) return Math.floor(s / 60) + "m " + String(s % 60).padStart(2, "0") + "s";
  return Math.floor(s / 3600) + "h " + String(Math.floor((s % 3600) / 60)).padStart(2, "0") + "m";
}

// A place the watcher fills: `field` is state, name, project, agent, team, task, tmux, prompt, reply, doing, spec, context, prompts, tool_count or active_min.
export const liveSlot = (field, id, text) => h("span", { "data-live": field, "data-sid": id }, text);

// Plays a short movement of app.css again, even while its last run is still going.
function replay(el, cls) {
  el.classList.remove(cls);
  void el.offsetWidth; // the browser must see the class gone before it returns
  el.classList.add(cls);
}

// Makes `parent` hold one child per key, in the order of `keys`. `kids` keeps
// the child of each key between calls. A child is made once and never rebuilt,
// so its movements are not restarted. Unless `quiet`, a new child comes in with
// a movement; a child whose key has gone fades out before it is removed.
function sync(parent, kids, keys, make, quiet) {
  for (const [key, el] of kids) {
    if (keys.includes(key)) continue;
    kids.delete(key);
    el.classList.add("is-leaving");
    setTimeout(() => el.remove(), LEAVE_MS);
  }
  let at = parent.firstElementChild;
  for (const key of keys) {
    let el = kids.get(key);
    if (!el) {
      kids.set(key, el = make(key));
      if (!quiet) {
        el.classList.add("is-new");
        setTimeout(() => el.classList.remove("is-new"), ENTER_MS);
      }
    }
    while (at && at.classList.contains("is-leaving")) at = at.nextElementSibling;
    if (el === at) at = at.nextElementSibling; else parent.insertBefore(el, at);
  }
}

// What the board says of a session's feature (analytics-dashboard DSGN-CJ, DSGN-CQ).
// Every file is a tile with the sign and the color of its kind, so a kind is found by its looks.
// kind: [label, the paths of its sign in a 16 by 16 box]
const TILE = {
  local: ["AGENTS.local.md", "M8 1.5l5.5 2v4.2c0 3.4-2.3 5.7-5.5 6.8-3.2-1.1-5.5-3.4-5.5-6.8V3.5zM8 5v3.5M8 10.5v.2"],
  prd: ["PRD", "M8 1.8a6.2 6.2 0 1 0 0 12.4A6.2 6.2 0 1 0 8 1.8M8 5.2a2.8 2.8 0 1 0 0 5.6 2.8 2.8 0 1 0 0-5.6"],
  design: ["design", "M2.5 13.5l.8-3.3 7.7-7.7 2.5 2.5-7.7 7.7zM9.3 4.2l2.5 2.5"],
  "impl-plan": ["plan", "M2 4l1.2 1.2L5.5 2.8M2 11l1.2 1.2 2.3-2.4M8 4h6M8 11h6"],
  "test-plan": ["tests", "M6 1.8h4M6.8 1.8v4.4L3 12.5c-.5 1 .1 1.7 1 1.7h8c.9 0 1.5-.7 1-1.7L9.2 6.2V1.8M5 10h6"],
  "decision-history": ["decision log", "M8 14.5v-13M8 3h4.5L14 4.7l-1.5 1.7H8M8 7.5H3.5L2 9.2l1.5 1.7H8"],
};
// The kinds of a research feature look like the kind that does the same work for software.
const ALIAS = { proposal: ["proposal", "prd"], synthesis: ["synthesis", "design"], "monitoring-plan": ["monitoring", "impl-plan"],
  verification: ["verification", "test-plan"], "judgment-log": ["judgments", "decision-history"], spec: ["spec", "design"] };
const SPEC_KINDS = ["prd", "design", "impl-plan", "test-plan", "decision-history"];

export function sign(path) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg"), line = document.createElementNS(svg.namespaceURI, "path");
  svg.setAttribute("viewBox", "0 0 16 16");
  svg.setAttribute("aria-hidden", "true");
  line.setAttribute("d", path);
  svg.append(line);
  return svg;
}

// A file and its length. One that does not exist keeps its place, empty.
// A file of a tile opens in a panel that slides in over the right half of the window, not in a new window
// (DSGN-CR). The tile stays a link: a middle click, or a click with a key held, still opens a window of its own.
let panel = null;
function filePanel() {
  if (panel?.isConnected) return panel;
  const close = h("button", { type: "button", class: "file-panel-close", "aria-label": "Close" }, "✕");
  const away = h("a", { class: "file-panel-away", target: "_blank", rel: "noopener" }, "open in a window ↗");
  panel = h("aside", { class: "file-panel", role: "dialog", "aria-label": "File", hidden: "" },
    h("header", null, h("strong", { class: "file-panel-title" }), away, close),
    h("iframe", { title: "File", sandbox: "allow-popups allow-popups-to-escape-sandbox" }));
  close.addEventListener("click", () => shutPanel());
  document.body.append(panel);
  return panel;
}

function openPanel(link) {
  const box = filePanel(), url = new URL(link.href, location.href);
  box.querySelector(".file-panel-title").textContent = link.title.split("\n")[0] || url.pathname;
  box.querySelector(".file-panel-away").href = url.href;
  url.searchParams.set("panel", "1"); // the page leaves out its own way home: the dashboard is behind it
  box.querySelector("iframe").src = url.href;
  box.opener = link;
  box.hidden = false;
  requestAnimationFrame(() => requestAnimationFrame(() => box.classList.add("is-open")));
  box.querySelector(".file-panel-close").focus({ preventScroll: true });
}

function shutPanel() {
  if (!panel || panel.hidden) return;
  panel.classList.remove("is-open");
  const box = panel, still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  setTimeout(() => { if (!box.classList.contains("is-open")) box.hidden = true; }, still ? 0 : 450);
  box.opener?.focus?.({ preventScroll: true });
}

document.addEventListener("click", (e) => {
  const link = e.target.closest?.("a.tile[href]");
  if (link && e.button === 0 && !(e.ctrlKey || e.metaKey || e.shiftKey || e.altKey)) {
    e.preventDefault();
    return void openPanel(link);
  }
  if (panel && !panel.hidden && !panel.contains(e.target)) shutPanel(); // a click beside the panel closes it
});
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && panel && !panel.hidden) shutPanel(); });

function tile(kind, count, { url, path: at, stale, label: called } = {}, state) {
  const [label, looks] = ALIAS[kind] || [null, kind], [own, path] = TILE[looks];
  const missing = count == null, name = called || label || own;
  const link = url && !missing;
  return h(link ? "a" : "div", { href: link ? url : null, target: link ? "_blank" : null, "data-kind": looks, class: "tile" + (missing ? " is-missing" : "") + (stale ? " is-stale" : ""),
    title: missing ? `${name}: there is no such file` : `${at || name}\n${fmt.n(count)} lines${stale ? ", changed after its page was built" : ""}${state ? "\nstate: " + state : ""}` },
    h("span", { class: "tile-name" }, sign(path), name), " ", h("b", null, missing ? "none" : fmt.n(count)),
    state ? [" ", h("span", { class: "tile-state", "data-state": state }, state)] : null);
}

// How far the tasks or the tests are: one stretch of the bar for each state, in the color of that state.
function stretches(label, total, parts) {
  if (!total) return null;
  const there = parts.filter(([, n]) => n), unmarked = parts.at(-1)[1] === total; // no mark at all: no score either
  return h("div", { class: "quest" },
    h("div", { class: "quest-text" }, h("strong", null, label), " ", h("b", null, unmarked ? "–" : `${parts[0][1]}/${total}`),
      there.map(([key, n, word]) => [" ", h("span", { class: "is-" + key }, `${n} ${word}`)])),
    h("div", { class: "quest-bar", "aria-hidden": "true" }, there.map(([key, n]) => h("i", { class: "is-" + key, style: `flex-grow:${n}` }))));
}

export function specParts(s) {
  const p = s.spec, rules = s.rules || {};
  const ruled = h("div", { class: "tiles tiles-rules" },
    tile("local", rules.local, { label: rules.name, url: rules.url && rules.url + rules.name, path: `${rules.folder}/${rules.name}` }));
  if (!p) return [h("div", { class: "spec-head" }, h("span", { class: "spec-none" }, "no feature")), ruled];
  if (!p.documents) return [h("div", { class: "spec-head" }, h("strong", null, p.feature), h("span", { class: "spec-none" }, "no spec")), ruled];
  const q = p.questions, t = p.tasks, c = p.tests, research = p.stage === "research";
  const documents = new Map(p.documents.map((d) => [d.type, d]));
  const kinds = research ? [...documents.keys()] : [...SPEC_KINDS, ...[...documents.keys()].filter((k) => !SPEC_KINDS.includes(k))];
  return [
    h("div", { class: "spec-head" },
      p.url ? h("a", { href: p.url, title: p.path }, p.feature) : h("strong", { title: p.path }, p.feature),
      h("span", { class: "spec-stage", "data-stage": p.stage }, p.stage),
      p.stale ? h("span", { class: "spec-stale", title: "A document was changed after its page was built" }, "pages out of date") : null),
    ruled,
    h("div", { class: "tiles" + (kinds.length === 5 ? " tiles-five" : "") }, kinds.map((k) => tile(k, documents.get(k)?.lines, documents.get(k), s.documents?.[k]))),
    h("div", { class: "chips" },
      p.decisions == null ? null : h("span", { class: "chip" }, h("b", null, fmt.n(p.decisions)), research ? " judgments" : " decisions"),
      q.answered ? h("span", { class: "chip is-done" }, h("b", null, fmt.n(q.answered)), " questions confirmed") : null,
      q.total - q.answered ? h("span", { class: "chip is-open" }, h("b", null, fmt.n(q.total - q.answered)), " not confirmed") : null,
      q.blocking ? h("span", { class: "chip is-failed" }, h("b", null, fmt.n(q.blocking)), " blocking") : null),
    stretches("tasks", t.total, [["done", t.done, "done"], ["doing", t.doing, "in progress"],
      ["todo", t.total - t.done - t.doing - t.unmarked, "to do"], ["unmarked", t.unmarked, "without a mark"]]),
    stretches("tests", c.total, [["done", c.passed, "passed"], ["failed", c.failed, "failed"],
      ["todo", c.total - c.passed - c.failed - c.unmarked, "not run"], ["unmarked", c.unmarked, "without a result"]]),
  ].filter(Boolean);
}

// The server knows the tmux indices. Older records have only the target and use the default numbering.
function tmuxPlace(at, position) {
  const [, name, window, pane] = /^(.*):(\d+)\.(\d+)$/.exec(at) || [null, at];
  if (pane === undefined) return { name, where: "", title: `The tmux session "${name}"` };
  const [shownWindow, screen, first] = position || [Number(window) + 1, Number(pane) + 1, window === "0"];
  return { name, where: `${first ? "" : `window ${shownWindow} `}screen ${screen}`,
    title: `The tmux session "${name}", window ${shownWindow}, screen ${screen}. tmux writes ${at}.` };
}

// The tmux session's name as a small label of its own color: the cards of one tmux session share it, and
// another session gets another. The color comes from the name, so it stays the same on every load.
function tmuxTag(name) {
  let hue = 0;
  for (const c of name) hue = (hue * 31 + c.codePointAt(0)) % 360;
  return h("span", { class: "tmux-tag", style: `--tag-hue: ${hue}` }, name);
}

// Claude writes Markdown. The row shows its words as plain text, so the marks would only stand in the way.
const plain = (text) => text.replace(/(^|\s)#{1,6}\s+/g, "$1").replace(/\[([^\]]+)\]\([^)\s]+\)/g, "$1").replace(/\*\*|`/g, "");

// The card ends with what the session's status line shows, in its three lines, with its signs and its colors.
// The user, the uncommitted change and the last commit are left out. An item with nothing to show is hidden.
// The first line is what a folded card keeps (analytics-dashboard DSGN-DB, DSGN-DD).
const STATUS_LINES = [
  [["🤖", "model", "model"], ["🧠", "effort", "effort"], ["💭", "ctx", "context"], ["💰", "cost", "cost"],
    ["🔄", "turns", "prompts"], ["🔧", "tool calls", "tool_count"]],
  [["📁", "project", "project"], ["🎯", "feature", "feature"], ["🕐", "start", "start"], ["⏱️", "elapsed", "elapsed"], ["⚡", "avg_api", "avg_api"]],
  [["🌿", "branch", "branch"], ["✏️", "claude_change", "changed"], ["📂", "", "folder"], ["🪪", "session", "session"]],
];

const statusLine = (id, line) => h("div", { class: "sl-line" }, line.map(([sign, label, field]) =>
  h("span", { class: "sl-item" }, h("span", { class: "sl-label" }, sign + (label ? " " + label + ":" : "")), " ", liveSlot(field, id))));

// A part a folded card hides. While folded it is inert: Tab does not reach it and a screen reader does not read it.
const folding = (id, n, ...parts) => h("div", { class: "live-more", id: `live-more-${id}-${n}`, inert: "" }, h("div", null, ...parts));

const liveFieldLabel = (label) => h("span", { class: "live-field-label" }, label);
const liveField = (label, value, tag = "span") =>
  h(tag, { class: tag === "div" ? "live-head live-field" : "live-field" }, liveFieldLabel(label), " ", value);

// Every card has the same order (ui PRD-I): the terminal's tab, the project or its worktree, the session's name, what was
// said last, and then what its status line shows.
// The name is the button that opens and folds the card (the W3C disclosure pattern, DSGN-DD).
const liveItem = (id) => h("li", { class: "live-item", "data-sid": id },
  h("div", { class: "live-head" }, liveField("tab", liveSlot("tab", id)), " ", liveSlot("state", id)),
  liveField("project", liveSlot("place", id), "div"),
  liveField("tmux", liveSlot("tmux-name", id), "div"),
  liveField("tmux position", liveSlot("tmux-position", id), "div"),
  h("div", { class: "live-head" }, liveFieldLabel("session"), " ",
    h("button", { type: "button", class: "live-toggle", "aria-expanded": "false", "aria-controls": `live-more-${id}-1 live-more-${id}-2` },
      h("strong", null, liveSlot("name", id))), " ", liveSlot("agent", id), " ", liveSlot("team", id)),
  h("div", { class: "live-talk" },
    h("div", { class: "live-you" }, liveSlot("prompt", id)),
    h("hr"),
    h("div", { class: "live-claude" }, liveSlot("reply", id))),
  h("div", { class: "live-task" }, liveSlot("task", id)),
  h("div", { class: "live-ask", "data-live": "ask", "data-sid": id }),
  folding(id, 1, h("div", { class: "live-spec", "data-live": "spec", "data-sid": id })),
  h("div", { class: "live-sub" }, liveSlot("doing", id)),
  h("div", { class: "live-asks", "data-live": "asks", "data-sid": id }),
  h("div", { class: "live-status" }, statusLine(id, STATUS_LINES[0]), folding(id, 2, ...STATUS_LINES.slice(1).map((line) => statusLine(id, line)))));

const REST_PAUSE_MS = 150; // how long the typing rests before the rest of the text is asked for
// The likely rest of what is typed in a session's line, dim behind the cursor; → at the end or Tab takes it (DSGN-DG).
// The server finds it. The element that shows it lies over the line, and no text of its own is ever sent.
function restOf(input, sid) {
  const typed = h("span", { class: "live-rest-typed" }), rest = h("span", { class: "live-rest" });
  const over = h("span", { class: "live-rest-line", "aria-hidden": "true", hidden: true }, typed, rest);
  let whole = "", timer = 0, turn = 0, composing = false;
  const atEnd = () => input.selectionStart === input.value.length;
  const follow = () => { over.scrollLeft = input.scrollLeft; };
  const hide = () => { clearTimeout(timer); turn++; whole = ""; over.hidden = true; };
  const show = (text) => {
    whole = text;
    typed.textContent = input.value;
    rest.textContent = text.slice(input.value.length);
    over.hidden = false;
    // A text that fills the line moves aside, so that the rest or its beginning is seen.
    input.style.paddingRight = "";
    const { paddingLeft, paddingRight } = getComputedStyle(input);
    const width = over.clientWidth - parseFloat(paddingLeft) - parseFloat(paddingRight), room = Math.min(rest.offsetWidth, width / 2);
    if (atEnd() && typed.offsetWidth + room > width) {
      input.style.paddingRight = `${parseFloat(paddingRight) + room}px`;
      input.scrollLeft = input.scrollWidth;
    }
    follow();
  };
  const later = () => {
    hide();
    if (composing || !input.value.trim()) return;
    const mine = turn;
    timer = setTimeout(async () => {
      if (document.activeElement !== input) return;
      try {
        const { text } = await post(`v2/sessions/${encodeURIComponent(sid)}/completion`, {}, { text: input.value });
        if (text && mine === turn) show(text); // else it belongs to an older text
      } catch { /* the line works without it */ }
    }, REST_PAUSE_MS);
  };
  input.addEventListener("input", later);
  input.addEventListener("focus", later);
  input.addEventListener("blur", hide);
  input.addEventListener("scroll", follow);
  input.addEventListener("compositionstart", () => { composing = true; hide(); });
  input.addEventListener("compositionend", () => { composing = false; later(); });
  input.addEventListener("keydown", (e) => {
    if (composing || e.isComposing) return;
    if (e.key === "Enter") return void hide();
    if (!whole) return;
    if (e.key === "Escape") { e.stopPropagation(); hide(); } // the next one folds the card
    else if ((e.key === "ArrowRight" || e.key === "Tab") && atEnd() && !(e.shiftKey || e.ctrlKey || e.altKey || e.metaKey)) {
      e.preventDefault();
      input.value = whole;
      input.scrollLeft = input.scrollWidth;
      later();
    }
  });
  return over;
}

// The prompt Claude Code suggests, on its button. The button stays when the suggestion changes, and with it the line below.
function suggest(button, text) {
  button.value = text || "";
  button.textContent = "💡 " + button.value;
  button.hidden = !text;
}

// What a waiting session asks, with its answers: buttons on this machine, text elsewhere (DSGN-DG).
const ASK_KIND = { choice: "choice", permission: "permission", text: "question" };
const LOGOS = new Map([
  ["claude-code", ["Claude Code", "claude"]],
  ["codex", ["Codex", "openai"]],
  ["opencode", ["OpenCode", "opencode"]],
]);

function showAgent(el, agent) {
  if (el.dataset.agent === agent) return;
  el.dataset.agent = agent;
  const [name, file] = LOGOS.get(agent) || [agent];
  el.textContent = name;
  if (!file || !CSS.supports("mask-image", "url(x)")) return;
  // Keep the text until the browser has decoded the local file.
  const image = new Image();
  image.onload = () => {
    if (el.dataset.agent !== agent) return;
    el.replaceChildren(h("span", { class: "agent-logo", role: "img", title: name, "aria-label": name,
      style: { maskImage: `url(/agents/${file}.svg)` } }));
  };
  image.src = `/agents/${file}.svg`;
}
const NEW_PROMPT_MS = 1500; // how long a permission prompt that follows another question takes no click
function askParts(s, canSend, follows) {
  const { ask } = s;
  const prompt = ask.kind === "prompt"; // a session at its empty prompt: it takes a new prompt (DSGN-DK)
  if (prompt && !canSend && !ask.suggestion) return [];
  const said = h("span", { class: "live-ask-note", role: "status" },
    ask.flag ? "answer in the terminal: " + ask.flag : canSend || prompt ? "" : ask.answers.length || ask.free !== null ? "answer on this machine" : "");
  const controls = [];
  const send = async (answer) => {
    if (controls.some((el) => el.disabled)) return; // one was sent, or the prompt is new
    for (const el of controls) el.disabled = true;
    said.textContent = "sending…";
    try {
      await post(`v2/sessions/${encodeURIComponent(s.id)}/answer`, {}, { mark: ask.mark, ...answer });
      said.textContent = "sent";
    } catch (err) {
      said.textContent = String(err.message || err).replace(/^\d+ /, "");
      for (const el of controls) el.disabled = false;
    }
  };
  const answers = ask.answers.map((a) => {
    const text = `${a.recommended ? "★ " : ""}${a.key}. ${plain(a.label)}`;
    const attrs = { class: "live-answer" + (a.recommended ? " is-recommended" : ""), title: a.hint || "" };
    if (!canSend) return h("span", attrs, text);
    const button = h("button", { ...attrs, type: "button", onclick: () => send({ key: a.key }) }, text);
    controls.push(button);
    return button;
  });
  let line = null, input = null;
  if (canSend && ask.free !== null) {
    input = h("input", { type: "text", class: "live-free", maxlength: "2000", autocomplete: "off", "aria-label": prompt ? "A prompt for the session" : "Your answer",
      placeholder: ask.kind === "permission" ? `No, and tell ${s.agent === "codex" ? "Codex" : "Claude"} what to do instead` : prompt ? "Send a prompt" : "Type an answer" });
    const button = h("button", { type: "submit" }, "Send");
    controls.push(input, button);
    line = h("form", { class: "live-free-line", onsubmit: (e) => { e.preventDefault(); if (input.value.trim()) send({ text: input.value }); } },
      input, restOf(input, s.id), button);
  }
  // The prompt Claude Code suggests: a click, or → in the empty box, puts it in the box to send or change, as → does in the terminal.
  let offered = null;
  if (input) {
    const take = () => { input.value = offered.value; input.focus(); input.dispatchEvent(new Event("input")); };
    offered = h("button", { type: "button", class: "live-suggestion", title: "Put it in the box", hidden: true, onclick: take });
    suggest(offered, ask.suggestion);
    input.addEventListener("keydown", (e) => { if (e.key === "ArrowRight" && !input.value && offered.value && !e.isComposing) { e.preventDefault(); take(); } });
    controls.push(offered);
  } else if (ask.suggestion) offered = h("span", { class: "live-suggestion" }, "💡 " + ask.suggestion);
  const asked = ask.kind === "text" || prompt ? null : h("div", { class: "live-ask-q" },
    h("span", { class: "live-ask-kind" }, ASK_KIND[ask.kind] || ask.kind), " ", plain(ask.question));
  // The whole command, with no edge to scroll past: what is allowed here has been shown (walter-worker-swarm DSGN-N).
  const command = ask.command ? h("pre", { class: "raw", style: { maxHeight: "none" } }, ask.command) : null;
  if (follows && ask.kind === "permission" && controls.length) { // a click meant for the question before it
    for (const el of controls) el.disabled = true;
    said.textContent = "This is a new prompt.";
    setTimeout(() => { for (const el of controls) el.disabled = false; said.textContent = ""; }, NEW_PROMPT_MS);
  }
  return [asked, command, answers.length ? h("div", { class: "live-answers" }, answers) : null, offered, line, said].filter(Boolean);
}

// Opens or folds a card. An open card stays where it is until it folds (DSGN-DA).
function unfold(li, open) {
  if (!li || li.classList.contains("is-open") === open) return;
  li.classList.toggle("is-open", open);
  li.querySelector(".live-toggle").setAttribute("aria-expanded", String(open));
  for (const part of li.querySelectorAll(".live-more")) part.inert = !open;
  li.dispatchEvent(new Event("fold", { bubbles: true }));
}

// A resting pointer opens a card and leaving folds it, each after a moment, so a pointer that passes opens nothing.
// On a touch screen, where a tapped element stays hovered, taps decide instead. Keyboard: the name button, and Escape.
const REST_MS = 200, GRACE_MS = 300;
function watchCards(board) {
  const timers = new WeakMap();
  let pointer = "mouse";
  const later = (li, ms, fn) => { clearTimeout(timers.get(li)); timers.set(li, setTimeout(fn, ms)); };
  const card = (e) => e.target.closest?.(".live-item:not(.is-leaving)");
  // The page is left without notice, so the listeners on the document take themselves away once the board is gone.
  const seen = (e) => { if (!board.isConnected) return void document.removeEventListener("pointerdown", seen, true); pointer = e.pointerType; };
  const away = (e) => {
    if (!board.isConnected) return void document.removeEventListener("click", away, true);
    if (pointer === "touch" && !board.contains(e.target)) for (const li of board.querySelectorAll(".live-item.is-open")) unfold(li, false);
  };
  document.addEventListener("pointerdown", seen, true);
  document.addEventListener("click", away, true);
  const left = (li) => later(li, GRACE_MS, () => { if (!li.contains(document.activeElement)) unfold(li, false); });
  // Chrome sends no pointerout when the text under the pointer was replaced a moment before; what the pointer reaches next says where it was.
  const reached = (e) => {
    if (!board.isConnected) return void document.removeEventListener("pointerover", reached, true);
    const li = e.relatedTarget?.closest?.(".live-item:not(.is-leaving)");
    if (e.pointerType !== "touch" && li && board.contains(li) && !li.contains(e.target)) left(li);
  };
  document.addEventListener("pointerover", reached, true);
  board.addEventListener("pointerover", (e) => {
    const li = card(e);
    if (e.pointerType === "touch" || !li || li.contains(e.relatedTarget)) return;
    later(li, REST_MS, () => unfold(li, true));
  });
  board.addEventListener("pointerout", (e) => {
    const li = card(e);
    if (e.pointerType === "touch" || !li || li.contains(e.relatedTarget)) return;
    left(li);
  });
  board.addEventListener("click", (e) => {
    const li = card(e), touch = pointer === "touch";
    if (touch) for (const other of board.querySelectorAll(".live-item.is-open")) if (other !== li) unfold(other, false);
    if (!li) return;
    if (e.target.closest(".live-toggle")) return void unfold(li, !li.classList.contains("is-open"));
    if (touch && !(li.classList.contains("is-open") && e.target.closest("a"))) unfold(li, !li.classList.contains("is-open"));
  });
  board.addEventListener("keydown", (e) => {
    const li = card(e);
    if (e.key !== "Escape" || !li?.classList.contains("is-open")) return;
    unfold(li, false);
    li.querySelector(".live-toggle").focus();
  });
  board.addEventListener("focusout", (e) => {
    const li = card(e);
    if (li && !li.contains(e.relatedTarget) && !li.matches(":hover")) unfold(li, false);
  });
}

// A value in one of the status line's colors: low green, mid yellow, high orange, full red.
const staged = (text, stage) => h("span", { class: "sl-stage", "data-stage": stage }, text);

// How full the context is, as a bar that runs from green through yellow and orange to red.
// The bar shows as much of that run as is used.
function contextBar(percent) {
  const p = Math.max(0, Math.min(100, percent));
  return [h("span", { class: "ctx-bar", "aria-hidden": "true" }, h("span", { class: "ctx-rest", style: `width: ${100 - p}%` })),
    " ", staged(p + "%", p < 50 ? "low" : p < 70 ? "mid" : p < 85 ? "high" : "full")];
}

// 3725 seconds as the status line writes it: 1h2m, 12m or 40s.
const span = (s) => s >= 3600 ? `${Math.floor(s / 3600)}h${Math.floor((s % 3600) / 60)}m` : s >= 60 ? `${Math.floor(s / 60)}m` : `${Math.floor(s)}s`;

// Every card that stands somewhere else after a redraw glides from where it was to where it is now, on a
// slow arc, and a few fading outlines follow it so the way it went stays visible a moment (FLIP).
// `seen` holds where each card was before the redraw, as the eye saw it; `laid` where the layout put it last.
function glide(board, seen, laid) {
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  for (const el of board.querySelectorAll(".live-item:not(.is-leaving)")) {
    const sid = el.dataset.sid, at = el.offsetLeft + "," + el.offsetTop;
    const moved = laid.has(sid) && laid.get(sid) !== at;
    laid.set(sid, at);
    const from = seen.get(sid);
    if (!from || (!moved && !el.classList.contains("is-new")) || still) continue;
    // It came from another group: the old card goes at once and this one flies in from where that one stood.
    for (const old of board.querySelectorAll(`.live-item.is-leaving[data-sid="${CSS.escape(sid)}"]`)) old.remove();
    el.classList.remove("is-new");
    for (const a of el.getAnimations()) if (a.id === "glide") a.cancel();
    const to = el.getBoundingClientRect();
    const dx = from.left - to.left, dy = from.top - to.top;
    if (Math.abs(dx) + Math.abs(dy) < 2) continue;
    const lift = Math.min(90, 20 + Math.hypot(dx, dy) * 0.2); // the arc bows upward, more for a longer way
    const frames = [];
    for (let i = 0; i <= 16; i++) {
      const t = i / 16, u = 1 - t; // a quadratic curve from (dx, dy) to (0, 0) through a raised middle
      const x = u * u * dx + 2 * u * t * (dx / 2), y = u * u * dy + 2 * u * t * (dy / 2 - lift);
      const up = Math.sin(Math.PI * t);
      frames.push({ offset: t, transform: `translate(${x}px, ${y}px) scale(${1 + 0.04 * up}) rotate(${(dx > 0 ? -1 : 1) * 1.5 * up}deg)`,
        boxShadow: `0 ${4 + 14 * up}px ${8 + 24 * up}px rgba(0, 0, 0, ${0.15 + 0.3 * up})` });
    }
    const timing = { duration: MOVE_MS, easing: "cubic-bezier(0.45, 0, 0.25, 1)" };
    el.classList.add("is-moving");
    const anim = el.animate(frames, timing);
    anim.id = "glide";
    anim.onfinish = anim.oncancel = () => el.classList.remove("is-moving");
    for (let n = 1; n <= TRAIL; n++) {
      const ghost = h("div", { class: "live-ghost", style: `left: ${el.offsetLeft}px; top: ${el.offsetTop}px; width: ${el.offsetWidth}px; height: ${el.offsetHeight}px` });
      board.append(ghost);
      const fade = 0.5 - n * 0.12;
      ghost.animate(frames.map((f) => ({ offset: f.offset, transform: f.transform, opacity: f.offset < 0.9 ? fade : 0 })),
        { ...timing, delay: n * 110, fill: "backwards" }).onfinish = () => ghost.remove();
    }
  }
}

const liveGroup = (key, byState) => {
  const name = h("span", { class: "live-name" }, key || "no project");
  return h("section", { class: "live-project" },
    h("h3", null, byState || !key ? name : liveField("project", name), " ", h("span", { class: "live-count" })), h("ul", null));
};

// By project, the sessions of one checkout stand together under its folder's name and the branch there
// (walter-worker-swarm DSGN-L). The key of such a group is the project and the checkout, a line break between them.
const projectOf = (key) => key.split("\n")[0];
const checkoutOf = (key) => key.split("\n")[1];
const folderOf = (key) => {
  const checkout = checkoutOf(key);
  return checkout.replace(/\/+$/, "").split("/").pop() || checkout || "no folder";
};
const liveCheckout = (key) => {
  const checkout = checkoutOf(key);
  const folder = h("span", { class: "live-folder", title: checkout }, folderOf(key));
  return h("li", { class: "live-checkout" },
    h("h4", null, checkout ? liveField("folder", folder) : folder, " ",
      liveField("branch", h("span", { class: "live-branch" })), " ", h("span", { class: "live-count" })),
    h("ul", null));
};

// How many sessions are in each state, in words: "2 working · 1 idle".
const tally = (sessions) => Object.keys(LIVE_SHORT).map((state) => [sessions.filter((s) => s.state === state).length, LIVE_SHORT[state]])
  .filter(([count]) => count).map(([count, label]) => `${count} ${label}`).join(" · ");

// The order of the cards of one group: by the name the card shows, A to Z, so a card stays where the alphabet puts
// it when its state changes (analytics-dashboard ARD-CT). A team stands together, its lead first, where the first
// of its cards would stand.
function inOrder(sessions, called) {
  const sorted = [...sessions].sort((a, b) =>
    called(a).localeCompare(called(b), undefined, { sensitivity: "base", numeric: true }) || a.id.localeCompare(b.id));
  const teams = new Map(); // the lead's session, or the session itself when it is in no team → its cards
  for (const s of sorted) {
    const lead = s.lead ? s.id : s.lead_session || s.team || s.id;
    teams.set(lead, [...(teams.get(lead) || []), s]);
  }
  return [...teams].flatMap(([lead, cards]) => cards.sort((a, b) => (b.id === lead) - (a.id === lead)));
}

// How a model that the session asked with `ww ask` stands. Which have a line and what the last line counts is said by `card` in asks.py.
const askedState = (a, now) => a.state === "running" ? age(now - a.started) : a.state === "failed" ? "failed" + (a.reason ? ": " + a.reason : "")
  : "done" + (a.seconds == null ? "" : " in " + age(a.seconds));

// `ask` gives the sessions; the sample page has its own (ui DSGN-D).
export function watchLive(root, ask = () => api("v2/sessions/live")) {
  let data = { now: 0, sessions: [] }, ahead = 0, ticks = 0, loaded = false, drawn = false, why = "";
  const most = new Map(); // a count is never drawn lower than it was a moment ago
  const names = new Map(); // Claude Code names a session only while it runs; a closed one keeps the name it had
  const board = root.querySelector(".live-board"), none = root.querySelector(".live-none");
  const aside = root.querySelector(".live-scripts"), old = root.querySelector(".live-old");
  let scripts = false; // whether the sessions a script runs stand on the board too
  const groups = new Map(), items = new Map(); // project or state → its group; checkout or state → (session id → its row)
  const subs = new WeakMap(); // a project's group → (checkout → its group there)
  const called = (s) => s.name || names.get(s.id) || "session " + s.id.slice(0, 8); // the name the card shows
  const laid = new Map(); // session id → where the layout last put its card
  const placed = new Map(), order = new Map(); // session id → its group; group → its cards in the order last drawn
  if (board) watchCards(board);
  let view = "project";
  try { if (localStorage.getItem(VIEW_KEY) === "state") view = "state"; } catch { /* storage is off: by project */ }

  const fill = (el, s, now) => {
    const field = el.dataset.live;
    if (field === "state") {
      // Rebuilt only when the state changes: redrawing it would restart the blink.
      const label = (LIVE_LABEL[s.state] || s.state) + (READY_FOR[s.ready_for] || "");
      if (el.dataset.state !== s.state || el.dataset.label !== label) {
        const host = el.closest("tr, .live-item");
        if (el.dataset.state && host) replay(host, "is-changed");
        el.dataset.state = s.state;
        el.dataset.label = label;
        el.className = "live live-" + s.state;
        // Idle, waiting and ready have a little figure that moves; the other states keep their dot.
        const sign = LIVE_FIGURE[s.state] ? h("span", { class: "live-figure", "aria-hidden": "true" }, LIVE_FIGURE[s.state])
          : h("span", { class: "live-dot", "aria-hidden": "true" });
        el.replaceChildren(h("span", { class: "live-label" }, sign, label), " ", h("span", { class: "live-age" }));
        host?.classList.toggle("is-working", s.state === "working");
        host?.classList.toggle("is-closed", s.state === "ended");
      }
      el.lastChild.textContent = s.since ? age(now - s.since) : "";
    } else if (field === "name") {
      if (s.name) names.set(s.id, s.name);
      el.textContent = names.get(s.id) || "session " + s.id.slice(0, 8);
    } else if (field === "tab") {
      el.textContent = s.tab || "";
      el.title = s.tab ? "The terminal's tab it is open in" : "";
    } else if (field === "place") {
      el.textContent = s.place || "";
    } else if (field === "project") {
      el.textContent = s.project || "no project";
    } else if (field === "agent") {
      showAgent(el, s.agent || "claude-code");
    } else if (field === "team") {
      // A lead says how many of its teammates run; a teammate, its name in the team and whose team it is.
      const mates = s.lead ? data.sessions.filter((m) => m.lead_session === s.id && m.state !== "ended").length : 0;
      const lead = data.sessions.find((m) => m.id === s.lead_session);
      el.textContent = (s.lead ? `lead · ${mates} teammate${mates === 1 ? "" : "s"}`
        : s.team ? `teammate ${s.agent_name || "?"} of ${lead ? called(lead) : s.lead_session ? "session " + s.lead_session.slice(0, 8) : s.team}` : "");
      el.title = s.lead ? "It leads a team; the count is of the teammates that run now" : s.team ? "The team " + s.team : "";
      el.closest(".live-item")?.classList.toggle("is-teammate", !!s.team && !s.lead);
    } else if (field === "task") {
      el.textContent = s.task ? "task: " + s.task : "";
      el.title = s.task || ""; // the whole of it shows on hover
    } else if (field === "context") {
      const c = s.context;
      if (c && c.tokens == null) { // shortened, and no reply since: its size is not known yet
        el.textContent = "just compacted";
        el.title = (c.compacted ? `It held ${fmt.n(c.compacted)} tokens. ` : "") + "The next reply gives its new size.";
        return;
      }
      if (!c || c.percent == null) el.textContent = !c ? "" : fmt.n(Math.round(c.tokens / 1000)) + "k tokens";
      else el.replaceChildren(...contextBar(c.percent));
      el.title = c ? fmt.n(c.tokens) + " tokens in the context" : "";
    } else if (field === "cost") {
      // The status line's figure: it is newer than the one in the database, which stays where there is none.
      if (s.status?.cost == null) return;
      // Colored as the status line colors it: up to $1 green, up to $3 yellow, above that red.
      el.replaceChildren(staged(fmt.money(s.status.cost), s.status.cost > 3 ? "full" : s.status.cost > 1 ? "mid" : "low"));
      el.title = "As the status line showed it " + fmt.ago(new Date(s.status.at * 1000).toISOString());
    } else if (field === "changed") {
      if (!s.status) return void (el.textContent = "");
      const { added, removed } = s.status;
      el.replaceChildren(...(added || removed ? [staged("+" + fmt.n(added || 0), "low"), "/", staged("−" + fmt.n(removed || 0), "full")] : ["clean"]));
      el.title = "Lines Claude added and removed";
    } else if (field === "model") {
      el.textContent = s.status?.model || "";
    } else if (field === "effort") {
      const effort = s.status?.effort || "";
      el.replaceChildren(effort ? staged(effort, { low: "low", medium: "mid", high: "full", max: "max" }[effort] || "high") : "");
    } else if (field === "feature") {
      const feature = s.spec?.feature;
      el.replaceChildren(feature ? h("span", { class: "sl-feature" }, feature) : staged("none", "full"));
    } else if (field === "start" || field === "elapsed" || field === "avg_api") {
      // Claude Code counts the run in milliseconds; the start is that much before the status line last drew.
      const { at, elapsed, api } = s.status || {};
      const turns = s.prompts || 0;
      if (field === "start") el.textContent = at && elapsed != null
        ? new Date((at - elapsed / 1000) * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hourCycle: "h23" }) : "";
      else if (field === "elapsed") el.replaceChildren(elapsed == null ? "" : staged(span(elapsed / 1000), elapsed > 3_600_000 ? "full" : elapsed > 1_800_000 ? "mid" : "low"));
      else if (api == null || !turns) el.textContent = "";
      else {
        const each = api / turns;
        el.replaceChildren(staged(each >= 1000 ? (each / 1000).toFixed(1) + "s" : Math.round(each) + "ms", each > 8000 ? "full" : each > 3000 ? "mid" : "low"));
        el.title = "The time each turn waited on the model, on average";
      }
    } else if (field === "branch") {
      el.textContent = s.branch || "";
    } else if (field === "folder") {
      el.textContent = (s.cwd || "").replace(/^\/home\/[^/]+|^\/Users\/[^/]+/, "~");
      el.title = s.cwd || "";
    } else if (field === "session") {
      el.textContent = `${names.get(s.id) || s.name || "?"}#${s.id.slice(0, 8)}`;
    } else if (field === "spec") {
      // Rebuilt only when something in it changes, so a link is not pulled away under the pointer.
      const sign = JSON.stringify([s.spec, s.rules, s.documents]);
      if (el.dataset.sign === sign) return;
      el.dataset.sign = sign;
      el.replaceChildren(...specParts(s));
    } else if (field === "tmux" || field === "tmux-name" || field === "tmux-position") {
      const sign = JSON.stringify([s.tmux, s.tmux_position]);
      if (el.dataset.sign === sign) return;
      el.dataset.sign = sign;
      const place = s.tmux ? tmuxPlace(s.tmux, s.tmux_position) : null;
      if (!place) el.replaceChildren();
      else if (field === "tmux-position") el.textContent = place.where;
      else if (field === "tmux-name") el.replaceChildren(tmuxTag(place.name));
      else el.replaceChildren(tmuxTag(place.name), place.where ? " · " + place.where : "");
      el.title = place ? place.title : "";
    } else if (field === "prompt") {
      el.textContent = s.prompt ? "you: " + s.prompt : "";
      el.title = s.prompt || ""; // the whole of what is kept shows on hover
    } else if (field === "reply") {
      const speaker = !s.agent || s.agent === "claude-code" ? "claude" : s.agent.toLowerCase();
      el.textContent = s.reply ? speaker + ": " + plain(s.reply) : "";
      el.title = plain(s.reply || "");
      // A question is read whole, with its answers; another reply keeps to a few lines.
      el.parentNode.classList.toggle("is-question", !!s.question);
      // Who spoke last stands last: the user while Claude works, else Claude.
      el.parentNode.parentNode.classList.toggle("is-answered", s.state === "working");
    } else if (field === "ask") {
      // Rebuilt only when the question or the right to answer changes, so a line being typed is not lost.
      // A new suggestion alone goes on its button, so that the cursor and the dim rest stay too.
      // Another machine gets no mark of a permission prompt, so its words count too.
      const button = el.querySelector("button.live-suggestion");
      if (s.ask && button && button.value !== (s.ask.suggestion || "")) {
        if (button.disabled) el.dataset.sign = ""; // a prompt was sent, and the session is ready for the next one
        else suggest(button, s.ask.suggestion);
      }
      const sent = el.querySelector(".live-free:disabled");
      if (sent && s.ask?.kind === "prompt" && el.dataset.since !== String(s.since)) { // it was done before this look at it
        sent.value = "";
        el.dataset.sign = "";
      }
      el.dataset.since = s.since;
      const sign = s.ask ? JSON.stringify([s.ask.mark, data.can_send, data.can_send ? null : s.ask.suggestion, s.ask.question, s.ask.answers]) : "";
      if (el.dataset.sign === sign) return;
      el.dataset.sign = sign;
      const typed = el.querySelector(".live-free")?.value; // what is being typed outlives a new question
      const follows = el.dataset.mark !== undefined && el.dataset.mark !== s.ask?.mark; // it showed another question before
      if (s.ask) el.dataset.mark = s.ask.mark;
      el.replaceChildren(...(s.ask ? askParts(s, data.can_send, follows) : []));
      const box = el.querySelector(".live-free");
      if (typed && box) box.value = typed;
    } else if (field === "doing") {
      // What the session is on: the last tool of the turn, or what it waits for.
      const open = s.state === "working" || s.state === "waiting" || s.background;
      const sign = open ? [s.state, s.background, s.tool, s.detail, s.waiting_for, s.question].join("\n") : "";
      if (el.dataset.sign === sign) return;
      el.dataset.sign = sign;
      // A running session no hook has recorded has no last event, and nothing is known of its turn.
      // A question stands above, as what Claude said last.
      el.replaceChildren(...(s.background ? ["a program still runs in the background"] : !open || s.question ? [] : s.tool ? [h("code", null, s.tool), " ", s.detail || ""]
        : [s.state === "waiting" ? s.waiting_for || "your answer" : s.last ? "thinking" : ""]));
      if (open) replay(el, "is-fresh");
    } else if (field === "asks") {
      // Rebuilt only when a line changes; the time of a running one counts on in its place.
      const { own, last } = s.asks[el.closest(".is-open") ? "open" : "folded"];
      const sign = JSON.stringify([own.map((a) => [a.tool, a.model, a.role, a.state, a.state === "running" || askedState(a, now)]), last]);
      if (el.dataset.sign !== sign) {
        el.dataset.sign = sign;
        el.replaceChildren(...own.map((a) => h("div", { class: "live-asked" }, h("span", { class: "asked-tool" }, a.tool), h("span", { class: "asked-model" }, " " + a.model),
          a.role ? h("span", { class: "asked-role" }, " · " + a.role) : null, h("span", { class: "asked-state", "data-state": a.state }))), last ? h("div", null, last) : "");
      }
      own.forEach((a, i) => { el.children[i].lastChild.textContent = " · " + askedState(a, now); });
    } else if (field === "active_min") {
      el.textContent = fmt.mins(s.active_min == null ? null : s.active_min + (s.state === "working" ? (now - data.now) / 60 : 0));
    } else {
      if (s[field] == null) return void (el.textContent = fmt.n(null)); // nothing was counted yet
      const key = s.id + field, value = Math.max(most.get(key) || 0, s[field]);
      most.set(key, value);
      if (el.dataset.n !== undefined && value > Number(el.dataset.n)) replay(el, "is-bumped");
      el.dataset.n = value;
      el.textContent = fmt.n(value);
      if (field === "prompts") el.dataset.stage = value > 100 ? "mid" : "low"; // the status line's turns turn yellow past 100
    }
  };

  const drawBoard = (now) => {
    const byState = view === "state";
    // The four columns stand even when empty; a session whose state is not known goes with the idle ones.
    const grouped = new Map(byState ? COLUMNS.map((key) => [key, []]) : []);
    let shown = 0, ran = 0, waiting = 0;
    // An open card is held: it keeps its group and its place in it until it folds (DSGN-DD).
    const held = new Set([...board.querySelectorAll(".live-item.is-open:not(.is-leaving)")].map((li) => li.dataset.sid));
    for (const s of data.sessions) {
      if (s.state === "ended" && (byState || !(now - s.since < LINGER_S))) continue;
      if (s.by_script && ++ran && !scripts) continue;
      const due = !byState ? (s.project || "") + "\n" + (s.checkout || "") : grouped.has(s.state) ? s.state : "idle";
      const key = held.has(s.id) && placed.has(s.id) ? placed.get(s.id) : due;
      placed.set(s.id, key);
      grouped.set(key, [...(grouped.get(key) || []), s]);
      shown++;
      if (s.state === "waiting") waiting++;
    }
    const quiet = !drawn; // what is there when the page opens does not come in with a movement
    const seen = new Map([...board.querySelectorAll(".live-item")].map((el) => [el.dataset.sid, el.getBoundingClientRect()]));
    const tops = byState ? COLUMNS : [...new Set([...grouped.keys()].map(projectOf))]
      .sort((a, b) => (a || "no project").localeCompare(b || "no project"));
    sync(board, groups, tops, (key) => liveGroup(key, byState), quiet);
    for (const key of items.keys()) if (!grouped.has(key)) items.delete(key);
    for (const top of byState ? [] : tops) {
      // A project's checkouts go by the name of their folder, A to Z, after the folder that holds them;
      // the project says how its sessions stand.
      const above = (key) => grouped.get(key).some((s) => s.above_checkouts);
      const group = groups.get(top), keys = [...grouped.keys()].filter((key) => projectOf(key) === top)
        .sort((a, b) => above(b) - above(a) || folderOf(a).localeCompare(folderOf(b), undefined, { sensitivity: "base", numeric: true }) || a.localeCompare(b));
      if (!subs.has(group)) subs.set(group, new Map());
      sync(group.lastChild, subs.get(group), keys, liveCheckout, quiet);
      group.querySelector(".live-count").textContent = tally(keys.flatMap((key) => grouped.get(key)));
    }
    for (const [key, sessions] of grouped) {
      const ids = inOrder(sessions.filter((s) => !held.has(s.id)), called).map((s) => s.id);
      const before = order.get(key) || [];
      for (const id of sessions.filter((s) => held.has(s.id)).map((s) => s.id)
        .sort((a, b) => before.indexOf(a) - before.indexOf(b))) {
        const at = before.indexOf(id);
        ids.splice(at < 0 ? ids.length : Math.min(at, ids.length), 0, id);
      }
      order.set(key, ids);
      if (!items.has(key)) items.set(key, new Map());
      const group = byState ? groups.get(key) : subs.get(groups.get(projectOf(key))).get(key);
      sync(group.lastChild, items.get(key), ids, liveItem, quiet);
      if (byState) group.dataset.column = key;
      else {
        const folder = checkoutOf(key);
        group.querySelector(".live-branch").textContent = sessions.find((s) => (s.checkout || "") === folder && s.branch)?.branch || "";
      }
      group.querySelector(".live-count").textContent = String(sessions.length);
    }
    if (!quiet) glide(board, seen, laid);
    else for (const el of board.querySelectorAll(".live-item")) laid.set(el.dataset.sid, el.offsetLeft + "," + el.offsetTop);
    none.dataset.shown = shown;
    none.hidden = shown > 0 || !loaded || !!why; // missing data is not "no session"
    aside.hidden = !ran;
    aside.firstChild.textContent = `${ran} run by a script or in a temporary folder. `;
    aside.lastChild.textContent = scripts ? "Hide" : "Show";
    // The tab's title says how many wait for the owner, so it is seen while another tab is in front.
    if (root.isConnected) document.title = (waiting ? `(${waiting}) ` : "") + document.title.replace(WAITING_IN_TITLE, "");
    drawn = loaded;
  };

  // Says why the board could not be loaded and since when it is old. Written only when that changes, so a reader hears it once.
  const drawOld = () => {
    const since = loaded ? fmt.second(new Date((data.now + ahead) * 1000).toISOString()).slice(-8) : "";
    const [head, rest] = !why ? ["", ""] : !loaded ? ["The running sessions could not be loaded.", ` ${why}`]
      : [`Not updated since ${since}.`, ` ${why} ${none.dataset.shown > 0 ? "The sessions are shown as they were then." : "No session was running then."}`];
    old.hidden = !why;
    if (old.firstChild.textContent !== head + rest) old.firstChild.replaceChildren(strong(head), rest);
  };

  const clock = () => why ? data.now : Date.now() / 1000 - ahead; // old states do not grow older
  // An open card has other lines of asked models than a folded one.
  board?.addEventListener("fold", (e) => {
    const s = data.sessions.find((s) => s.id === e.target.dataset.sid);
    if (s) fill(e.target.querySelector('[data-live="asks"]'), s, clock());
  });

  const draw = () => {
    const now = clock();
    if (board) { drawBoard(now); drawOld(); } // the Session history page has the table only
    const byId = new Map(data.sessions.map((s) => [s.id, s]));
    for (const el of root.querySelectorAll("[data-live]")) {
      const s = byId.get(el.dataset.sid);
      if (s && !el.closest(".is-leaving")) fill(el, s, now);
    }
  };

  const show = (key) => {
    if (key !== view) {
      view = key;
      try { localStorage.setItem(VIEW_KEY, key); } catch { /* storage is off: kept until the page is left */ }
      board.replaceChildren();
      groups.clear();
      items.clear();
      drawn = false; // the same sessions in another order are no news
    }
    board?.classList.toggle("by-state", view === "state");
    for (const button of root.querySelectorAll(".live-views button")) button.setAttribute("aria-pressed", String(button.value === view));
    draw();
  };
  for (const button of root.querySelectorAll(".live-views button")) button.addEventListener("click", () => show(button.value));
  aside?.lastChild.addEventListener("click", () => { scripts = !scripts; draw(); });

  const load = async () => {
    try {
      data = await ask();
      ahead = Date.now() / 1000 - data.now; // this clock against the server's
      loaded = true;
      why = "";
    } catch (e) { why = e.message; } // the last states stay; the next try may get through
    draw();
  };
  old?.lastChild.addEventListener("click", async (e) => {
    e.target.disabled = true;
    await load();
    e.target.disabled = false;
  });

  // The page is put in only after the first answer, so the root is not yet in the document while that answer is slow.
  // Only a root that was in it and is gone again means the user left; one never put in is given up after a minute.
  let mounted = false, waited = 0;
  const timer = setInterval(() => {
    if (root.isConnected) mounted = true;
    else if (mounted || ++waited > 60) return clearInterval(timer); // the user left the page
    else return;
    if (++ticks % POLL_S === 0) load(); else draw();
  }, 1000);
  show(view);
  return load();
}

// The board, the choice of its view above it, and what it says when it is empty or old. `watchLive` fills them.
export const liveBoard = () => [
  h("div", { class: "seg live-views", role: "group", "aria-label": "Group the running sessions" }, VIEWS.map(([key, label]) =>
    h("button", { type: "button", value: key }, label))),
  h("div", { class: "live-old actions", hidden: true }, h("p", { role: "status" }), h("button", { type: "button" }, "Try again")),
  h("div", { class: "live-board", "aria-label": "Sessions running now" }),
  h("p", { class: "note live-none", hidden: true }, "No session is running."),
  h("p", { class: "note live-scripts", hidden: true }, h("span"), h("button", { type: "button", class: "copy" }))];

export async function livePage() {
  const root = h("div", { class: "live-page" }, pageHead("Live", "The sessions running now, with the feature each one works on."), ...liveBoard());
  await watchLive(root);
  return root;
}

// The search bar of the Session history. The words stand in the page's address, so a reload and a filter keep them.
export function searchBar(q) {
  const input = h("input", { type: "search", name: "q", value: q, "aria-label": "Search the sessions",
    placeholder: "Words said in a session; put a phrase in \"quotes\"" });
  const go = (words) => { location.hash = href("sessions", { q: words.trim() }).slice(1); };
  return h("form", { class: "filters inline session-search", role: "search", onsubmit: (e) => { e.preventDefault(); go(input.value); } },
    h("label", { class: "filter grow" }, h("span", null, "Search what was said"), input),
    h("button", { type: "submit", class: "copy" }, "Search"),
    q ? h("button", { type: "button", class: "clear", onclick: () => go("") }, "Clear search") : null);
}

// The sessions found, in the owner's order of columns (DSGN-DX). A session without a summary is described by what was found in it.
async function searchPage(q) {
  const head = (lead) => [pageHead("Session history", lead), searchBar(q)];
  let d;
  try { d = await api("v2/sessions/search", { q }, { filtered: true }); }
  catch (e) {
    const page = h("div", { class: "history-page" }, head(null), failed("The search did not work.", e.message, async (press) => {
      press.target.disabled = true;
      page.replaceWith(await searchPage(q)); // does nothing when the user has moved on
    }));
    return page;
  }
  const words = d.terms.map((t) => `“${t}”`).join(" and "), n = d.rows.length;
  const root = h("div", { class: "history-page" },
    head(!n ? `No recorded message holds ${words}.` : n < d.most ? `${fmt.n(n)} ${n === 1 ? "session holds" : "sessions hold"} ${words} in one message, the newest first.`
      : `The ${fmt.n(n)} newest sessions that hold ${words} in one message. Add a word to find fewer.`),
    table({
      resize: "search", emptyText: "Nothing was found. All words must stand in one message, and the filters above apply.",
      cols: [
        { key: "matched_at", label: "Time", title: "When the newest message that holds the words was written", render: (r) => fmt.second(r.matched_at), width: "10.5rem" },
        { key: "name", label: "Name", render: (r) => r.name && h("span", { class: "session-name" }, r.name) },
        { key: "outcome", label: "Description", sort: (r) => r.outcome || r.snippet, render: (r) => [
          r.outcome ? h("div", { class: "clip" }, r.outcome) : null,
          h("div", { class: "found", title: `${fmt.n(r.matches)} messages found` }, r.snippet)] },
        { key: "first_prompt", label: "First prompt", render: (r) => h("span", { class: "clip" }, r.first_prompt) },
        { key: "cwd", label: "Directory", render: (r) => h("code", { class: "found-in" }, r.cwd) },
        { key: "resume", label: "Copy", sort: (r) => r.resume?.command, render: (r) => [
          liveSlot("state", r.id), // a session that runs now is not to be resumed a second time: its button is hidden
          r.resume?.command ? copyButton("Copy resume", r.resume.command)
            : r.resume && h("span", { class: "note", title: r.resume.reason }, "cannot be resumed")] },
      ],
      rows: d.rows, expand: sessionDetail,
    }));
  await watchLive(root);
  return root;
}

export async function sessionsPage(extra) {
  if ((extra.q || "").trim()) return searchPage(extra.q.trim());
  const sort = extra.sort || "recent";
  const data = await api("v2/sessions", { limit: 10000, sort }, { filtered: true });
  const root = h("div", { class: "history-page" },
    pageHead("Session history", `${fmt.n(data.total)} sessions match.`),
    searchBar(""),
    h("div", { class: "seg", role: "group", "aria-label": "Sort" }, SORTS.map(([key, label]) =>
      h("a", { href: href("sessions", { sort: key }), "aria-pressed": String(sort === key), role: "button" }, label))),
    table({
      limit: 50,
      resize: "sessions",
      // Under the state, the tmux pane the session runs in: where to go to carry on with it.
      cols: [{ key: "live", label: "State", render: (r) => [liveSlot("state", r.id), h("div", { class: "live-where" }, liveSlot("tmux", r.id)),
        r.resume?.command ? copyButton("Copy resume", r.resume.command) : null] }, ...sessionCols([
        { ...WHAT_COL, render: (r) => [WHAT_COL.render(r), r.outcome ? h("div", { class: "outcome-row" }, r.outcome) : null] },
        { key: "prompts", label: "Prompts", num: true, render: (r) => liveSlot("prompts", r.id, fmt.n(r.prompts)) },
        { key: "tool_count", label: "Tool calls", num: true, render: (r) => liveSlot("tool_count", r.id, fmt.n(r.tool_count)) },
        { key: "errors", label: "Failures", num: true, render: (r) => fmt.n(r.errors) },
        { key: "duration_min", label: "Active", num: true, render: (r) => liveSlot("active_min", r.id, fmt.mins(r.duration_min)) },
        { key: "cost", label: "Cost", num: true, render: (r) => liveSlot("cost", r.id, fmt.money(r.cost)) },
      ])],
      rows: data.rows, expand: sessionDetail,
    }));
  await watchLive(root);
  return root;
}

// ── Tools and skills ─────────────────────────────────────────────────────────

async function toolDetail(t) {
  const [sess, why] = await Promise.all([
    api("v2/tools/sessions", { tool: t.tool }, { filtered: true }),
    t.errors ? api("v2/friction/tool", { tool: t.tool }, { filtered: true }) : null,
  ]);
  return h("div", { class: "detail-body" },
    why && why.reasons.length ? h("div", null, h("h4", null, "Why it fails"), bars(why.reasons.map((r) => ({ label: r.reason, value: r.count, tone: "red" })), { wide: true })) : null,
    h("h4", null, "Sessions that used it most recently"),
    table({
      limit: 10,
      cols: [
        { key: "created_at", label: "Started", render: (r) => fmt.date(r.created_at) },
        { key: "project", label: "Project" },
        { key: "invocations", label: "Calls", num: true, render: (r) => fmt.n(r.invocations) },
      ],
      rows: sess, expand: sessionDetail,
    }));
}

// Names that need each other, from the arrows that close a circle.
const circles = (edges) => [...closing(edges)].map((e) => `${e.from} and ${e.to}`).join("; ");

function skillOrderNotes(order) {
  if (order.problem) return finding("warn", "The skill-order file is not used: " + order.problem + ".");
  const circle = circles(order.edges);
  return [
    circle ? finding("bad", "These wait for each other, directly or through others, so none of them can run until you type one yourself: " + circle + ".") : null,
    order.waits_for_itself.length ? finding("bad", "These wait for themselves, so they run only when you type them: " + order.waits_for_itself.join(", ") + ".") : null,
    order.ignored.length ? finding("warn", "The rule of these is not a list of skills, so it is not used: " + order.ignored.join(", ") + ".") : null,
  ];
}

export async function toolsPage() {
  const [d, order] = await Promise.all([api("v2/tools", {}, { filtered: true }), orNothing(api("v2/skills/order"))]);
  // The order file names a skill without its plugin, so "team:implement" counts for "implement".
  const usesOf = Object.create(null); // a skill may be called "constructor"
  for (const s of d.skills) { const bare = s.skill.split(":").pop(); usesOf[bare] = (usesOf[bare] || 0) + s.calls; }
  const steps = order && flow(order.nodes.map((n) => ({ name: n.name, sub: usesOf[n.name] ? fmt.n(usesOf[n.name]) + (usesOf[n.name] === 1 ? " use" : " uses") : null })),
    order.edges, { label: "Which skill has to run before which" });
  const groups = {};
  for (const t of d.tools) (groups[t.family] ||= []).push(t);
  const callsOf = (name) => groups[name].reduce((sum, t) => sum + t.calls, 0);
  const servers = Object.keys(groups).filter((n) => n !== "Built-in").sort((a, b) => callsOf(b) - callsOf(a));
  const maxCalls = Math.max(...d.tools.map((t) => t.calls), 1);
  const toolTable = (rows) => table({
    cols: [
      { key: "tool", label: "Tool", render: (t) => t.tool.replace(/^mcp__[^_]+(?:_[^_]+)*?__|^MCP:/, "") },
      { key: "calls", label: "Calls", num: true, render: (t) => meter(t.calls, maxCalls, fmt.n(t.calls)) },
      { key: "sessions", label: "Sessions", num: true, render: (t) => fmt.n(t.sessions) },
      { key: "rate", label: "Failure rate", num: true, title: "Failures divided by calls with a known outcome", render: (t) => (t.known ? fmt.pct(t.rate) : null) },
      { key: "median_ms", label: "Median time", num: true, title: "From the call to its result, with any wait for your approval", render: (t) => fmt.ms(t.median_ms) },
      { key: "last_used", label: "Last used", render: (t) => h("span", { title: fmt.date(t.last_used) }, fmt.ago(t.last_used)) },
    ],
    rows, expand: toolDetail,
  });
  return h("div", null,
    pageHead("Tools and skills", `${fmt.n(d.skills.length)} skills were used, and ${fmt.n(d.tools.length)} different tools were called.`),
    section("Skills", "Loaded by the agent through the Skill tool, or typed by you as /name. A skill that is never used is not earning its place.",
      table({
        limit: 25,
        cols: [
          { key: "skill", label: "Skill" },
          { key: "calls", label: "Uses", num: true, render: (s) => fmt.n(s.calls) },
          { key: "typed", label: "Typed by you", num: true, render: (s) => fmt.n(s.typed) },
          { key: "loaded", label: "Loaded by the agent", num: true, render: (s) => fmt.n(s.loaded) },
          { key: "sessions", label: "Sessions", num: true, render: (s) => fmt.n(s.sessions) },
          { key: "last_used", label: "Last used", render: (s) => h("span", { title: fmt.date(s.last_used) }, fmt.ago(s.last_used)) },
          // Uses a week over the last 13 weeks, oldest on the left: whether a skill is used more or less.
          { key: "trend", label: "Last 3 months", title: "Uses each week over the last 13 weeks, this week on the right",
            sort: (s) => (s.trend || []).slice(-4).reduce((a, b) => a + b, 0),
            render: (s) => h("span", { class: "skill-trend", title: (s.trend || []).join(" · ") + " uses a week" }, spark(s.trend || [])) },
        ],
        rows: d.skills,
      }),
      d.never_used.length ? finding("plain", `${fmt.n(d.never_used.length)} installed skills were never used, in any session on record: `, d.never_used.join(", "), ".") : null,
      note("What a subagent loads or calls counts in the session that started it.")),
    section("Which skill comes first", order && order.file
      ? ["From your skill-order file ", h("code", null, order.file), ". An arrow goes from the skill that has to run first to the skill that needs it."]
      : "The order skills have to run in, when you have set one.",
      !order ? note(NOT_LOADED) : skillOrderNotes(order),
      steps || (!order || order.problem ? null : note(order.file ? "The file names no skill that has to run before another."
        : ["No skill-order file is set. Name one with ", h("code", null, "ww config set skills.rules_file <path>"), "."]))),
    servers.length ? section("MCP", `${fmt.n(servers.length)} servers, the most used first.`,
      servers.map((n) => disclosure(h("span", null, strong(n.replace(/^MCP: /, "")), ` ${groups[n].length} tools, ${fmt.n(callsOf(n))} calls`), () => toolTable(groups[n])))) : null,
    groups["Built-in"] ? section("Tools", `${groups["Built-in"].length} built-in tools, ${fmt.n(callsOf("Built-in"))} calls.`, toolTable(groups["Built-in"])) : null);
}

// ── Files (project → folder → file) ──────────────────────────────────────────

// Some imports recorded the project as a folder slug ("-home-me-project-foo")
// instead of its name. Resolve a slug to the folder it names, so both spellings
// of one project land in the same branch of the tree.
function splitPath(path, project) {
  const parts = path.split("/").filter(Boolean);
  if (project.startsWith("-")) {
    let slug = "";
    for (let i = 0; i < parts.length; i++) {
      slug += "-" + parts[i];
      if (slug === project) return { name: parts[i], rel: parts.slice(i + 1) };
    }
    return null;
  }
  // The checkouts of a project can stand side by side in <project>-worktrees; each keeps its own folder in the tree.
  const held = parts.findIndex((p) => p === project + "-worktrees" || p === project + "-worktree");
  const at = held >= 0 ? held : parts.indexOf(project);
  return { name: project, rel: at >= 0 ? parts.slice(at + 1) : parts };
}

function buildTree(rows) {
  const root = { name: "", kids: new Map(), reads: 0, writes: 0, files: 0 };
  const slugName = {};
  const placed = rows.map((r) => {
    const project = r.project || "(no project)";
    const hit = splitPath(r.path, project);
    if (hit && project.startsWith("-")) slugName[project] = hit.name;
    return { r, project, hit };
  });
  for (const { r, project, hit } of placed) {
    // A file outside its project's folder keeps its full path under that project.
    const name = hit ? hit.name : slugName[project] || project;
    const rel = hit ? hit.rel : r.path.split("/").filter(Boolean);
    let node = root;
    for (const part of [name, ...rel]) {
      if (!node.kids.has(part)) node.kids.set(part, { name: part, kids: new Map(), reads: 0, writes: 0, files: 0 });
      node = node.kids.get(part);
      node.reads += r.reads; node.writes += r.writes; node.files += 1;
    }
    node.leaf = r;
  }
  return root;
}

function treeNode(node, depth, max) {
  // Fold a chain of single-child folders into one line: src/ww/dashboard
  let name = node.name;
  while (node.kids.size === 1) {
    const only = [...node.kids.values()][0];
    if (!only.kids.size || depth === 0) break;
    name += "/" + only.name; node = only;
  }
  const leaf = node.kids.size ? null : node.leaf; // an agent can list a folder: it has a row of its own and is still a folder
  const figures = h("span", { class: "tree-figs" },
    meter(node.writes, max, fmt.n(node.writes) + " edits", "accent"),
    h("span", { class: "tree-reads" }, fmt.n(node.reads) + " reads"),
    leaf ? h("span", { class: "tree-reads" }, fmt.ago(leaf.last_touched)) : h("span", { class: "tree-reads" }, fmt.n(node.files) + " files"));
  if (leaf) return h("div", { class: "tree-row leaf", style: { paddingLeft: depth * 1.1 + 1.4 + "rem" } }, h("span", { class: "tree-name", title: leaf.path }, name), figures);
  const kids = [...node.kids.values()].sort((a, b) => b.writes + b.reads - (a.writes + a.reads));
  const d = disclosure(h("span", { class: "tree-line" }, h("span", { class: "tree-name" }, name + (depth ? "/" : "")), figures),
    () => h("div", null, kids.map((k) => treeNode(k, depth + 1, max))));
  d.firstChild.style.paddingLeft = depth * 1.1 + "rem";
  d.classList.add("tree-row");
  return d;
}

export async function filesPage() {
  const d = await api("v2/files", {}, { filtered: true });
  if (!d.rows.length) return h("div", null, pageHead("Files"), empty("No file activity was recorded for this filter."));
  const tree = buildTree(d.rows);
  const tops = [...tree.kids.values()].sort((a, b) => b.writes + b.reads - (a.writes + a.reads));
  const max = Math.max(...tops.map((t) => t.writes), 1);
  return h("div", null,
    pageHead("Files", `${fmt.n(d.totals.files)} files touched: ${fmt.n(d.totals.reads)} reads and ${fmt.n(d.totals.writes)} edits.`),
    d.totals.files > d.rows.length ? note(`The tree holds the ${fmt.n(d.rows.length)} most-touched files; totals above count all of them.`) : null,
    h("div", { class: "tree" }, tops.map((t) => treeNode(t, 0, max))));
}

// ── Projects ─────────────────────────────────────────────────────────────────

export async function projectsPage() {
  const [rows, asked] = await Promise.all([api("v2/projects", {}, { filtered: true }), orNothing(api("v2/projects/graph"))]);
  const graph = asked || { left_out: [], nodes: [], edges: [] };
  const max = Math.max(...rows.map((r) => r.sessions), 1);
  const sessionsOf = Object.assign(Object.create(null), Object.fromEntries(rows.map((r) => [r.project, r.sessions])));
  const linked = new Set(graph.edges.flatMap((e) => [e.from, e.to]));
  const alone = graph.nodes.filter((n) => !linked.has(n.name)).map((n) => n.name);
  const drawn = flow(graph.nodes.map((n) => ({
    name: n.name, dim: !n.listed,
    sub: !n.listed ? "not in the catalog" : sessionsOf[n.name] ? fmt.n(sessionsOf[n.name]) + (sessionsOf[n.name] === 1 ? " session" : " sessions") : n.team || null,
  })), graph.edges, { label: "Which project is upstream of which" });
  return h("div", null,
    pageHead("Projects", `${fmt.n(rows.length)} projects have recorded sessions.`),
    section("How the projects depend on each other", "From your project catalog. An arrow goes from an upstream project to the project that needs it.",
      drawn || (!asked ? note(NOT_LOADED) : graph.problem ? finding("warn", "Nothing is drawn: " + graph.problem + ". ", h("code", null, "ww project list"), " says what is wrong with it.") : null) || (graph.left_out.length ? null : note("No project in the catalog names an upstream or a downstream project. Record one with ", h("code", null, "ww project edit <name> --add-upstream <other>"), ".")),
      graph.left_out.length ? finding("warn", "Written wrongly in the catalog and left out: " + graph.left_out.join(", ") + ". ", h("code", null, "ww project list"), " says what is wrong.") : null,
      circles(graph.edges) ? finding("warn", "These are upstream of each other: " + circles(graph.edges) + ".") : null,
      drawn && alone.length ? note("With no upstream or downstream recorded: " + alone.join(", ") + ".") : null),
    table({
      cols: [
        { key: "project", label: "Project" },
        { key: "sessions", label: "Sessions", num: true, render: (r) => meter(r.sessions, max, fmt.n(r.sessions)) },
        { key: "ides", label: "Agents", render: (r) => (r.ides || "").split(",").filter(Boolean).map((i) => pill(i, agentTone(i))) },
        { key: "tools", label: "Tool calls", num: true, render: (r) => fmt.n(r.tools) },
        { key: "minutes", label: "Active time", num: true, render: (r) => fmt.mins(r.minutes) },
        { key: "tokens_output", label: "Output tokens", num: true, render: (r) => partly(r, r.sessions_with_tokens, fmt.compact(r.tokens_output)) },
        { key: "cost", label: "Cost", num: true, render: (r) => partly(r, r.sessions_with_cost, fmt.money(r.cost)) },
        { key: "last_active", label: "Last session", render: (r) => fmt.ago(r.last_active) },
      ],
      rows,
      expand: async (r) => {
        if (r.project === "(none)") return note("These sessions carry no project name.");
        const s = await api("v2/sessions", { project: r.project, limit: 15 }, { filtered: true });
        return h("div", { class: "detail-body" },
          h("p", null, link(`Filter every page to ${r.project}`, "#/" + "?project=" + encodeURIComponent(r.project))),
          table({ cols: sessionCols([WHAT_COL, { key: "tool_count", label: "Tool calls", num: true, render: (x) => fmt.n(x.tool_count) }]), rows: s.rows, expand: sessionDetail }));
      },
    }));
}

// ── Data health ──────────────────────────────────────────────────────────────

export async function healthPage() {
  const d = await api("v2/health", {}, { filtered: "mine" });
  const weak = d.checks.filter((c) => c.recent_share != null && c.recent_share < 0.6);
  const share = (part, all, of) => (of == null ? null : meter(of, 1, `${fmt.pct(of, 0)} (${fmt.n(part)} of ${fmt.n(all)})`, of < 0.6 ? "red" : "green"));
  return h("div", null,
    pageHead("Data health", "How much of each field is actually recorded. A low share in the last 30 days is a gap that is still open; one over all time only is old."),
    weak.length ? finding("warn", `In the last 30 days ${weak.length} of ${d.checks.length} fields were recorded for less than 60%: ${weak.map((c) => c.name).join(", ")}.`)
      : finding("good", "In the last 30 days every field was recorded for at least 60%."),
    table({
      cols: [
        { key: "name", label: "Field" },
        { key: "recent_share", label: "Last 30 days", num: true, render: (c) => share(c.recent, c.recent_total, c.recent_share) },
        { key: "share", label: "All time", num: true, render: (c) => share(c.covered, c.total, c.share) },
        { key: "note", label: "What it affects" },
      ],
      rows: d.checks,
    }));
}
