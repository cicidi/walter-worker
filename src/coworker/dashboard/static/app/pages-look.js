// The sample page: every part of the pages in every state, drawn by the code that draws the pages, with
// made-up data (ui DSGN-D). `ww dashboard look` shows the same in the terminal.
import { api } from "./main.js";
import { h, fmt, section, finding, note, strong, pill, meter, table, bars, columns, spark, heatmap, funnel, ledger, disclosure } from "./ui.js";
import { pageHead, liveBoard, liveSlot, searchBar, specParts, watchLive } from "./pages-core.js";

// The left column as it stands beside the page, with another page open in it; `held`: the key the keyboard stands on.
function navLike(open, held) {
  const groups = [...document.querySelectorAll("#nav .nav-group:not(.nav-last)")].map((group) => group.cloneNode(true));
  for (const link of groups.flatMap((group) => [...group.querySelectorAll("a")])) {
    if (link.textContent === open) link.setAttribute("aria-current", "page");
    if (link.textContent === held) link.classList.add("has-keyboard");
  }
  return h("div", { class: "nav-sample" }, groups);
}

export async function lookPage() {
  const d = await api("v2/look"), most = Math.max(...d.sessions.map((s) => s.tool_count));
  const root = h("div", { class: "live-page" },
    pageHead("Look", "Every part of the pages in every state. The data is made up: nothing here is one of your sessions."),
    section("The left column", "The key of the open page, here Live, is pressed in: at rest, and when the column has the keyboard, with the cursor on Memory.",
      h("div", { class: "nav-samples" }, navLike("Live"), navLike("Live", "Memory"))),
    section("Sessions", "The board of the Live page, by project and by state. A card opens with a click on its name.", liveBoard()),
    section("Features", "How far a feature is, in each stage.", h("div", { class: "live-board" },
      d.features.map((s) => h("div", { class: "live-spec" }, specParts(s))))),
    section("Findings and figures", null, d.findings.map(([tone, text]) => finding(tone, text)),
      ledger(d.figures.map(([label, value, sub], i) => ({ label, value, sub, spark: i < 2 ? spark(d.days.map((day) => day[1 + i])) : null }))),
      h("p", null, pill("claude-code", "accent"), pill("opencode", "blue"), pill("active", "green"), pill("unknown"))),
    section("Charts", null, bars(d.reasons.map(([label, value, tone]) => ({ label, value, tone }))),
      columns(d.days.map(([x, one, two]) => ({ x, parts: [{ value: one, tone: "accent", name: "claude-code" }, { value: two, tone: "blue", name: "opencode" }] }))),
      heatmap(d.heat), funnel(d.funnel.map(([stage, value]) => ({ stage, value })))),
    section("Table", null, table({
      cols: [{ key: "live", label: "State", render: (r) => liveSlot("state", r.id) }, { key: "name", label: "Name", render: (r) => strong(r.name) },
        { key: "project", label: "Project" }, { key: "tool_count", label: "Tool calls", num: true, render: (r) => meter(r.tool_count, most, fmt.n(r.tool_count)) }],
      rows: d.sessions, expand: (r) => note(r.prompt) })),
    section("Lines and buttons", null, searchBar(""),
      h("p", { class: "actions" }, h("button", { type: "button" }, "A button"), h("button", { type: "button", class: "danger" }, "One that deletes"),
        h("button", { type: "button", disabled: true }, "One that is off")),
      h("p", { class: "actions" }, [true, false].map((on) => h("button", { type: "button", class: "switch", role: "switch", "aria-checked": String(on),
        "aria-label": on ? "A switch that is on" : "A switch that is off" }, h("span", { class: "switch-knob" })))),
      disclosure("A part to open", () => note("What was inside."))));
  await watchLive(root, async () => ({ ...await api("v2/look"), can_send: true }));
  return root;
}
