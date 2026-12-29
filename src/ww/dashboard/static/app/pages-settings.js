// Settings: every setting with its meaning, its value, its default and where it comes from (core-cli DSGN-W).
// Nothing is changed here yet: each row names the command that does.
import { api } from "./main.js";
import { h, section, finding, strong, note, empty, disclosure, link } from "./ui.js";
import { pageHead } from "./pages-core.js";
import { prMode } from "./pages-flags.js";

const SHOW = [["all", "All"], ["off", "What is off"], ["differs", "What differs from the default"]];
const isSkill = (row) => row.name.startsWith("skill:");

function settingRow(row) {
  const how = row.who === "terminal" ? "Only in the terminal: " : "Change it: ";
  return h("li", { class: "setting", "data-name": row.name },
    h("div", null,
      h("p", { class: "rule-text" }, strong(row.title), " ", h("code", null, row.name)),
      h("p", null, row.what.split("`").map((part, i) => (i % 2 ? h("code", null, part) : part))),
      row.names ? h("ul", { class: "setting-names" }, row.names.map((n) =>
        h("li", null, strong(n.name), " ", n.says, n.own ? " (yours)" : ""))) : null,
      row.locked ? h("p", { class: "note tone-warn" }, row.locked) : null,
      row.overrides.map((o) => h("p", { class: "note override" }, strong(o.says), " in ", h("code", null, o.where))),
      row.counts_from ? note(`A change counts from ${row.counts_from}.`) : null,
      row.command ? h("p", { class: "note" }, how, h("code", null, row.command)) : note("This is the only one there is.")),
    h("div", { class: "setting-value" },
      h("p", { class: row.differs ? "setting-now differs" : "setting-now" }, row.says),
      h("p", { class: "note" }, `Default: ${row.default_says}`),
      row.source === "default" ? null : h("p", { class: "note" }, "Set by ", h("code", null, row.source))));
}

const rows = (list) => h("ul", { class: "rules" }, list.map(settingRow));

export async function settingsPage() {
  const data = await api("v2/settings");
  const asked = { words: "", show: "all" };
  const out = h("div");

  const draw = () => {
    const words = asked.words.toLowerCase().split(/\s+/).filter(Boolean);
    const found = data.settings.filter((row) => (asked.show === "all" || row[asked.show])
      && words.every((w) => `${row.title} ${row.name} ${row.what}`.toLowerCase().includes(w)));
    const all = !words.length && asked.show === "all";
    count.textContent = `${found.length} of ${data.settings.length} settings`;
    out.replaceChildren(...data.groups.map((group) => {
      const here = found.filter((row) => row.group === group);
      const skills = here.filter(isSkill);
      if (!here.length) return "";
      const off = skills.filter((row) => row.off).length;
      return section(group, null, rows(all ? here.filter((row) => !isSkill(row)) : here),
        all && skills.length ? disclosure(`${skills.length} skills, ${off} of them off`, () => rows(skills)) : null);
    }), found.length ? "" : empty("No setting fits.", "Try another word, or show all."));
  };

  const count = h("p", { class: "note", role: "status" });
  const search = h("input", { type: "search", placeholder: "A word of its title, its name or what it does", oninput: () => { asked.words = search.value; draw(); } });
  const choose = h("div", { class: "seg", role: "group", "aria-label": "Which settings" }, SHOW.map(([key, label]) =>
    h("button", { type: "button", "aria-pressed": String(key === "all"), onclick: (e) => {
      asked.show = key;
      for (const b of choose.children) b.setAttribute("aria-pressed", String(b === e.currentTarget));
      draw();
    } }, label)));
  draw();

  return h("div", null,
    pageHead("Settings", "Every setting of walter-worker: what it does, what it is, and where that comes from."),
    h("div", { class: "findings" },
      finding(null, data.can_change
        ? ["Nothing can be changed on this page yet: each setting names its command. The switches are on the page ", link("Flags", "#/flags"), "."]
        : "Settings are changed on the machine itself."),
      finding(null, "They are kept in ", h("code", null, data.file), ". The ", link("rules", "#/rules"), " and the ", link("projects", "#/projects"), " have pages of their own.")),
    h("form", { class: "filters inline", role: "search", onsubmit: (e) => e.preventDefault() },
      h("label", { class: "filter grow" }, h("span", null, "Search the settings"), search), choose),
    count,
    data.problems.length ? h("div", { class: "findings" }, data.problems.map((p) => finding("warn", p))) : null,
    out, prMode(data.pr_mode));
}
