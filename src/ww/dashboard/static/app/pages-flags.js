// Flags: every switch of walter-worker on one page (DSGN-EE). A switch changes the place its command changes.
import { api, post } from "./main.js";
import { h, section, finding, strong, note, empty, disclosure, link } from "./ui.js";
import { pageHead } from "./pages-core.js";

const word = (on) => (on ? "on" : "off");

// `save` returns whether it is on afterwards.
function toggle({ on, label, said = "", locked = false, save }) {
  const msg = h("span", { class: "note switch-msg", role: "status" }, said);
  const btn = h("button", {
    type: "button", class: "switch", role: "switch", disabled: locked, "aria-checked": String(on), "aria-label": label(on),
    onclick: async () => {
      btn.disabled = true;
      try {
        on = await save(!on, msg);
        btn.setAttribute("aria-checked", String(on));
        btn.setAttribute("aria-label", label(on));
      } catch (err) {
        msg.textContent = "Not saved: " + err.message;
      }
      btn.disabled = false;
    },
  }, h("span", { class: "switch-knob" }));
  return h("div", { class: "switch-cell" }, btn, msg);
}

const switchTo = (name) => (on) => `Switch ${on ? "off" : "on"}: ${name}`;
const byDefault = (row) => (row.on === row.default ? "" : `Default is ${word(row.default)}`);

function flagRow(flag, onChange) {
  const save = async (on, msg) => {
    flag.on = (await post("v2/flags/" + encodeURIComponent(flag.name), { on: String(on) })).on;
    msg.textContent = byDefault(flag);
    onChange();
    return flag.on;
  };
  return h("li", { class: "rule" },
    toggle({ on: flag.on, label: switchTo(flag.name), said: byDefault(flag), save }),
    h("div", null,
      h("p", { class: "rule-text" }, h("code", null, flag.name)),
      flag.what ? h("p", null, flag.what) : null,
      h("p", { class: "note" }, flag.where)));
}

// Where the value comes from, why a switch would change nothing, and the projects where something else holds.
const origin = (row) => [
  h("p", { class: "note" }, row.source === "default" ? `Not set. Kept in ${row.where}` : `Set by ${row.source}`),
  row.locked ? h("p", { class: "note tone-warn" }, row.locked) : null,
  row.overrides.map((o) => h("p", { class: "note override" }, strong(o.says), " in ", h("code", null, o.where)))];

// `change(name, value, label)` saves a switch, draws all of them anew and puts the keyboard back on the one with this label.
const settingRow = (row, said, change) => h("li", { class: "rule" },
  toggle({
    on: row.on, label: switchTo(row.name), locked: !!row.locked, said: byDefault(row),
    save: async (on) => { await change(row.name, on, switchTo(row.name)(on)); return on; },
  }),
  h("div", null,
    h("p", { class: "rule-text" }, h("code", null, row.name)),
    h("p", null, row.what), origin(row), said ? h("p", { class: "note", role: "status" }, said) : null));

const keepLabel = (skill) => (on) => `${on ? "Do not keep on" : "Keep on"}: ${skill}`;
const keepRow = (skill, kept, change) => h("li", { class: "rule" },
  toggle({
    on: kept, label: keepLabel(skill),
    save: async (on) => { await change("keep:" + skill, on, keepLabel(skill)(on)); return on; },
  }),
  h("div", null, h("p", { class: "rule-text" }, h("code", null, skill))));

function cloudModel(row, change) {
  const msg = h("span", { class: "note switch-msg", role: "status" }, row.on === row.default ? "" : `Default is ${row.default}`);
  const pick = h("select", { "aria-label": "Cloud model", onchange: async () => {
    pick.disabled = true;
    try { await change(row.name, pick.value, "Cloud model"); } catch (err) {
      msg.textContent = "Not saved: " + err.message;
      pick.value = row.on;
      pick.disabled = false;
    }
  } }, row.choices.map((c) => h("option", { value: c, selected: c === row.on }, c)));
  return section("Cloud model", row.what,
    h("p", { class: "actions" }, pick, msg), row.note ? h("p", { class: "note tone-warn" }, row.note) : null, origin(row));
}

function keptOn(row, change) {
  return section("Skills kept on", row.what,
    row.on.length ? h("ul", { class: "rules" }, row.on.map((skill) => keepRow(skill, true, change))) : note("No skill is kept on."),
    row.installed.length ? disclosure("Keep another skill on", h("ul", { class: "rules" }, row.installed.map((skill) => keepRow(skill, false, change)))) : null,
    origin(row));
}

export function prMode({ repos, sessions, default: ask }) {
  return section("PR mode", "Whether Claude stops for your yes before it opens or merges a pull request. Only you change it, by typing /pr-mode in a session.",
    h("ul", { class: "modes" },
      h("li", null, strong(ask), " in every project of the catalog that has no mode of its own"),
      repos.map((r) => h("li", null, strong(r.mode), " in ", h("code", null, r.repo))),
      sessions.map((s) => h("li", null, strong(s.mode), ` in the session ${s.id.slice(0, 8)}, in `, h("code", null, s.cwd)))));
}

export async function flagsPage() {
  const data = await api("v2/flags");
  const flags = data.flags;
  const count = h("dd", null, "");
  const own = h("div"); // the switches outside flags.json: drawn anew from the server's answer after each change
  const refresh = () => {
    const all = [...flags, ...data.switches];
    count.textContent = `${all.filter((f) => f.on).length} of ${all.length}`;
  };

  // The answer holds every switch as it stands now, so what a file or a variable decides is never guessed here.
  const change = async (name, value, focus) => {
    const answer = await post("v2/switches/" + encodeURIComponent(name), { value: String(value) });
    Object.assign(data, answer);
    draw(name, answer.said);
    own.querySelector(`[aria-label="${CSS.escape(focus)}"]`)?.focus();
  };

  const draw = (changed, said) => {
    refresh();
    own.replaceChildren(
      data.problems.length ? h("div", { class: "findings" }, data.problems.map((p) => finding("warn", p))) : "",
      section("Settings", "What costs money, sends content out or interrupts you, and what steers a session. The projects of the catalog where something else holds are named.",
        h("ul", { class: "rules" }, data.switches.map((row) => settingRow(row, row.name === changed && said, change)))),
      cloudModel(data.cloud, change), keptOn(data.kept, change), prMode(data.pr_mode));
  };
  draw();

  const features = flags.filter((f) => f.kind === "feature");
  const skills = flags.filter((f) => f.kind === "skill");
  const list = (items) => h("ul", { class: "rules" }, items.map((f) => flagRow(f, refresh)));
  return h("div", null,
    pageHead("Flags", "Every switch of walter-worker: its settings, its new behaviours and the installed skills."),
    h("dl", { class: "ledger" },
      h("div", null, h("dt", null, "Switched on"), count),
      h("div", null, h("dt", null, "Flags file"), h("dd", { class: "ledger-path" }, h("code", null, data.path)))),
    h("div", { class: "findings" },
      finding(null, "A switch takes effect at the next call that reads it; nothing needs a restart."),
      finding(null, "A skill switched ", strong("off"), " is refused when Claude tries to run it, in every session.")),
    own,
    features.length ? section("Features", "Behaviours added to the tools; switch one off to go back to the old way.", list(features)) : null,
    skills.length ? section("Skills", "Every skill installed in ~/.claude/skills, and every other skill that has a switch in the flags file.", list(skills)) : empty("No skills found.", "Install them with setup/update.sh."),
    note("Every setting, with its default and where it comes from, is on the page ", link("Settings", "#/settings"), "."),
    note("The same switches from a shell: ww flag list | on | off | is <name>, and ww config show | set <name> <value>."));
}
