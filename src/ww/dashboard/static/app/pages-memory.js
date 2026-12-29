// Memory: is the capture-and-recall work paying off? Plus Evolution (skills and review queue).
import { api, post } from "./main.js";
import { h, fmt, section, finding, strong, note, empty, pill, disclosure, table, bars, columns, funnel, ledger, pre } from "./ui.js";
import { pageHead, sessionDetail } from "./pages-core.js";

const top = (list, tone) => bars((list || []).map((x) => ({ label: x.value, value: x.count, tone })));

// ── Memory ───────────────────────────────────────────────────────────────────

// Model jobs waiting in llm-queue/ of our folder because Haiku failed and cloud_llm is off.
const waiting = (n) => ({ label: "Waiting for the model", value: fmt.n(n), sub: "jobs retried at the next session start or end" });

function captureSection(c, queued) {
  if (!c.available) return section("Capture", null, note(`No capture log was found at ${c.log}.`), ledger([waiting(queued)]));
  const allBlank = c.error_reasons.length === 1 && c.error_reasons[0].reason.startsWith("(no reason");
  return section("Capture", "Each time a session stops, a hook reads the conversation and writes down lessons.",
    ledger([
      { label: "Attempts", value: fmt.n(c.attempts) },
      { label: "Failed", value: fmt.n(c.errors), sub: c.errors ? `last on ${fmt.day(c.last_error)}` : null },
      { label: "Never captured", value: fmt.n(c.lost_sessions), sub: "sessions where every attempt failed" },
      { label: "Lessons written", value: fmt.n(c.lessons) },
      { label: "Sessions captured", value: fmt.n(c.sessions) },
      { label: "Average time", value: c.avg_seconds == null ? "–" : c.avg_seconds + " s" },
      waiting(queued),
    ]),
    h("h3", null, "Attempts on each day that had any"),
    columns(c.daily.map((d) => ({ x: d.day, parts: [{ value: d.ok, tone: "green", name: "worked" }, { value: d.error, tone: "red", name: "failed" }] })), { height: 100 }),
    h("p", { class: "legend" }, h("span", null, h("i", { class: "swatch fill-green" }), "worked"), h("span", null, h("i", { class: "swatch fill-red" }), "failed")),
    c.errors ? [h("h3", null, "Why attempts failed"), allBlank
      ? note(`None of the ${fmt.n(c.errors)} failed attempts recorded a reason. Captures made after the audit fix write one.`)
      : bars(c.error_reasons.map((r) => ({ label: r.reason, value: r.count, tone: "red" })), { wide: true })] : null);
}

function storeSection(s, error) {
  if (!s) return section("What is stored", null, empty("The lesson store could not be read.", error));
  const u = s.use_count;
  return section("What is stored", `${fmt.n(s.total)} lessons.`,
    h("div", { class: "split" },
      h("div", null, h("h3", null, "By kind"), top(s.by_type), h("h3", null, "By state"), top(s.by_state, "green")),
      h("div", null, h("h3", null, "By project"), top(s.by_project.slice(0, 8), "blue"))),
    h("h3", null, "Lessons written on each day that had any"),
    columns(s.created_daily.map((d) => ({ x: d.day, parts: [{ value: d.count }] })), { height: 90 }),
    disclosure("Most common topics", () => top(s.top_topics)),
    h("h3", null, "Recorded reuse"),
    ledger([
      { label: "Never marked as used", value: fmt.n(u.never_used), sub: fmt.pct(u.never_used / Math.max(s.total, 1), 0) + " of lessons" },
      { label: "Median use count", value: fmt.n(u.median) },
      { label: "Highest use count", value: fmt.n(u.max) },
      { label: "Scored by the curator", value: fmt.n(s.scored) },
    ]),
    note(u.caveat));
}

const ANSWER = { found: ["found", "green"], nothing: ["nothing", "accent"], unknown: ["not recorded", null] };
const LOOKUP_COLS = [
  { key: "ts", label: "When", render: (x) => fmt.date(x.ts), width: "9.5rem" },
  { key: "project", label: "Project" },
  { key: "args", label: "Asked", render: (x) => h("span", { class: "clip" }, x.args) },
  { key: "answer", label: "Answer", render: (x) => pill(...ANSWER[x.answer]) },
  { key: "opened", label: "Files opened after", num: true, render: (x) => fmt.n(x.opened) },
];

const WHERE_COL = { key: "searched_in", label: "Searched in", render: (x) => x.no_notes?.length
  ? pill(`${x.no_notes.join(", ")}: no notes`, "accent") : x.searched_in.join(", ") || "all projects" };

const about = (n) => ` (${[n.project || "all projects", n.type, n.changed].filter(Boolean).join(", ")}) `;

// A question without an answer: what Claude's own notes and the graph would say today, and the session that asked.
async function missedDetail(x) {
  const [own, found, session] = await Promise.all([api("v2/memory/own", { q: x.args, limit: 5 }).catch((err) => err),
    api("v2/memory/graph-answer", { q: x.args }).catch((err) => err), sessionDetail({ id: x.session_id })]);
  const notes = own instanceof Error ? h("p", null, own.message) : [
    h("p", null, own.rows.length ? "Claude Code's own memory holds on it today:" : "Claude Code's own memory holds nothing on it."),
    own.rows.length ? h("ul", null, own.rows.map((n) => h("li", null, n.name, about(n), h("span", { class: "note" }, n.file)))) : null];
  if (found instanceof Error) return h("div", null, notes, h("p", null, found.message), session);
  return h("div", null, notes,
    h("p", null, found.length ? "The closest the knowledge graph holds today, whether it fits or not:" : `The knowledge graph holds nothing on it${own.rows?.length ? "" : " either"}.`),
    found.length ? h("ul", null, found.map((n) => h("li", null, n.label, n.source_file ? h("span", { class: "note" }, ` ${n.source_file}`) : null))) : null,
    session);
}

function recallSection(r) {
  const astray = r.missed.filter((x) => x.no_notes?.length).length;
  const open = { expand: (x) => sessionDetail({ id: x.session_id }) };
  return section("Recall", "A lookup is the agent asking memory a question during a session, through the memory tools or on the command line. Found means that something came back, not that it fitted the question.",
    finding(r.sessions > r.of / 20 ? "good" : "bad", `${fmt.n(r.calls)} lookups in ${fmt.n(r.sessions)} of ${fmt.n(r.of)} sessions. The most recent was ${fmt.ago(r.last)}.`),
    r.calls ? ledger([
      { label: "Found something", value: fmt.n(r.found) },
      { label: "And that was enough", value: fmt.n(r.enough), sub: "no file opened after it in that turn" },
      { label: "Found nothing", value: fmt.n(r.nothing) },
      { label: "Answer not recorded", value: fmt.n(r.unknown) },
    ]) : null,
    r.monthly.length ? [h("h3", null, "Lookups per month"), columns(r.monthly.map((m) => ({ x: m.month, parts: [{ value: m.calls, tone: "blue" }] })), { every: 1, height: 80 })] : null,
    r.missed.length ? [h("h3", null, "What memory had no answer for"),
      astray ? finding("bad", `${fmt.n(astray)} of these ${fmt.n(r.missed.length)} searched under a project name that has no notes, so the question was never really asked.`) : null,
      table({ limit: 6, cols: [...LOOKUP_COLS.filter((c) => c.key !== "answer"), WHERE_COL], rows: r.missed, expand: missedDetail })] : null,
    r.turns.length ? [h("h3", null, "Turns with and without a lookup"),
      note("A turn is one prompt and the work that follows it. Turns without a tool call are left out, and so are models with fewer than five turns that asked memory. Tokens read are added up over every reply of the turn, and most of them come from the cache. The two kinds of turn are different tasks, so a difference is no proof that memory saves time or tokens, or costs them."),
      table({
        cols: [
          { key: "model", label: "Model" },
          { key: "asked", label: "Asked memory", render: (t) => t.asked ? "yes" : "no" },
          { key: "turns", label: "Turns", num: true, render: (t) => fmt.n(t.turns) },
          { key: "minutes", label: "Median time", num: true, render: (t) => fmt.ms(t.minutes * 60000) },
          { key: "calls", label: "Median tool calls", num: true, render: (t) => fmt.n(t.calls) },
          { key: "written", label: "Median tokens written", num: true, render: (t) => fmt.compact(t.written) },
          { key: "read", label: "Median tokens read", num: true, render: (t) => fmt.compact(t.read) },
        ],
        rows: r.turns,
      })] : null,
    r.recent.length ? [h("h3", null, "Most recent lookups"), table({ limit: 6, cols: LOOKUP_COLS, rows: r.recent, ...open })] : null);
}

function injectSection(i) {
  const e = i.export, n = i.notes;
  const why = (f) => f.notes ? `${f.notes} note${f.notes === 1 ? "" : "s"}`
    : !f.projects ? "none: the feature names no project to search"
      : f.saved ? "none matched the feature" : "none saved yet: activating the feature looks them up";
  return section("Handed to new sessions", "When a session starts in a feature, it is given up to five notes of earlier sessions without asking.",
    n.off ? finding("warn", `Switched off by the file ${n.switch}.`) : null,
    n.features.length ? table({
      limit: 8,
      cols: [
        { key: "feature", label: "Feature" },
        { key: "notes", label: "Handed over", render: why },
        { key: "saved", label: "Looked up", render: (f) => f.saved ? fmt.ago(f.saved) : "–", width: "9.5rem" },
      ],
      rows: n.features,
    }) : finding("plain", "There is no active feature."),
    i.snapshot_lines ? finding("plain", `The memory block in ~/CLAUDE.local.md holds ${i.snapshot_lines} lines more.`) : null,
    e ? finding("plain", `The MEMORY.md export lists ${fmt.n(e.entries)} lessons (${fmt.compact(e.bytes)} bytes), written ${e.generated}. Nothing loads it into a session automatically.`)
      : finding("plain", "No MEMORY.md export exists."));
}

function summariesSection(s, of) {
  return section("Session summaries", "What a session did and what is left, in one paragraph. It is written when a session ends; the button on a session's row writes it at once.",
    finding(s.count ? "good" : "plain", s.count ? `${fmt.n(s.count)} of ${fmt.n(of)} sessions have a summary, the newest from ${fmt.day(s.last)}.` : "No session has a summary yet."),
    s.notes ? finding("plain", `${fmt.n(s.notes)} ${s.notes === 1 ? "session holds" : "sessions hold"} notes for later sessions from \`ww knowledge summarize\`, the newest from ${fmt.day(s.notes_last)}. They are on the session's row, below the summary.`) : null);
}

// Claude Code's own notes. The date is a day already, that of the machine with the files: fmt.day would move it.
function ownNotes(d) {
  return h("div", null,
    note(`${fmt.n(d.total)} notes match${d.total > d.rows.length ? `; ${d.rows.length} are listed` : ""}.`),
    d.unread.length ? finding("warn", `${fmt.n(d.unread.length)} files were not read: ${d.unread.slice(0, 3).join(", ")}`) : null,
    table({
      limit: 25,
      cols: [
        { key: "changed", label: "Changed", width: "6.5rem" },
        { key: "type", label: "Kind", render: (n) => pill(n.type || "unknown") },
        { key: "project", label: "Project", render: (n) => n.project || "all projects" },
        { key: "name", label: "Note" },
        { key: "memory", label: "What it says", render: (n) => h("span", { class: "clip" }, n.memory) },
      ],
      rows: d.rows, emptyText: "No note matches.",
      expand: (n) => h("div", { class: "detail-body" }, h("p", { class: "note" }, n.file), pre(n.text),
        n.cut ? note("Only the first 50,000 characters are shown; the file holds the rest.") : null),
    }));
}

// The choices of a list, those of the lessons and of Claude's own notes together.
function both(lessons, own) {
  const count = new Map();
  for (const i of [...(lessons || []), ...own]) if (i.value !== "(none)") count.set(i.value, (count.get(i.value) || 0) + i.count);
  return [...count].map(([value, n]) => ({ value, count: n })).sort((a, b) => b.count - a.count);
}

function browser(store, own) {
  const state = { q: "", project: "", type: "", state: "" };
  const out = h("div"), notes = h("div");
  let timer = 0, token = 0;
  const loadNotes = async (mine) => {
    try {
      const d = await api("v2/memory/own", { q: state.q, project: state.project, type: state.type, limit: 300 }, { filtered: "mine" });
      if (mine === token) notes.replaceChildren(ownNotes(d));
    } catch (e) {
      if (mine === token) notes.replaceChildren(empty("Could not load the notes.", e.message));
    }
  };
  const load = async () => {
    const mine = ++token;
    loadNotes(mine);
    out.replaceChildren(note("Loading…"));
    try {
      const d = await api("v2/memories", { ...state, limit: 300 }, { filtered: "mine" });
      if (mine !== token) return;
      out.replaceChildren(
        note(d.error ? "The lesson store could not be read: " + d.error : `${fmt.n(d.total)} lessons match${d.total > d.rows.length ? `; the newest ${d.rows.length} are listed` : ""}.`),
        table({
          limit: 25,
          cols: [
            { key: "created_at", label: "Written", render: (m) => fmt.day(m.created_at), width: "6.5rem" },
            { key: "type", label: "Kind", render: (m) => pill(m.type || "unknown") },
            { key: "project", label: "Project" },
            { key: "topic", label: "Topic" },
            { key: "memory", label: "Lesson", render: (m) => h("span", { class: "clip" }, m.memory) },
            { key: "use_count", label: "Uses", num: true, render: (m) => fmt.n(m.use_count) },
          ],
          rows: d.rows, emptyText: "No lesson matches.",
          expand: (m) => h("div", { class: "detail-body" },
            h("p", { class: "lesson" }, m.memory),
            m.problem ? h("p", null, strong("Problem it answers: "), m.problem) : null,
            h("p", { class: "note" }, `State ${m.state}. Last marked as used ${fmt.ago(m.last_used)}. `, m.score != null ? `Curator score ${m.score}. ` : null),
            m.source_session ? disclosure("The session it came from", () => sessionDetail({ id: m.source_session })) : null),
        }));
    } catch (e) {
      if (mine === token) out.replaceChildren(empty("Could not load lessons.", e.message));
    }
  };
  const pick = (label, key, items) => h("label", { class: "filter" }, h("span", null, label),
    h("select", { onchange: (e) => { state[key] = e.target.value; load(); } },
      h("option", { value: "" }, "All"), items.map((i) => h("option", { value: i.value }, `${i.value} (${i.count})`))));
  const controls = h("div", { class: "filters inline" },
    h("label", { class: "filter grow" }, h("span", null, "Search"),
      h("input", { type: "search", placeholder: "Words in the lesson, topic or problem", oninput: (e) => { state.q = e.target.value; clearTimeout(timer); timer = setTimeout(load, 250); } })),
    pick("Kind", "type", both(store?.by_type, own.by_type)), pick("State", "state", both(store?.by_state, [])), pick("Project", "project", both(store?.by_project, own.by_project)));
  load();
  return section("Browse the lessons", "Reading here does not count as a use.", controls, out,
    h("h3", null, "Claude Code's own memory"), note("Notes Claude Code keeps by itself, read from its files. They are found by whole words and have no state."), notes);
}

// Under the graph, the sessions the chosen point comes from. Points stored before 2026-12-14 do not name theirs.
function graph() {
  const from = h("div");
  const frame = h("iframe", { class: "graph", src: location.origin + "/graph.html", title: "Knowledge graph" });
  frame.addEventListener("pick", (e) => from.replaceChildren(...e.detail.map((id) =>
    disclosure(`From the session ${id}`, () => sessionDetail({ id })))));
  return h("div", null, frame, from);
}

export async function memoryPage() {
  const [m, own] = await Promise.all([api("v2/memory-roi", {}, { filtered: "mine" }),
    api("v2/memory/own", { limit: 1 }, { filtered: "mine" }).catch(() => ({ by_type: [], by_project: [] }))]);  // the list says why
  const ratio = m.store && m.recall.calls ? Math.round(m.store.total / m.recall.calls) : null;
  return h("div", null,
    pageHead("Is the memory work paying off?", "Memory is a pipeline: sessions are captured into lessons, lessons are stored, and stored lessons should come back in later sessions. Each stage is measured where it leaves a trace."),
    h("div", { class: "findings" },
      m.verdicts.map((v) => finding(v.tone, v.text)),
      ratio ? finding("plain", `About ${fmt.n(ratio)} lessons have been stored for every lookup.`) : null),
    h("section", { class: "sec hero" }, h("h2", null, "From session to reuse"), funnel(m.funnel)),
    captureSection(m.capture, m.llm_queue), storeSection(m.store, m.store_error), recallSection(m.recall),
    injectSection(m.inject), summariesSection(m.summaries, m.recall.of), browser(m.store, own));
}

// ── Evolution ────────────────────────────────────────────────────────────────

function actions(buttons, done) {
  const msg = h("span", { class: "note" });
  return h("p", { class: "actions" }, buttons.map(([label, run, cls]) =>
    h("button", { type: "button", class: cls || null, onclick: async (e) => {
      e.target.disabled = true;
      try { msg.textContent = " " + (await run()); done?.(); }
      catch (err) { msg.textContent = " Did not work: " + err.message; e.target.disabled = false; }
    } }, label)), msg);
}

export async function evolutionPage() {
  const [ov, skills, pending] = await Promise.all([api("evolution/overview", {}, { filtered: "mine" }), api("evolution/skills", { status: "all" }, { filtered: "mine" }), api("evolution/pending")]);
  const waiting = pending.filter((p) => p.status === "pending"), expired = pending.filter((p) => p.status === "expired");
  const away = skills.filter((s) => s.state === "active" && !s.installed).length;
  const draftCols = [
    { key: "name", label: "Draft" },
    { key: "description", label: "What it does", render: (p) => h("span", { class: "clip" }, p.description) },
    { key: "tool_call_count", label: "Steps", num: true, render: (p) => fmt.n(p.tool_call_count) },
    { key: "staged_at", label: "Drafted", render: (p) => fmt.ago(p.staged_at), width: "7rem" },
  ];
  return h("div", null,
    pageHead("Evolution", "Skills the system wrote for itself, and drafts waiting for your review."),
    ledger([
      { label: "Evolution score", value: ov.evolution_score + " / 100", sub: "5 for each skill in use, up to 40 for reuse" },
      { label: "Skills written by agents", value: fmt.n(ov.auto_trained_skills) },
      { label: "Sessions that reused one", value: fmt.pct(ov.skill_reuse_rate) },
      { label: "Lessons stored", value: fmt.n(ov.auto_trained_experiences) },
      { label: "Drafts awaiting review", value: fmt.n(ov.pending_review) },
    ]),
    section("Skills", null,
      away ? finding("warn", `${fmt.n(away)} active skills are not installed in Claude Code, so no session can use them.`) : null,
      table({
      cols: [
        { key: "name", label: "Skill" },
        { key: "provenance", label: "Written by", render: (s) => pill(s.provenance || "unknown") },
        { key: "state", label: "State", render: (s) => pill(s.state || "unknown", s.state === "active" ? "green" : null) },
        { key: "installed", label: "Installed", render: (s) => (s.installed ? "yes" : "no") },
        { key: "total_calls", label: "Uses", num: true, render: (s) => fmt.n(s.total_calls) },
        { key: "sessions_invoked", label: "Sessions", num: true, render: (s) => fmt.n(s.sessions_invoked) },
        { key: "last_used", label: "Last used", render: (s) => fmt.ago(s.last_used) },
      ],
      rows: skills, emptyText: "No agent-written skills yet.",
      expand: async (s) => {
        const d = await api("evolution/skills/" + encodeURIComponent(s.name));
        const set = (status) => async () => (await post(`evolution/skills/${encodeURIComponent(s.name)}/status`, { status })).status ? `Set to ${status}.` : "";
        return h("div", { class: "detail-body" },
          d.description ? h("p", null, d.description) : null,
          actions([["Set active", set("active")], ["Set pending", set("pending")], ["Set inactive", set("inactive")]]),
          d.content ? disclosure("Skill text", () => pre(d.content)) : note("No SKILL.md was found for this skill."));
      },
    })),
    section("Drafts awaiting review", `${fmt.n(waiting.length)} drafts. Approving one installs it as a command that says what stands here under What it does.`, table({
      limit: 20,
      cols: draftCols,
      rows: waiting, emptyText: "Nothing is waiting for review.",
      expand: (p) => h("div", { class: "detail-body" },
        h("p", null, p.description),
        actions([
          ["Approve", async () => "Approved: " + (await post("evolution/approve/" + encodeURIComponent(p.id))).status + "."],
          ["Reject", async () => "Rejected: " + (await post("evolution/reject/" + encodeURIComponent(p.id))).status + ".", "danger"],
        ]),
        p.source_session ? disclosure("The session it came from", () => sessionDetail({ id: p.source_session })) : null),
    }),
      expired.length ? disclosure(`${fmt.n(expired.length)} more expired after 30 days without a decision`,
        () => table({ limit: 20, cols: draftCols, rows: expired })) : null),
    section("Knowledge graph", "Code, documents, sessions and decisions, linked.",
      disclosure("Open the graph", graph)));
}
