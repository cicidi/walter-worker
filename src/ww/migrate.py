"""Moving a machine off the old install (install-and-uninstall DSGN-H, ARD-L, PRD-N).

The old install is `setup/install.sh`: it copied hooks into analytics/hooks/ of our folder, which
was only known by its older name then, listed them in settings.json and wrote install-manifest.json. While it is
on a machine, the plugin's hooks do nothing and its session start shows the message
built here, so no hook runs twice. The user removes the old install with
`setup/uninstall.sh`; nothing here deletes or rewrites the user's files itself.

    old_install(home)   is the old install here? File reads only, so it is cheap.
    message(home, ...)  the text the plugin shows while it is.
    strip_old_hooks(c)  settings.json without the old hooks; uninstall.sh uses it.

This file is also run on its own, by `setup/uninstall.sh`, with whatever `python3`
the machine has (3.9 on macOS), so it imports only the standard library at the top:
    python3 -I migrate.py strip-hooks SETTINGS [MANIFEST]   remove the old hooks, and those the
                                                 manifest names; print each one
    python3 -I migrate.py readable SETTINGS      exit 1 when it cannot be read as JSON
    python3 -I migrate.py by-hand PLUGIN_ROOT    what the user should check by hand
"""
from __future__ import annotations

import json
import os
import re
import shlex
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

try:
    from . import places
except ImportError:  # run on its own
    from importlib import util as _util

    _spec = _util.spec_from_file_location("places", Path(__file__).with_name("places.py"))
    places = _util.module_from_spec(_spec)
    _spec.loader.exec_module(places)

#: An old hook: its command runs a script the old install copied, or the coworker CLI. The old install knew only
#: the older name of our folder, and what it wrote says so for good.
OLD_HOOK_PATH = f"/{places.OLD_FOLDER}/analytics/hooks/"
OLD_HOOK_PREFIX = "coworker "
OLD_STATUS_LINE = f"{places.OLD_FOLDER}/analytics/hooks/status_line.py"
#: Where the old install copied skills that the plugins now provide.
OPENCODE_SKILL_DIRS = ("walter-worker", "the-super-lab", "the-super-lab-personal")


def draw_command(folder: Path | None = None) -> str:
    """What the statusLine setting runs when `ww statusline on` sets it. The path stays when a new version is installed."""
    return f"~/{(folder or places.folder()).name}/bin/ww statusline draw"


#: The same in every form it had: the folder and the program each had an older name.
_DRAWS = {f"~/{folder}/bin/{name} statusline draw" for folder in places.FOLDERS for name in ("ww", "coworker")}


def _sdd_scope() -> str:
    """DSGN-L changed where SDD steering applies; the user decides whether to keep the old way."""
    ours = f"~/{places.folder().name}"
    return ("With the old install, SDD steering (feature gate, session-start context, correction "
            "line) applied in every git checkout; with the plugin it applies only to projects in "
            f"the catalog ({ours}/project.yaml). To keep the old behavior, add the line "
            f"`sdd_scope: all` to {ours}/coworker.yaml, or add the projects with "
            "`ww project add`.")


def is_old_hook(command) -> bool:
    return isinstance(command, str) and (OLD_HOOK_PATH in command
                                         or command.startswith(OLD_HOOK_PREFIX))


def claude_dir(home: Path, environ=os.environ) -> Path:
    return Path(environ.get("CLAUDE_CONFIG_DIR") or home / ".claude")


def settings_path(home: Path, environ=os.environ) -> Path:
    return claude_dir(home, environ) / "settings.json"


def manifest_path(home: Path) -> Path:
    return places.folder() / "install-manifest.json"


def _read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return None


def hook_entries(cfg):
    """Each hook entry of a settings.json, as (event, group, hook) dicts."""
    hooks = cfg.get("hooks") if isinstance(cfg, dict) else None
    if not isinstance(hooks, dict):
        return
    for event, groups in hooks.items():
        for group in groups if isinstance(groups, list) else []:
            inner = group.get("hooks") if isinstance(group, dict) else None
            for hook in inner if isinstance(inner, list) else []:
                if isinstance(hook, dict):
                    yield event, group, hook


@dataclass
class Finding:
    old: bool
    manifest: Path | None = None  # the manifest, when there is one
    manifest_files: list = field(default_factory=list)  # files it claims; empty without schema_version 2
    hooks: list = field(default_factory=list)  # old hook commands in settings.json


def old_install(home: Path, environ=os.environ) -> Finding:
    """The old install is here when its manifest exists or settings.json still has an old hook."""
    manifest = manifest_path(home)
    hooks = [h.get("command") for _, _, h in hook_entries(_read_json(settings_path(home, environ)))
             if is_old_hook(h.get("command"))]
    if not manifest.is_file():
        return Finding(old=bool(hooks), hooks=hooks)
    data = _read_json(manifest)
    files = []
    if isinstance(data, dict) and data.get("schema_version") == 2 and isinstance(data.get("files"), list):
        files = [f for f in data["files"] if isinstance(f, str)]
    return Finding(old=True, manifest=manifest, manifest_files=files, hooks=hooks)


def strip_old_hooks(cfg: dict, recorded=()) -> list[str]:
    """Remove the old hooks from a settings.json dict in place; return their commands.

    `recorded` holds more commands that are the old install's, from its manifest.

    A group left without hooks goes, and so does an event left without groups;
    everything else stays as it is.
    """
    hooks = cfg.get("hooks")
    if not isinstance(hooks, dict):
        return []
    removed = []
    for event in list(hooks):
        groups = hooks[event]
        if not isinstance(groups, list):
            continue
        kept_groups = []
        for group in groups:
            inner = group.get("hooks") if isinstance(group, dict) else None
            if not isinstance(inner, list):
                kept_groups.append(group)
                continue
            old = [isinstance(h, dict) and (is_old_hook(h.get("command")) or h.get("command") in recorded)
                   for h in inner]
            kept = [h for h, is_old in zip(inner, old) if not is_old]
            removed += [h["command"] for h, is_old in zip(inner, old) if is_old]
            if kept:
                if len(kept) != len(inner):
                    group["hooks"] = kept
                kept_groups.append(group)
        if kept_groups:
            hooks[event] = kept_groups
        else:
            del hooks[event]
    if not hooks:
        del cfg["hooks"]
    return removed


def strip_file(path: Path, recorded=()) -> list[str]:
    """strip_old_hooks on a settings.json file; the file is rewritten only when a hook was removed.

    Through a temp file and a rename, keeping the permission bits. A file that cannot be
    read raises ValueError: "no hook found" would be a guess.
    """
    cfg = _read_json(path)
    if not isinstance(cfg, dict):
        raise ValueError(f"{path} cannot be read as JSON")
    removed = strip_old_hooks(cfg, recorded)
    if removed:
        target = Path(os.path.realpath(path))
        mode = target.stat().st_mode & 0o777
        fd, tmp = tempfile.mkstemp(dir=str(target.parent), prefix="settings.json.", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            json.dump(cfg, out, indent=2, ensure_ascii=False)
            out.write("\n")
        os.chmod(tmp, mode)
        os.replace(tmp, target)
    return removed


# ── the parts of the message ────────────────────────────────────────────────


def installed_paths(home: Path, plugin: str, environ=os.environ) -> list[Path]:
    """installPath of each install of a plugin in installed_plugins.json."""
    data = _read_json(claude_dir(home, environ) / "plugins" / "installed_plugins.json")
    plugins = data.get("plugins") if isinstance(data, dict) else None
    if not isinstance(plugins, dict):
        return []
    out = []
    for name, value in plugins.items():
        if name.split("@")[0] != plugin:
            continue
        for entry in value if isinstance(value, list) else [value]:
            if isinstance(entry, dict) and entry.get("installPath"):
                out.append(Path(entry["installPath"]))
    return out


def plugin_root(home: Path, environ=os.environ) -> Path | None:
    """The walter-worker plugin's folder: CLAUDE_PLUGIN_ROOT, else installed_plugins.json."""
    if environ.get("CLAUDE_PLUGIN_ROOT"):
        return Path(environ["CLAUDE_PLUGIN_ROOT"])
    found = installed_paths(home, "walter-worker", environ)
    return found[0] if found else None


#: One plugin for each repository the-super-lab imported skills from (install-and-uninstall ARD-AM).
IMPORTED = ("mattpocock-skills", "blader-humanizer", "op7418-humanizer-zh")


def plugin_skill_names(home: Path, root: Path | None, environ=os.environ) -> set[str]:
    """Names of the skills the plugins provide."""
    folders = [root / "skills"] if root else []
    folders += [path / "skills" for path in installed_paths(home, "the-super-lab", environ)]
    # These are rooted at their own skill folder (import-skills/, personal-skills/).
    for name in (*IMPORTED, "the-super-lab-personal"):
        folders += installed_paths(home, name, environ)
    return {skill.parent.name for folder in folders for skill in folder.glob("*/SKILL.md")}


def old_skill_copies(home: Path, names: set[str]) -> list[Path]:
    """Folders the old install copied a plugin skill into: ~/.claude/skills, cursor and opencode."""
    roots = [home / ".claude" / "skills", home / ".cursor" / "skills"]
    roots += [home / ".config" / "opencode" / "skills" / d for d in OPENCODE_SKILL_DIRS]
    # setup/opencode-cursor.sh links skills from src/ in our folder; those are the new install's.
    return [root / name for root in roots for name in sorted(names)
            if ((root / name).is_dir() or (root / name).is_symlink()) and not places.leads_into(root / name, "src")]


def old_command_files(home: Path, names: set[str], environ=os.environ) -> list[Path]:
    """Files the old install copied a plugin skill to: commands/<name>.md in the Claude Code folder.

    One named after a built-in command hides it: init.md hides /init.
    """
    folder = claude_dir(home, environ) / "commands"
    return [folder / f"{name}.md" for name in sorted(names) if (folder / f"{name}.md").is_file()]


def local_bin_file(home: Path) -> Path | None:
    """~/.local/bin/coworker when it is a real file (an old install), not a link."""
    path = home / ".local" / "bin" / "coworker"
    return path if path.is_file() and not path.is_symlink() else None


def status_line_file(home: Path, environ=os.environ) -> str | None:
    """Where the status line calls the old status_line.py: the setting, or the script it runs."""
    cfg = _read_json(settings_path(home, environ))
    line = cfg.get("statusLine") if isinstance(cfg, dict) else None
    command = line.get("command") if isinstance(line, dict) else None
    if not isinstance(command, str):
        return None
    if OLD_STATUS_LINE in command:
        return f"the statusLine setting in {settings_path(home, environ)}"
    try:
        words = shlex.split(command)
    except ValueError:
        words = command.split()
    for word in words:
        path = Path(os.path.expanduser(word))
        try:
            if path.is_file() and path.stat().st_size < 1_000_000 \
                    and OLD_STATUS_LINE in path.read_text(encoding="utf-8", errors="replace"):
                return str(path)
        except OSError:
            continue
    return None


def draws_status_line(cfg) -> bool:
    """Whether these Claude Code settings show walter-worker's own status line."""
    line = cfg.get("statusLine") if isinstance(cfg, dict) else None
    return isinstance(line, dict) and isinstance(line.get("command"), str) and line["command"] in _DRAWS


def in_the_new_name(text: bytes, folder: Path | None = None) -> bytes:
    """A service file that `ww service install` wrote, as it writes it now: the program, the folder in use, the variables."""
    names = "|".join(map(re.escape, places.FOLDERS))
    text = re.sub(rf"/(?:{names})(?=/(?:bin|logs)\b)".encode(), f"/{(folder or places.folder()).name}".encode(), text)
    text = re.sub(rf"(/(?:{names})/bin/)coworker\b".encode(), rb"\1ww", text)
    return re.sub(rb"\bCOWORKER_(?=[A-Z])", b"WW_", text)


def to_the_new_name(home: Path, after: Path | None = None, dry_run: bool = False) -> list[str]:
    """Let what an earlier version installed use the names of today (cicidi/agent-job-tracker#157).

    That is the program `ww`, the folder in use, which can still be the old one, and WW_<NAME>. It
    changes the status line, the services, the two tmux files and the two links in ~/.local/bin. What
    is the user's own, and what is right already, stays. Returns a line for each thing changed.

    A dry run writes nothing. `after` is the folder it takes for the one in use: the move has not been done then.
    """
    from . import backup, installer, service, tmux_block
    from .adapters.claude import _write_json_atomic

    if not os.access(places.folder() / "bin" / "ww", os.X_OK):
        return []
    done = []
    after = after or places.folder()
    path = settings_path(home)
    held = _read_json(path)
    if draws_status_line(held) and held["statusLine"]["command"] != draw_command(after):
        held["statusLine"]["command"] = draw_command(after)
        if not dry_run:
            _write_json_atomic(path, held)  # copies the file first
        done.append(f"status line in {path}" + ("" if dry_run else f" (as it was: {backup.BACKUP_ROOT})"))
    for unit in service.installed_units(home):
        text = unit.read_bytes()
        if in_the_new_name(text, after) != text:
            if not dry_run:
                unit.write_bytes(in_the_new_name(text, after))
            done.append(f"service {unit}")
    if not dry_run:
        service.reload(home)
    if tmux_block.setup_ran(home):
        written = tmux_block.shipped_differ(home) if dry_run else tmux_block.copy_shipped(home)
        done += [f"tmux file {home / after.name / 'tmux' / name}" for name in written]
    done += [f"link {link}" for name in installer.NAMES if (link := installer.renew_local_link(home, name, after, dry_run))]
    return done


def _handmade(home: Path) -> list[str]:
    try:
        from ww import service
    except ImportError:
        return []
    return service.handmade(home)


def _tilde(path, home: Path) -> str:
    text = str(path)
    return "~" + text[len(str(home)):] if text.startswith(str(home) + os.sep) else text


def by_hand(home: Path, finding: Finding, root: Path | None, environ=os.environ) -> list[str]:
    """The steps besides uninstall.sh, each a line; what is not on this machine is left out."""
    steps = []
    local = local_bin_file(home)
    if local:
        steps.append(f"Delete the old file {_tilde(local, home)} (rm {local}); the next fresh "
                     f"session links it to ~/{places.folder().name}/bin/coworker.")
    services = _handmade(home)
    if services:
        steps.append("Run `ww service install` to replace the hand-made dashboard service "
                     "and cron lines, then remove these: " + "; ".join(services))
    status = status_line_file(home, environ)
    if status:
        steps.append(f"Your status line calls ~/{OLD_STATUS_LINE} ({status}); "
                     "change that to `ww statusline`.")
    names = plugin_skill_names(home, root, environ)
    commands = old_command_files(home, names, environ)
    copies = old_skill_copies(home, names) + commands
    claimed = [c for c in copies if any(f.startswith(str(c) + os.sep) or f == str(c)
                                        for f in finding.manifest_files)]
    left = [c for c in copies if c not in claimed and c not in commands]
    left_commands = [c for c in commands if c not in claimed]
    if claimed:
        steps.append(f"uninstall.sh removes {len(claimed)} skill copies of the old install that "
                     "the plugins now provide.")
    if left:
        steps.append("These skill folders have the names of skills the plugins now provide, so "
                     "each would be listed twice; if they are copies from the old install, delete "
                     "them by hand: " + ", ".join(_tilde(c, home) for c in left))
    if left_commands:
        steps.append("These command files have the names of skills the plugins now provide, and one "
                     "named after a built-in command hides it (init.md hides /init); if they are "
                     "copies from the old install, delete them by hand: "
                     + ", ".join(_tilde(c, home) for c in left_commands))
    return steps


def message(home: Path, finding: Finding, root: Path | None, environ=os.environ) -> str:
    """The systemMessage shown at each fresh session start while the old install is here."""
    script = f"{root}/setup/uninstall.sh" if root else "${CLAUDE_PLUGIN_ROOT}/setup/uninstall.sh"
    steps = [f"Remove it: bash {script}"]
    steps += by_hand(home, finding, root, environ)
    steps.append(_sdd_scope())
    lines = ["walter-worker: the old install (setup/install.sh) is still on this machine, so the "
             "plugin's hooks are off and the old hooks keep running. To move to the plugin:"]
    lines += [f"{n}. {step}" for n, step in enumerate(steps, 1)]
    lines.append("Then start a new session.")
    return "\n".join(lines)


def check(home: Path, root: Path | None = None, environ=os.environ) -> dict:
    """{"old": bool, "message": str}; the message is empty when there is no old install."""
    finding = old_install(home, environ)
    if not finding.old:
        return {"old": False, "message": ""}
    return {"old": True, "message": message(home, finding, root or plugin_root(home, environ), environ)}


def main(argv: list[str]) -> int:
    home = Path.home()
    if len(argv) == 2 and argv[0] == "readable":
        return 0 if isinstance(_read_json(Path(argv[1])), dict) else 1
    if len(argv) in (2, 3) and argv[0] == "strip-hooks":
        manifest = _read_json(Path(argv[2])) if len(argv) == 3 else None
        named = manifest.get("hook_commands") if isinstance(manifest, dict) else None
        try:
            removed = strip_file(Path(argv[1]), [c for c in named or [] if isinstance(c, str)])
        except (OSError, ValueError) as error:
            print(error, file=sys.stderr)
            return 1
        for command in removed:
            print(f"  removed hook: {command}")
        return 0
    if len(argv) == 2 and argv[0] == "by-hand":
        root = Path(argv[1])
        for step in by_hand(home, old_install(home), root):
            print(f"  - {step}")
        return 0
    print("usage: migrate.py strip-hooks SETTINGS [MANIFEST] | readable SETTINGS | by-hand PLUGIN_ROOT", file=sys.stderr)
    return 2


if __name__ == "__main__":
    # Run on its own: the package is the folder above this file.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    sys.exit(main(sys.argv[1:]))
