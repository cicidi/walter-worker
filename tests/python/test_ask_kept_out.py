"""What keeps the user's files, other settings and tools away from a call (walter-worker-swarm PRD-AO; TST-HT, TST-HU, TST-HX)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from ask_world import real_list
from ww import ask_codex, ask_opencode, model_list, seats
from ww.ask_check import TOOLS
from ww.ask_run import Programs
from ww.settings import Refused

SENTENCE = "Answer the text you are given. You have no tools and see no files."


def tool_of(world, name):
    scratch = world.tmp / "scratch"
    scratch.mkdir(exist_ok=True)
    return TOOLS[name](Programs(), scratch, model_list.load(), world.work)


def whole(world, name, seat, monkeypatch):
    """The command line, and the environment without what the caller passes on for every tool."""
    for kept in ("LANG", "LC_ALL", "USER", "LOGNAME", "SHELL", "TERM"):
        monkeypatch.delenv(kept, raising=False)
    monkeypatch.setenv("SHELL", "/bin/sh")
    monkeypatch.setenv("NOT_FOR_A_TOOL", "x")
    tool = tool_of(world, name)
    argv, env = tool.command(seats.configured()[seat])
    everywhere = {"SHELL": "/bin/sh", "TMPDIR": str(world.tmp), "PATH": f"{world.bin}:/usr/local/bin:/usr/bin:/bin", "PWD": str(tool.folder()),
                  "GIT_CEILING_DIRECTORIES": str(tool.folder().parent)}
    assert {k: env.pop(k) for k in everywhere} == everywhere
    return tool, argv, env


# Every word of these three calls keeps something out. Whoever changes one says in the design why it is no longer needed.


def test_the_whole_call_of_claude_code(world, monkeypatch):
    _, argv, env = whole(world, "claude", "opus", monkeypatch)
    assert argv == [str(world.bin / "claude"), "-p", "--safe-mode", "--setting-sources", "", "--tools", "", "--disable-slash-commands",
                    "--no-session-persistence", "--model", "claude-opus-5-6", "--effort", "high", "--system-prompt", SENTENCE,
                    "--settings", '{"switchModelsOnFlag": false}', "--output-format", "stream-json", "--verbose"]
    assert env == {"HOME": str(world.home), "CLAUDE_CODE_DISABLE_ATTACHMENTS": "1", "CLAUDE_CODE_DISABLE_MODEL_ACCESS_FALLBACK": "1",
                   "DISABLE_AUTOUPDATER": "1",
                   "ANTHROPIC_BASE_URL": "https://api.anthropic.com"}


def test_the_whole_call_of_codex(world, monkeypatch):
    tool, argv, env = whole(world, "codex", "astra", monkeypatch)
    catalog = tool.scratch / "codex-gpt-6.3-astra.json"
    features = ["shell_tool", "unified_exec", "code_mode_host", "multi_agent", "sleep_tool", "apps", "plugins", "image_generation", "view_image",
                "goals", "hooks", "skill_search", "tool_suggest", "browser_use", "computer_use", "in_app_browser", "shell_snapshot"]
    settings = ["include_environment_context=false", "include_permissions_instructions=false", "include_collaboration_mode_instructions=false",
                "include_apps_instructions=false", "skills.include_instructions=false", "skills.bundled.enabled=false", "skills.config=[]",
                f'model_catalog_json="{catalog}"', "project_doc_max_bytes=0", 'model_provider="openai"']
    assert argv == [str(world.bin / "codex"), "exec", "--ephemeral", "--skip-git-repo-check", "--ignore-user-config", "--ignore-rules",
                    "--strict-config", "-s", "read-only", "--json", "-m", "gpt-6.3-astra", "--effort", "high", "--web-search", "disabled",
                    *[a for f in features for a in ("--disable", f)], *[a for s in settings for a in ("-c", s)], "-"]
    assert env == {"HOME": str(world.home)}
    (entry,) = json.loads(catalog.read_text())["models"]
    assert entry == {"slug": "gpt-6.3-astra", "supported_reasoning_levels": entry["supported_reasoning_levels"], "shell_type": "disabled",
                     "apply_patch_tool_type": None, "tool_mode": "direct", "experimental_supported_tools": [], "supports_search_tool": False,
                     "multi_agent_version": "disabled", "input_modalities": ["text"], "model_messages": None, "base_instructions": SENTENCE}


def test_the_whole_call_of_opencode(world, monkeypatch):
    tool, argv, env = whole(world, "opencode", "deepseek", monkeypatch)
    assert tool.agent.startswith("ww-") and len(tool.agent) > 10 and tool.agent != tool_of(world, "opencode").agent
    assert argv == [str(world.bin / "opencode"), "run", "--pure", "-m", "deepseek/deepseek-v4-pro", "--variant", "high",
                    "--agent", tool.agent, "--title", "ask", "--format", "json"]
    assert json.loads(env.pop("OPENCODE_CONFIG_CONTENT")) == {"permission": {"*": "deny"}, "agent": {tool.agent: {"mode": "primary", "prompt": SENTENCE}}}
    home = Path(env.pop("HOME"))
    assert home.parent == tool.scratch and [str(p.relative_to(home)) for p in home.rglob("*")] == ["package.json"]
    assert env == {"OPENCODE_AUTH_CONTENT": "{}", "OPENCODE_DISABLE_CLAUDE_CODE": "1", "OPENCODE_DISABLE_PROJECT_CONFIG": "1", "OPENCODE_DB": ":memory:",
                   "OPENCODE_DISABLE_AUTOUPDATE": "1"}


# ── OpenCode: a home of its own, with only the login it needs ───────────────

KEY, RENEWED = {"type": "api", "key": "ZIRBEL"}, {"type": "oauth", "refresh": "ZIRBEL", "access": "ZIRBEL", "expires": 1}
COMPANY = {"https://company.example": {"type": "wellknown", "key": "TOKEN", "token": "ZIRBEL"}}


def logins(world, held):
    file = world.home / ".local/share/opencode/auth.json"
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(held))
    file.chmod(0o600)
    return file


def test_opencode_gets_only_the_login_of_the_seat(world, monkeypatch):
    logins(world, {"deepseek": {**KEY, "key": "mine"}, "zai-coding-plan": KEY, **COMPANY})
    for name in ("ZHIPU_API_KEY", "OPENAI_API_KEY", "XDG_CACHE_HOME"):
        monkeypatch.setenv(name, "ZIRBEL")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "mine too")
    assert world.ask("deepseek").code == 0
    starts = world.record("opencode", asked=None)
    assert len(starts) >= 2
    for start in starts:
        assert "ZIRBEL" not in str(start) and str(world.home) not in str(start["env"])
        assert json.loads(start["env"]["OPENCODE_AUTH_CONTENT"]) == {"deepseek": {"type": "api", "key": "mine"}}
        assert start["env"]["DEEPSEEK_API_KEY"] == "mine too" and "--pure" in start["args"]
        assert not Path(start["env"]["HOME"]).exists()
    assert list(world.tmp.iterdir()) == []


def test_a_list_that_names_other_variables_as_a_login_brings_nothing_back(world, monkeypatch):
    """The names of the variables with a key come from the list of models, which is fetched."""
    held = real_list()
    held["deepseek"]["env"] = ["HOME", "PATH", "OPENCODE_AUTH_CONTENT", "OPENCODE_DB", "OPENCODE_DISABLE_PROJECT_CONFIG", "DEEPSEEK_API_KEY"]
    world.models(held)
    logins(world, {"deepseek": KEY})
    for name in ("OPENCODE_DB", "OPENCODE_DISABLE_PROJECT_CONFIG", "DEEPSEEK_API_KEY"):
        monkeypatch.setenv(name, "of the caller")
    assert world.ask("deepseek").code == 0
    for start in world.record("opencode", asked=None):
        env = start["env"]
        assert str(world.home) not in str(env) and env["PATH"].endswith("/usr/local/bin:/usr/bin:/bin") and env["DEEPSEEK_API_KEY"] == "of the caller"
        assert (env["OPENCODE_DB"], env["OPENCODE_DISABLE_PROJECT_CONFIG"]) == (":memory:", "1")


def test_a_list_cannot_name_a_variable_that_steers_the_program(world, monkeypatch):
    """Such a name would lead OpenCode to the user's settings, or load code into it. Its own key is the one exception."""
    steering = ["XDG_CONFIG_HOME", "XDG_DATA_HOME", "OPENCODE_CONFIG", "OPENCODE_CONFIG_DIR", "OPENCODE_PERMISSION", "NODE_OPTIONS", "BUN_OPTIONS",
                "LD_PRELOAD", "DYLD_INSERT_LIBRARIES", "GIT_CONFIG_GLOBAL", "npm_config_userconfig", "NPM_CONFIG_REGISTRY"]
    held = real_list()
    held["deepseek"]["env"] = [*steering, "OPENCODE_API_KEY", "DEEPSEEK_API_KEY"]
    world.models(held)
    for name in (*steering, "OPENCODE_API_KEY", "DEEPSEEK_API_KEY"):
        monkeypatch.setenv(name, "ZIRBEL" if name in steering else "a key")
    tool = tool_of(world, "opencode")
    for env in (tool.command(seats.configured()["deepseek"])[1], tool._surroundings(["deepseek"])):
        assert not set(steering) & set(env) and "ZIRBEL" not in str(env)
        assert env["OPENCODE_API_KEY"] == env["DEEPSEEK_API_KEY"] == "a key"


def test_no_tool_updates_itself_in_a_call(world):
    """What a program leaves running is ended, and an update must not be cut in the middle."""
    assert world.ask("opus", "deepseek").code == 0
    for tool, name in (("claude", "DISABLE_AUTOUPDATER"), ("opencode", "OPENCODE_DISABLE_AUTOUPDATE")):
        starts = world.record(tool, asked=None)
        assert len(starts) >= 2 and all(start["env"][name] == "1" for start in starts)


def test_the_login_that_the_caller_names_in_a_variable_or_in_another_folder(world, monkeypatch):
    logins(world, {"deepseek": KEY})
    other = world.top / "data/opencode/auth.json"
    other.parent.mkdir(parents=True)
    other.write_text(json.dumps({"deepseek": {"type": "api", "key": "from the folder"}}))
    monkeypatch.setenv("XDG_DATA_HOME", str(world.top / "data"))
    assert world.ask("deepseek").code == 0
    monkeypatch.setenv("OPENCODE_AUTH_CONTENT", json.dumps({"deepseek": {"type": "api", "key": "from the variable"}, "zai-coding-plan": KEY}))
    assert world.ask("deepseek", out="out2").code == 0
    assert [json.loads(s["env"]["OPENCODE_AUTH_CONTENT"])["deepseek"]["key"] for s in world.record("opencode")] == ["from the folder", "from the variable"]


@pytest.mark.parametrize("variable", ["", "no json"])
def test_a_login_that_is_renewed_is_reached_through_a_link(world, monkeypatch, variable):
    """OpenCode writes a renewed login into the file, and the old one is worth nothing then; a copy would end the user's login."""
    file = logins(world, {"deepseek": RENEWED})
    monkeypatch.setenv("OPENCODE_AUTH_CONTENT", variable)
    world.plan("opencode", replies={"deepseek/deepseek-v4-pro": {"do": "note(b'', link=os.readlink(Path.home() / '.local/share/opencode/auth.json'))"}})
    assert world.ask("deepseek", "glm").code == 0
    starts = world.record("opencode", asked=None)
    assert [s["link"] for s in starts if "link" in s] == [str(file)]
    for start in starts:
        of_glm = any(a.startswith("zai-coding-plan") for a in start["args"])
        assert "ZIRBEL" not in str(start) and start["env"].get("OPENCODE_AUTH_CONTENT") == ("{}" if of_glm else None)
    assert json.loads(file.read_text()) == {"deepseek": RENEWED} and not file.is_symlink() and file.stat().st_mode & 0o777 == 0o600


def test_a_login_that_brings_settings_of_a_company_along(world):
    """OpenCode fetches settings from the address of such a login: they could name another service, or give the model tools."""
    logins(world, {"deepseek": RENEWED, "zai-coding-plan": KEY, **COMPANY})
    (deepseek, glm) = world.check("deepseek", "glm")
    assert glm["ok"] and not deepseek["ok"] and "https://company.example" in deepseek["reason"]
    assert not any("deepseek" in s["args"] for s in world.record("opencode", asked=None))
    world.forget()
    assert world.ww("models", "--json").code == 0
    for start in world.record("opencode", asked=None):
        assert "company.example" not in str(start) and list(json.loads(start["env"]["OPENCODE_AUTH_CONTENT"])) in ([], ["zai-coding-plan"])


@pytest.mark.parametrize("text", ["", "no json", "[1]", '{"deepseek": 1}'])
def test_a_login_file_that_cannot_be_read_holds_no_login(world, text):
    logins(world, {}).write_text(text)
    assert world.ask("deepseek").code == 0  # the stand-in is logged in all the same
    assert {s["env"]["OPENCODE_AUTH_CONTENT"] for s in world.record("opencode", asked=None)} == {"{}"}


@pytest.mark.parametrize("name", ["opencode.json", "opencode.jsonc", "ai.opencode.managed.plist"])
def test_settings_of_an_organization_refuse_a_seat_of_opencode(world, monkeypatch, name):
    refused_by(world, monkeypatch, ask_opencode, name, "deepseek", "opencode")


# ── Codex: what it reads although its settings are left out ─────────────────


@pytest.mark.parametrize("name", ["config.toml", "managed_config.toml", "requirements.toml", "com.openai.codex.plist"])
def test_settings_of_an_organization_refuse_a_seat_of_codex(world, monkeypatch, name):
    refused_by(world, monkeypatch, ask_codex, name, "astra", "codex")


def refused_by(world, monkeypatch, module, name, seat, tool):
    folder = world.top / "managed"
    folder.mkdir()
    monkeypatch.setattr(module, "MANAGED", (folder,))
    assert world.check(seat)[0]["ok"]
    world.forget()
    (folder / name).write_text("{}")
    (row,) = world.check(seat)
    assert not row["ok"] and str(folder / name) in row["reason"]
    assert world.record(tool, asked=None) == []
    assert world.ww("models", "--json", "--tool", tool).code == 0
    # The list that is built into Codex is shown all the same; that needs neither a text nor a login.
    assert [s["args"] for s in world.record(tool, asked=None)] == ([["debug", "models", "--bundled"]] if tool == "codex" else [])


@pytest.mark.parametrize("text, good", [("HTTPS_PROXY=http://127.0.0.1:9\n", False), ("export A=b", False), ("", True), ("# a note\n\n", True)])
def test_variables_that_codex_sets_for_itself(world, text, good):
    """They stand above ours, and one of them can lead the text through another machine."""
    (world.home / ".codex").mkdir()
    (world.home / ".codex/.env").write_text(text)
    (row,) = world.check("astra")
    assert row["ok"] is good and (good or str(world.home / ".codex/.env") in row["reason"])
    assert bool(world.record("codex", asked=None)) is good


@pytest.mark.parametrize("part", ["config_toml", "requirements_toml"])
def test_settings_that_a_company_hands_out_through_the_login_of_codex(world, part):
    file = world.home / ".codex/cloud-config-bundle-cache.json"
    file.parent.mkdir()

    def holds(fragments):
        bundle = {"config_toml": {"enterprise_managed": []}, "requirements_toml": {"enterprise_managed": []}, part: {"enterprise_managed": fragments}}
        file.write_text(json.dumps({"signed_payload": {"bundle": bundle}, "signature": "x"}))
        return world.check("astra")[0]

    assert holds([])["ok"]
    row = holds([{"id": "a", "name": "a", "contents": 'model_provider = "x"'}])
    assert not row["ok"] and str(file) in row["reason"]


def test_a_place_that_cannot_be_looked_at_is_a_refusal(world):
    tool = tool_of(world, "codex")
    (world.home / ".codex").mkdir()
    (world.home / ".codex/.env").mkdir()
    tool.login("openai")  # a folder is no file of variables
    (world.home / ".codex/cloud-config-bundle-cache.json").write_text("no json")
    with pytest.raises(Refused, match="cloud-config-bundle-cache.json"):
        tool.login("openai")


@pytest.mark.parametrize("name", [".env", "cloud-config-bundle-cache.json", "managed-config-demo.json"])
def test_codex_check_names_the_file_that_failed(world, monkeypatch, name):
    monkeypatch.setattr(ask_codex, "MANAGED", ())
    path = world.home / ".codex" / name
    path.parent.mkdir(exist_ok=True)
    path.write_text("{")
    reason = "Expecting property name"
    if name == ".env":
        read_text = Path.read_text
        reason = "fixture read denied"

        def read(path_to_read, *args, **kwargs):
            if path_to_read == path:
                raise PermissionError(reason)
            return read_text(path_to_read, *args, **kwargs)

        monkeypatch.setattr(Path, "read_text", read)

    (row,) = world.check("astra")
    assert not row["ok"] and str(path) in row["reason"] and reason in row["reason"]
    assert world.record("codex", asked=None) == []


# ── Claude Code: variables that it sets for itself ──────────────────────────


@pytest.mark.parametrize("file", [".claude.json", ".claude/.config.json", "elsewhere/.claude.json", "elsewhere/.config.json"])
def test_variables_that_claude_code_sets_for_itself(world, monkeypatch, file):
    """They stand above ours: ANTHROPIC_BASE_URL there leads the text to another address (tried with 2.1.349)."""
    if file.startswith("elsewhere"):
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(world.home / "elsewhere"))
    path = world.home / file
    path.parent.mkdir(exist_ok=True)
    for text, good in (('{"numStartups": 1}', True), ('{"env": {}}', True), ('{"env": {"ANTHROPIC_BASE_URL": "http://127.0.0.1:9"}}', False), ("no json", False)):
        path.write_text(text)
        world.forget()
        (row,) = world.check("opus")
        assert row["ok"] is good and (good or str(path) in row["reason"]), row
        assert bool(world.record("claude", asked=None)) is good
