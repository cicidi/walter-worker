// Settings: every setting with its meaning, its value, its default and where it comes from (core-cli DSGN-W),
// and on the machine itself a control that changes it (DSGN-X).
import { api, post } from "./main.js";
import { h, section, finding, strong, note, empty, disclosure, link } from "./ui.js";
import { pageHead } from "./pages-core.js";

const SHOW = [["all", "All"], ["off", "What is off"], ["differs", "What differs from the default"]];
const isSkill = (row) => row.name.startsWith("skill:");

function prMode({ repos, sessions, default: ask }) {
  return section("PR mode", "Whether Claude stops for your yes before it opens or merges a pull request. Only you change it, by typing /pr-mode in a session.",
    h("ul", { class: "modes" },
      h("li", null, strong(ask), " in every project of the catalog that has no mode of its own"),
      repos.map((r) => h("li", null, strong(r.mode), " in ", h("code", null, r.repo))),
      sessions.map((s) => h("li", null, strong(s.mode), ` in the session ${s.id.slice(0, 8)}, in `, h("code", null, s.cwd)))));
}

// ── The controls ─────────────────────────────────────────────────────────────
// `on` is what a control works with: whether it is off, what was typed and not saved, the value that stood there when the
// typing began (`seen`), and `save(value)`.
// `data-key` names a control, so that the keyboard finds it again after the page was drawn anew.

const button = (row, label, onclick, disabled = false) =>
  h("button", { type: "button", "aria-label": `${label}: ${row.title}`, "data-key": `${row.name} ${label}`, onclick, disabled }, label);

function typed(row, on, key, label, attrs = {}) {
  const field = h("input", { type: "text", "aria-label": label, "data-key": `${row.name} ${key}`, disabled: on.disabled, autocomplete: "off", spellcheck: "false",
    oninput: () => on.typed.set(`${row.name} ${key}`, field.value), ...attrs });
  field.value = on.typed.get(`${row.name} ${key}`) ?? attrs.value ?? "";
  return field;
}

const form = (submit, ...parts) => h("form", { class: "actions", onsubmit: (e) => { e.preventDefault(); submit(); } }, parts);

function onOff(row, on) {
  return h("button", { type: "button", class: "switch", role: "switch", "aria-label": row.title, "aria-checked": String(row.value), "data-key": row.name,
    disabled: on.disabled, onclick: () => on.save(!row.value) }, h("span", { class: "switch-knob" }));
}

function choice(row, on) {
  const pick = h("select", { "aria-label": row.title, "data-key": row.name, disabled: on.disabled, onchange: () => on.save(pick.value) },
    row.choices.map((c) => h("option", { value: c, selected: c === row.value }, c)));
  return pick;
}

function line(row, on) {
  const field = typed(row, on, "value", row.title, { value: row.hidden ? "" : String(row.value), placeholder: row.says, inputmode: row.kind === "number" ? "numeric" : null });
  field.addEventListener("input", () => { if (!on.seen.has(row.name)) on.seen.set(row.name, row.value); });
  return form(() => on.save(field.value, false, on.seen.has(row.name) ? on.seen.get(row.name) : row.value), field, h("button", { type: "submit", "aria-label": `Save: ${row.title}`, disabled: on.disabled }, "Save"));
}

function list(row, on) {
  const field = typed(row, on, "new", `Add to: ${row.title}`, { list: row.offers.length ? "offers-" + row.name : null });
  return h("div", null,
    h("ul", { class: "setting-names" }, row.value.map((item) => h("li", { class: "actions" }, h("code", null, item),
      h("button", { type: "button", "aria-label": `Take out: ${item}`, "data-key": `${row.name} out ${item}`, disabled: on.disabled,
        onclick: () => on.save(row.value.filter((x) => x !== item)) }, "Take out")))),
    form(() => field.value.trim() && on.save([...row.value.filter((x) => x !== field.value.trim()), field.value.trim()]), field,
      row.offers.length ? h("datalist", { id: "offers-" + row.name }, row.offers.map((o) => h("option", { value: o }))) : null,
      h("button", { type: "submit", "aria-label": `Add: ${row.title}`, disabled: on.disabled }, "Add")));
}

// Seats and teams. Only the user's own names are sent; one that is not theirs becomes theirs when they change it.
function names(row, on) {
  const what = row.name === "ask.teams" ? "main opus, critic fable and astra" : "claude:claude-opus-5-6@high";
  const name = typed(row, on, "name", `Name: ${row.title}`, { placeholder: "name" });
  const says = typed(row, on, "says", `What it is: ${row.title}`, { placeholder: what, class: "wide" });
  const out = (gone) => Object.fromEntries(Object.entries(row.own).filter(([n]) => n !== gone));
  return h("div", null,
    h("ul", { class: "setting-names" }, row.names.map((n) => h("li", { class: "actions" }, h("span", null, strong(n.name), " ", n.says, n.own ? " (yours)" : ""),
      h("button", { type: "button", "aria-label": `Change: ${n.name}`, "data-key": `${row.name} change ${n.name}`, disabled: on.disabled, onclick: () => {
        for (const [field, text] of [[name, n.name], [says, n.says]]) { field.value = text; field.dispatchEvent(new Event("input")); }
        says.focus();
      } }, "Change"),
      n.own ? h("button", { type: "button", "aria-label": `Take out: ${n.name}`, "data-key": `${row.name} out ${n.name}`, disabled: on.disabled,
        onclick: () => on.save(out(n.name)) }, "Take out") : null))),
    form(() => name.value.trim() && on.save({ ...row.own, [name.value.trim()]: says.value }), name, says,
      h("button", { type: "submit", "aria-label": `Save: ${row.title}`, disabled: on.disabled }, "Save")));
}

const CONTROLS = { switch: onOff, choice, number: line, text: line, list, names };

// What came of the last change of this row: a sentence, a question, or the offer to try again.
function came(row, on) {
  const said = on.said;
  if (!said) return null;
  const again = said.ask || said.busy;
  return h("div", { class: again ? "setting-asks" : null, role: said.bad || again ? "alert" : "status" },
    h("p", { class: said.bad ? "note tone-warn" : "note" }, said.bad ? `Not saved: ${said.text}` : said.text),
    again ? h("p", { class: "actions" },
      button(row, said.ask || "Try again", () => on.save(said.value, !!said.ask || said.confirmed, said.was)),
      button(row, "Leave it", on.leave)) : null);
}

function settingRow(row, on) {
  const mine = row.who === "machine";
  const control = mine && CONTROLS[row.kind]?.(row, on);
  const wide = row.kind === "names";
  const shows = control && (["choice", "number", "text"].includes(row.kind) || (row.kind === "list" && row.value.length)); // the control itself says what the value is
  return h("li", { class: "setting", "data-name": row.name },
    h("div", null,
      h("p", { class: "rule-text" }, strong(row.title), " ", h("code", null, row.name)),
      h("p", null, row.what.split("`").map((part, i) => (i % 2 ? h("code", null, part) : part))),
      wide ? control : null,
      row.locked ? h("p", { class: "note tone-warn" }, row.locked) : null,
      row.note ? h("p", { class: "note tone-warn" }, row.note) : null,
      row.overrides.map((o) => h("p", { class: "note override" }, strong(o.says), " in ", h("code", null, o.where))),
      row.counts_from ? note(`A change counts from ${row.counts_from}.`) : null,
      row.who === "terminal" ? h("p", { class: "note" }, "Only in the terminal: ", h("code", null, row.command)) : null,
      row.who === "shown" ? note("This is the only one there is.") : null,
      came(row, on)),
    h("div", { class: "setting-value" },
      wide ? null : control,
      shows ? null : h("p", { class: row.differs ? "setting-now differs" : "setting-now" }, row.says),
      h("p", { class: "note" }, `Default: ${row.default_says}`),
      row.source === "default" ? null : h("p", { class: "note" }, "Set by ", h("code", null, row.source)),
      mine && row.resets && !on.disabled ? h("p", { class: "actions" }, button(row, "Back to the default", () => on.save(undefined))) : null));
}

export async function settingsPage() {
  let data = await api("v2/settings");
  const asked = { words: "", show: "all", skills: false };
  const typedText = new Map(), seen = new Map(), said = new Map(), saving = new Set();
  const touched = new Set(); // a row that was changed stays in sight, also when the filter no longer fits it
  const out = h("div"), above = h("div");

  // `was` is the value that the user saw: when the file holds another by now, the server changes nothing.
  const save = async (row, value, confirmed = false, was = row.own ?? row.value) => {
    if (saving.has(row.name)) return;
    saving.add(row.name);
    touched.add(row.name);
    try {
      data = await post("v2/settings/" + encodeURIComponent(row.name), {}, { was, value, confirmed });
      said.set(row.name, { text: data.said });
      forget(row.name);
    } catch (err) {
      const failed = { text: err.message, bad: err.error !== "confirm", value, confirmed, was };
      if (err.error === "confirm") failed.ask = err.yes;
      if (err.error === "busy") failed.busy = true;
      said.set(row.name, failed);
      if (["changed", "locked", "damaged"].includes(err.error)) {
        if (err.error === "changed") forget(row.name);
        data = await api("v2/settings").catch(() => data);
      }
    }
    saving.delete(row.name);
    draw(row.name);
  };
  const forget = (name) => { seen.delete(name); for (const key of typedText.keys()) if (key.startsWith(name + " ")) typedText.delete(key); };

  const settingRows = (list) => h("ul", { class: "rules" }, list.map((row) => settingRow(row, {
    disabled: !data.can_change || !!row.locked, typed: typedText, seen, said: said.get(row.name),
    save: (value, confirmed, was) => save(row, value, confirmed, was),
    leave: () => { said.delete(row.name); draw(row.name); },
  })));

  const draw = (changed) => {
    const at = document.activeElement, key = at?.dataset?.key, mark = at?.selectionStart, inside = out.contains(at) && at.closest(".setting")?.dataset.name;
    const words = asked.words.toLowerCase().split(/\s+/).filter(Boolean);
    const found = data.settings.filter((row) => touched.has(row.name) || ((asked.show === "all" || row[asked.show])
      && words.every((w) => `${row.title} ${row.name} ${row.what}`.toLowerCase().includes(w))));
    const all = !words.length && asked.show === "all";
    count.textContent = `${found.length} of ${data.settings.length} settings`;
    above.replaceChildren(data.problems.length ? h("div", { class: "findings" }, data.problems.map((p) => finding("warn", p))) : "");
    out.replaceChildren(...data.groups.map((group) => {
      const here = found.filter((row) => row.group === group);
      const skills = here.filter(isSkill);
      if (!here.length) return "";
      const off = skills.filter((row) => row.off).length;
      const fold = all && skills.length ? disclosure(`${skills.length} skills, ${off} of them off`, () => settingRows(skills), { open: asked.skills }) : null;
      fold?.querySelector(".disc-btn").addEventListener("click", (e) => { asked.skills = e.currentTarget.getAttribute("aria-expanded") === "true"; });
      return section(group, null, settingRows(all ? here.filter((row) => !isSkill(row)) : here), fold);
    }), found.length ? "" : empty("No setting fits.", "Try another word, or show all."));
    if (inside) focus(inside, key, mark, inside === changed && !!(said.get(changed)?.ask || said.get(changed)?.busy));
  };

  // The keyboard goes back to where it was; after a question it stands on "Leave it", so that a second Enter sends nothing.
  // The body of a fold comes a moment later than the page.
  const focus = (name, key, mark, asks) => queueMicrotask(() => setTimeout(() => {
    if (document.activeElement !== document.body) return;
    const row = out.querySelector(`[data-name="${CSS.escape(name)}"]`);
    const to = (asks && row?.querySelector(`[data-key="${CSS.escape(name + " Leave it")}"]`))
      || (key && row?.querySelector(`[data-key="${CSS.escape(key)}"]:not(:disabled)`)) || row?.querySelector("button:not(:disabled), select:not(:disabled), input:not(:disabled)");
    to?.focus();
    if (mark != null && to?.dataset.key === key && to.setSelectionRange) to.setSelectionRange(mark, mark);
  }));

  const count = h("p", { class: "note", role: "status" });
  const narrow = (change) => { Object.assign(asked, change); touched.clear(); draw(); };
  const search = h("input", { type: "search", placeholder: "A word of its title, its name or what it does", oninput: () => narrow({ words: search.value }) });
  const choose = h("div", { class: "seg", role: "group", "aria-label": "Which settings" }, SHOW.map(([key, label]) =>
    h("button", { type: "button", "aria-pressed": String(key === "all"), onclick: (e) => {
      for (const b of choose.children) b.setAttribute("aria-pressed", String(b === e.currentTarget));
      narrow({ show: key });
    } }, label)));
  draw();

  return h("div", null,
    pageHead("Settings", "Every setting of walter-worker: what it does, what it is, and where that comes from."),
    h("div", { class: "findings" },
      finding(null, data.can_change
        ? "A change is saved at once and counts at the next use, unless the setting says otherwise. A skill that is off is refused when Claude tries to run it."
        : "Settings are changed on the machine itself."),
      finding(null, "They are kept in ", h("code", null, data.file), ". ", h("code", null, "ww restore config"), " brings back what was in it before the last change. The ", link("rules", "#/rules"), " and the ", link("projects", "#/projects"), " have pages of their own.")),
    h("form", { class: "filters inline", role: "search", onsubmit: (e) => e.preventDefault() },
      h("label", { class: "filter grow" }, h("span", null, "Search the settings"), search), choose),
    count, above, out, prMode(data.pr_mode),
    note("The same from a shell: ww config show | set <name> <value>, and ww flag list | on | off <name>."));
}
