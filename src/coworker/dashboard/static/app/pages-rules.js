// Rules: the short list of standing rules, each with its own switch.
import { api, post } from "./main.js";
import { h, section, finding, strong, note, empty } from "./ui.js";
import { pageHead } from "./pages-core.js";

const GROUPS = [
  ["safety", "Safety", "Rules that keep an agent from damaging work or data."],
  ["requirement", "Requirements", "Things you have said must always hold."],
  ["habit", "Habits", "How you like the work done."],
];

function toggle(rule, onChange) {
  const msg = h("span", { class: "note switch-msg", role: "status" });
  const btn = h("button", {
    type: "button", class: "switch", role: "switch",
    "aria-checked": String(rule.enabled), "aria-label": (rule.enabled ? "Disable: " : "Enable: ") + rule.text,
    onclick: async () => {
      const next = !rule.enabled;
      btn.disabled = true;
      try {
        const saved = await post("v2/rules/" + encodeURIComponent(rule.id), { enabled: String(next) });
        rule.enabled = saved.enabled;
        btn.setAttribute("aria-checked", String(rule.enabled));
        btn.setAttribute("aria-label", (rule.enabled ? "Disable: " : "Enable: ") + rule.text);
        const n = (saved.synced || []).length;
        const left = saved.skipped || [];
        msg.textContent = [n ? `Written to ${n} folder${n === 1 ? "" : "s"}` : "",
          left.length ? `Left as it is, because the end marker of its rules block is missing: ${left.join(", ")}` : "",
        ].filter(Boolean).join(". ");
        onChange();
      } catch (err) {
        msg.textContent = "Not saved: " + err.message;
      }
      btn.disabled = false;
    },
  }, h("span", { class: "switch-knob" }));
  return h("div", { class: "switch-cell" }, btn, msg);
}

export async function rulesPage() {
  const data = await api("v2/rules");
  const rules = data.rules;
  const count = h("dd", null, "");
  const refresh = () => { count.textContent = `${rules.filter((r) => r.enabled).length} of ${rules.length}`; };
  refresh();

  const list = (items) => h("ul", { class: "rules" }, items.map((r) =>
    h("li", { class: "rule" },
      toggle(r, refresh),
      h("div", null,
        h("p", { class: "rule-text" }, r.text),
        r.evidence ? h("p", { class: "note" }, r.evidence) : null,
        h("p", { class: "note" }, h("code", null, r.id), r.added ? " · added " + r.added : null)))));

  const known = GROUPS.map(([key]) => key);
  const groups = [...GROUPS, ["other", "Other", null]].map(([key, title, lead]) => {
    const items = rules.filter((r) => (key === "other" ? !known.includes(r.category) : r.category === key));
    return items.length ? section(title, lead, list(items)) : null;
  });

  return h("div", null,
    pageHead("Rules", "A short list of standing rules for agents. Each one is on or off."),
    h("dl", { class: "ledger" },
      h("div", null, h("dt", null, "Rules switched on"), count),
      h("div", null, h("dt", null, "Rules file"), h("dd", { class: "ledger-path" }, h("code", null, data.path)))),
    h("div", { class: "findings" },
      finding(null, "Starting or activating a feature writes the rules that are ", strong("on"), " into that folder's CLAUDE.local.md."),
      finding(null, "A switch changed here is written at once into every project folder and worktree that has an active feature or already holds the rules; they stay there when the feature ends, because they hold in every session. An edit made in the file by hand reaches a folder with the next switch here or the next activation there. A session that is already open keeps its old rules until it is restarted.")),
    rules.length ? groups : empty("No rules yet.", "Add them to the rules file; each needs an id and a text."),
    note("Keep the list short. A rule belongs here only when it is a real habit, a firm requirement, or a safety measure."));
}
