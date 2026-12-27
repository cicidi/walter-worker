"""Settings, features, memory and the other commands with either folder (walter-worker TST-AB, DSGN-L).

Two programs use the real functions on one home folder: the first writes, the second reads. The answers and the files
have to be the same with only the old folder, only ~/.ww, ~/.ww with its link, on a new machine, and when the
folder is moved between the two.
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from coworker import places
from coworker.adapters import claude
from coworker.rules import Rule, build_rules_block
from coworker.templates.local_claude_md import generate_local_claude_md

START = r"""
import json
from pathlib import Path
from coworker import config, flags, handoff, llm_queue, machine, options, places, rules, settings, tmux_block, tracker
from coworker.adapters import claude
from coworker.memory import audit, curator, inject, mem0_client, pending, safety, storage
from coworker.models import CoworkerConfig, FeatureConfig, ProjectCatalog, ProjectEntry
home = Path.home()
"""
WRITES = START + r"""
config.save_config(CoworkerConfig(scope="mine"), config.GLOBAL_CONFIG)
options.set_opencode_enabled(True)
settings.set_user("llm.fallback", "gemini")
config.save_project_catalog(ProjectCatalog(projects=[ProjectEntry(name="shop", local_path=str(home / "shop"))]))
config.save_feature(FeatureConfig(name="pay", description="refunds"))
flags.set_flag("handoff-skeleton", False)
(places.folder() / "rules.yaml").write_text("rules:\n- {id: r1, text: Be kind., enabled: true}\n")
tracker.append_handoff("pay", "## Handoff — 2026-12-01 — feat/pay @ shop\n- by hand\n<!-- session:s1 -->")
llm_queue.put("capture", "s1", {"session": "s1"})
claude._save_managed_mcp(home / ".claude.json", {"docs": {"command": "x"}})
storage.save_graph(storage.load_graph())
pending.stage_skill("sort-imports", "Sorts the imports", 20, "s1")
pending.approve(pending.stage_skill("name-tests", "Names the tests", 20, "s1", by_user=True))
inject.write_feature_notes("pay", "- [lesson] one")
audit.write_audit_record(pending.DEFAULT_ACTIVE_DIR + "/../memory/audit.log", "stop", "s1", "session-end", 1, 5, "ok")
curator.mark_ran(now=1.0)
tmux_block.copy_shipped(home)
tmux_block.make_private(home)
tmux_block.put_block(home)
print(json.dumps(machine.machine()["id"]))
"""
# Those that write into our folder and can be the first thing a new machine does.
WRITERS = [line for line in WRITES.removeprefix(START).strip().splitlines() if "rules.yaml" not in line and "put_block" not in line]
READS = START + r"""
print(json.dumps({
    "config": config.load_global_config().scope,
    "opencode": config.opencode_enabled(),
    "setting": settings.get("llm.fallback"),
    "projects": [p.name for p in config.load_project_catalog().projects],
    "feature": config.load_feature("pay").description,
    "flag": flags.is_on("handoff-skeleton"),
    "rules": [r.id for r in rules.load_rules()],
    "handoffs": [h["body"].splitlines()[1] for h in handoff.local_handoffs("pay")],
    "queue": llm_queue.count(),
    "mcp": claude._load_managed_mcp(home / ".claude.json"),
    "graph": storage.GRAPH_PATH.is_file() and storage.load_graph().schema_version,
    "pending": {p["name"]: p["status"] for p in pending.list_pending()},
    "breaker": safety.check_circuit_breaker()["count"],
    "notes": inject.notes_file("pay").read_text(),
    "due": curator.is_due(now=2.0),
    "tmux": tmux_block.shipped_differ(home) == [] and tmux_block.are_private(home),
    "model": mem0_client.models_dir() == places.folder() / "models",
    "machine": machine.machine()["id"],
}))
"""


@pytest.fixture
def machine(tmp_path, monkeypatch):
    """make(layout) gives a home folder, which is also HOME of this test."""
    for name in places.both_names(dict.fromkeys((n for n in os.environ if n.startswith("WW_")), "")) | dict.fromkeys(places.old_variables()):
        monkeypatch.delenv(name, raising=False)

    def make(layout: str) -> Path:
        home = tmp_path / layout.replace(" ", "-")
        home.mkdir()
        monkeypatch.setenv("HOME", str(home))
        if layout in ("old", "moved in between"):
            (home / places.OLD_FOLDER).mkdir()
        elif not layout.startswith("new machine"):
            (home / places.FOLDER).mkdir()
            (home / places.FOLDER / places.MARKER).touch()
        if layout == "new and link":
            (home / places.OLD_FOLDER).symlink_to(places.FOLDER)
        return home
    return make


def run(program: str, home: Path):
    done = subprocess.run([sys.executable, "-c", program], capture_output=True, text=True, timeout=120, cwd=home,
                          env={**os.environ, "PYTHONPATH": str(Path(places.__file__).parents[1])})
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout.splitlines()[-1])


def files(folder: Path) -> set[str]:
    found = {str(p.relative_to(folder)) for p in folder.rglob("*") if p.is_file()} - {places.MARKER}
    return {re.sub(r"\d{8}-\d{6}[^/]*", "<time>", name) for name in found}


def test_what_one_command_writes_the_next_one_reads_in_either_folder(machine):
    seen = {}
    for layout in ("old", "new", "new and link", "new machine", "moved in between"):
        home = machine(layout)
        written = run(WRITES, home)
        if layout == "moved in between":
            (home / places.OLD_FOLDER / places.MARKER).touch()
            (home / places.OLD_FOLDER).rename(home / places.FOLDER)
            (home / places.OLD_FOLDER).symlink_to(places.FOLDER)
        said = run(READS, home)
        assert said.pop("machine") == written, layout
        ours = [home / name for name in places.FOLDERS if (home / name).is_dir() and not (home / name).is_symlink()]
        assert ours == [places.folder()] and ours[0].name == (places.OLD_FOLDER if layout == "old" else places.FOLDER)
        assert (home / places.OLD_FOLDER).is_symlink() is (layout not in ("old", "new")), layout
        seen[layout] = said, files(ours[0]), {p.name for p in home.iterdir()} - set(places.FOLDERS)
    said, there, beside = seen["old"]
    assert said == {
        "config": "mine", "opencode": True, "setting": "gemini", "projects": ["shop"], "feature": "refunds", "flag": False,
        "rules": ["r1"], "handoffs": ["- by hand"], "queue": 1, "mcp": {"docs": {"command": "x"}}, "graph": "1.0",
        "pending": {"sort-imports": "pending", "name-tests": "approved"}, "breaker": 1, "notes": "- [lesson] one\n", "due": False, "tmux": True, "model": True}
    assert {"coworker.yaml", "walter-worker.json", "project.yaml", "features/pay.yaml", "machine.yaml", "mcp-managed.json",
            "tracker/pay/map.md", "memory/graph.json", "memory/audit.log", "skills/name-tests/SKILL.md"} <= there
    for layout, found in seen.items():
        assert found == seen["old"], layout


def test_whatever_writes_first_on_a_new_machine_makes_the_folder_with_its_marker_and_link(machine):
    """A plain mkdir makes a ~/.ww without the marker: then the next command makes a second folder, under the old name."""
    for number, line in enumerate(WRITERS):
        home = machine(f"new machine {number}")
        run(START + line + ("" if line.startswith("print") else "\nprint(0)"), home)
        assert (home / places.FOLDER / places.MARKER).is_file(), line
        assert os.readlink(home / places.OLD_FOLDER) == places.FOLDER, line


@pytest.mark.parametrize("layout", ["old", "new"])
def test_what_is_written_into_a_project_names_the_folder_in_use_and_stays_one_block(machine, layout):
    home = machine(layout)
    used, other = places.folder().name, places.FOLDER if layout == "old" else places.OLD_FOLDER
    text = generate_local_claude_md()
    assert f"~/{used}/project.yaml" in text and f"~/{other}/" not in text
    # A file from before, whose block names the other folder and which has lines of the user around it.
    rule = [Rule(id="r1", text="Be kind.", enabled=True)]
    before = f"mine above\n\n{build_rules_block(rule).replace(used, other)}\n\nmine below\n"
    after, _ = claude._apply_rules_block(before, rule)
    assert after == before.replace(f"~/{other}/", f"~/{used}/") and after.count(f"~/{used}/rules.yaml") == 1
    assert list(home.iterdir()) == [places.folder()], "asking wrote nothing"
