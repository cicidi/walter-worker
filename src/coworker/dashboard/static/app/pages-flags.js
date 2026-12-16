// Flags: new behaviours and installed skills, each with its own switch.
import { api, post } from "./main.js";
import { h, section, finding, strong, note, empty } from "./ui.js";
import { pageHead } from "./pages-core.js";

function toggle(flag, onChange) {
  const msg = h("span", { class: "note switch-msg", role: "status" });
  const label = () => (flag.on ? "Switch off: " : "Switch on: ") + flag.name;
  const btn = h("button", {
    type: "button", class: "switch", role: "switch",
    "aria-checked": String(flag.on), "aria-label": label(),
    onclick: async () => {
      btn.disabled = true;
      try {
        const saved = await post("v2/flags/" + encodeURIComponent(flag.name), { on: String(!flag.on) });
        flag.on = saved.on;
        btn.setAttribute("aria-checked", String(flag.on));
        btn.setAttribute("aria-label", label());
        msg.textContent = flag.on === flag.default ? "" : `Default is ${flag.default ? "on" : "off"}`;
        onChange();
      } catch (err) {
        msg.textContent = "Not saved: " + err.message;
      }
      btn.disabled = false;
    },
  }, h("span", { class: "switch-knob" }));
  if (flag.on !== flag.default) msg.textContent = `Default is ${flag.default ? "on" : "off"}`;
  return h("div", { class: "switch-cell" }, btn, msg);
}

export async function flagsPage() {
  const data = await api("v2/flags");
  const flags = data.flags;
  const count = h("dd", null, "");
  const refresh = () => { count.textContent = `${flags.filter((f) => f.on).length} of ${flags.length}`; };
  refresh();

  const list = (items) => h("ul", { class: "rules" }, items.map((f) =>
    h("li", { class: "rule" },
      toggle(f, refresh),
      h("div", null,
        h("p", { class: "rule-text" }, h("code", null, f.name)),
        f.what ? h("p", null, f.what) : null,
        h("p", { class: "note" }, f.where)))));

  const features = flags.filter((f) => f.kind === "feature");
  const skills = flags.filter((f) => f.kind === "skill");
  return h("div", null,
    pageHead("Flags", "New behaviours and installed skills. Each one is on or off."),
    h("dl", { class: "ledger" },
      h("div", null, h("dt", null, "Flags switched on"), count),
      h("div", null, h("dt", null, "Flags file"), h("dd", { class: "ledger-path" }, h("code", null, data.path)))),
    h("div", { class: "findings" },
      finding(null, "A switch takes effect at the next call that reads it; nothing needs a restart."),
      finding(null, "A skill switched ", strong("off"), " is refused when Claude tries to run it, in every session.")),
    features.length ? section("Features", "Behaviours added to the tools; switch one off to go back to the old way.", list(features)) : null,
    skills.length ? section("Skills", "Every skill installed in ~/.claude/skills.", list(skills)) : empty("No skills found.", "Install them with setup/update.sh."),
    note("The same switches from a shell: coworker flag list | on | off | is <name>."));
}
