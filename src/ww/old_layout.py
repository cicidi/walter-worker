"""The projects and features of an older install, brought into today's form (install-and-uninstall DSGN-W, DSGN-X).

    <our folder>/project-registry.yaml         ->  <our folder>/project.yaml
    <our folder>/features/<name>/feature.yaml  ->  <our folder>/features/<name>.yaml

context.md and sources.json stay in the feature's folder, and the record links to them.

A person typed these files. So an entry that cannot be taken over stays where it is, what today's files say is never
overwritten, and an old file goes only when the backup has it and the new file holds it. The messages name fields and
never their values: a value can be a password.
"""
from __future__ import annotations

import os
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ValidationError

from . import backup, config, places
from .models import FeatureConfig, ProjectEntry

REGISTRY = "project-registry.yaml"
RECORD = "feature.yaml"
#: The other files of a feature, and the title each gets among the reference documents.
DOCUMENTS = {"context.md": "Context", "sources.json": "Sources"}


class Unusable(Exception):
    """Why an old entry stays where it is, in half a sentence."""


class NoBackup(Exception):
    """Why the old files could not be copied. Nothing was changed then."""


@dataclass
class Item:
    """One old entry and what becomes of it: new, same (today's file holds it), kept (today's differs), left, or empty."""
    what: str
    kind: str
    notes: list[str] = field(default_factory=list)
    entry: Any = None         # as it stands in the registry
    made: Any = None          # in today's form
    source: Path | None = None  # the feature.yaml, and what was read from it
    data: bytes = b""


@dataclass
class Report:
    items: list[Item] = field(default_factory=list)
    saved: Path | None = None
    written: list[Path] = field(default_factory=list)  # files that were not there before


# ── what is there ───────────────────────────────────────────────────────────


def _registry() -> Path:
    return places.folder() / REGISTRY


def _records() -> list[Path]:
    """Each features/<name>/feature.yaml, also one in a folder that may not be looked into."""
    with suppress(OSError):
        return [at / RECORD for at in sorted((places.folder() / "features").iterdir())
                if os.path.lexists(at / RECORD) or at.is_dir() and not os.access(at, os.X_OK)]
    return []


def _dead_links() -> list[Path]:
    """Links below features/ that lead nowhere: what they held cannot be told. A <name>.yaml is a record of today."""
    with suppress(OSError):
        return [at for at in sorted((places.folder() / "features").iterdir())
                if at.is_symlink() and not at.exists() and at.suffix != ".yaml"]
    return []


def found() -> list[str]:
    """The old layouts that are here, by their file names. Nothing is read."""
    records = _records()
    return [REGISTRY] * os.path.lexists(_registry()) + [f"features/<name>/{RECORD} ({len(records)})"] * bool(records)


# ── reading ─────────────────────────────────────────────────────────────────


class _Loader(yaml.SafeLoader):
    """YAML drops the first of two equal keys without a word. Here that is an error."""

    def construct_mapping(self, node, deep=False):
        seen = set()
        for key, _ in node.value:
            if isinstance(key, yaml.ScalarNode) and key.value in seen:
                raise yaml.constructor.ConstructorError(None, None, "a key is there twice", key.start_mark)
            seen.add(key.value if isinstance(key, yaml.ScalarNode) else None)
        return super().construct_mapping(node, deep)


def _read(path: Path) -> tuple[bytes, Any]:
    try:
        if path.is_symlink():
            raise Unusable(f"{path} is a link. Put the file itself there")
        data = path.read_bytes()
    except OSError as error:
        raise Unusable(f"{path} cannot be read: {error.strerror}") from None
    try:
        return data, yaml.load(data, _Loader)
    except yaml.MarkedYAMLError as error:
        # Not the text of the error: it quotes the file.
        line = f", line {error.problem_mark.line + 1}" if error.problem_mark else ""
        twice = ": a key is there twice" if error.problem == "a key is there twice" else ""
        raise Unusable(f"{path} is no valid YAML{line}{twice}") from None
    except (yaml.YAMLError, ValueError, RecursionError):  # no UTF-8 text, or a date that is none
        raise Unusable(f"{path} is no valid YAML") from None


def _plain(value: Any) -> Any:
    """A key without a value is no key, and a date is the text it was typed as."""
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [_plain(v) for v in value if v is not None]
    return str(value) if isinstance(value, date) else value


def _named(value: Any) -> Any:
    """A list of projects, in which a plain text is a name."""
    return [{"name": v} if isinstance(v, str) else v for v in value] if isinstance(value, list) else value


def _dropped(given: Any, held: Any, at: str = "") -> list[str]:
    """The fields of `given` that today's form does not hold."""
    if isinstance(given, dict):
        if not isinstance(held, dict):
            return [f"{at}{key}" for key in given if key != "name"]
        return [name for key, value in given.items()
                for name in (_dropped(value, held[key], f"{at}{key}.") if key in held else [f"{at}{key}"])]
    if isinstance(given, list) and isinstance(held, list):
        return list(dict.fromkeys(name for one, other in zip(given, held) for name in _dropped(one, other, at)))
    return []


def _made(model: type[BaseModel], raw: dict) -> Any:
    try:
        return model.model_validate(raw)
    except ValidationError as error:
        raise Unusable("; ".join(f"field '{'.'.join(map(str, p['loc']))}': {p['msg']}" for p in error.errors())) from None


def _fields(names: list[str]) -> str:
    return ", ".join(_shown(name) for name in names)


def _shown(text: Any) -> str:
    """A name for the terminal: an invisible character is written out."""
    return text if isinstance(text, str) and text.isprintable() and text else repr(text)


def _differing(old: BaseModel, today: BaseModel) -> list[str]:
    """The fields in which the old entry says something that today's does not. A default is nothing it says."""
    says, held = old.model_dump(), today.model_dump()
    return [key for key in says if key in old.model_fields_set and says[key] != held.get(key)
            and not (isinstance(says[key], list) and all(one in (held.get(key) or []) for one in says[key]))]


def _project(entry: Any) -> tuple[ProjectEntry, list[str]]:
    if not isinstance(entry, dict):
        raise Unusable("it has no fields")
    raw, notes = _plain(entry), []
    name = raw.get("name")
    if not isinstance(name, str) or not name:
        raise Unusable("it has no name that is a text")
    if "/" in name or name in (".", "..", "~") or name[0] == "-" or name != name.strip() or not name.isprintable():
        raise Unusable("today's program does not take this name. Correct it in the file")
    if "local_path" not in raw and "path" in raw:
        raw["local_path"] = raw.pop("path")
        notes.append("its field path is called local_path now")
    if isinstance(raw.get("local_path"), str):
        raw["local_path"] = os.path.expanduser(raw["local_path"])
    for side in ("upstream", "downstream"):
        if side in raw:
            raw[side] = _named(raw[side])
    made = _made(ProjectEntry, raw)
    if not os.path.exists(made.local_path):
        notes.append(f"its folder {_shown(made.local_path)} is not there")
    if lost := _dropped(raw, made.model_dump()):
        notes.append(f"today's catalog has no place for: {_fields(lost)}")
    return made, notes


def _feature(folder: Path, read: Any) -> tuple[FeatureConfig, list[str]]:
    if not isinstance(read, dict) or not read:
        raise Unusable(f"{folder / RECORD} has no fields")
    raw, notes = _plain(read), []
    said = raw.pop("name", folder.name)
    if said != folder.name:
        notes.append(f"its file calls it {_shown(said)}; the name of the folder counts")
    if "projects" in raw:
        raw["projects"] = _named(raw["projects"])
    docs = raw.setdefault("reference_docs", [])
    if isinstance(docs, list):
        for doc in docs:
            # The record moves out of the folder, so a path that started there has to be written out.
            if isinstance(doc, dict) and isinstance(doc.get("path"), str) and os.path.exists(folder / doc["path"]):
                doc["path"] = str(folder / doc["path"])
        held = [doc.get("path") for doc in docs if isinstance(doc, dict)]
        docs += [{"path": str(folder / name), "title": title} for name, title in DOCUMENTS.items()
                 if os.path.lexists(folder / name) and str(folder / name) not in held]
    made = _made(FeatureConfig, {"name": folder.name, **raw})
    gone = [doc.path for doc in made.reference_docs if "://" not in doc.path and not os.path.exists(os.path.expanduser(doc.path))]
    if gone:
        notes.append(f"carried over, but not found: {_fields(gone)}")
    if lost := _dropped(raw, made.model_dump()):
        notes.append(f"today's record has no place for: {_fields(lost)}")
    return made, notes


# ── what becomes of each entry ──────────────────────────────────────────────


def _projects(entries: list) -> list[Item]:
    """The entries of the registry, compared with today's catalog and with each other."""
    items = []
    try:
        catalog = config.read_project_catalog(places.folder() / "project.yaml")
    except (config.CatalogError, OSError, ValueError) as error:
        reason = error.message if isinstance(error, config.CatalogError) else f"project.yaml cannot be read: {type(error).__name__}"
        return [Item("every project", "left", [reason], entry) for entry in entries[:1]]
    today = {p.name: p for p in catalog.projects}
    wrong = [e.get("name") for e in catalog.wrong if isinstance(e, dict)]
    for number, entry in enumerate(entries, 1):
        name = entry.get("name") if isinstance(entry, dict) else None
        item = Item(f"project {_shown(name)}" if name else f"project, entry {number}", "left", entry=entry)
        items.append(item)
        try:
            item.made, item.notes = _project(entry)
            if name in wrong:
                raise Unusable("project.yaml has a project of this name that cannot be read. Correct that one first")
        except Unusable as why:
            item.made, item.notes = None, [str(why)]
            continue
        _compare(item, today.get(name))
    for item in items:
        same_name = [other for other in items if item.made and other.made and other.made.name == item.made.name]
        if any(other.made.model_dump() != item.made.model_dump() for other in same_name):
            item.kind, item.notes = "left", [f"the name is there twice in {REGISTRY}, with different content. Take one out"]
        elif item.kind == "new" and same_name[0] is not item:
            item.kind = "same"
    return items


def _compare(item: Item, today: BaseModel | None) -> None:
    if today is None:
        item.kind = "new"
    elif differing := _differing(item.made, today):
        item.kind = "kept"
        item.notes.append(f"the old one says something else for: {_fields(differing)}")
    else:
        item.kind = "same"


def _one_feature(record: Path) -> Item:
    folder = record.parent
    item = Item(f"feature {_shown(folder.name)}", "left", source=record)
    try:
        if folder.is_symlink():
            raise Unusable(f"{_shown(str(folder))} is a link. Put the folder itself there")
        if not config.FEATURE_NAME_RE.fullmatch(folder.name):
            raise Unusable("a name has small letters, digits and single dashes between them. Rename the folder")
        item.data, read = _read(record)
        item.made, item.notes = _feature(folder, read)
        target = folder.with_name(f"{folder.name}.yaml")
        today = None
        if os.path.lexists(target):
            try:
                today = FeatureConfig(**yaml.safe_load(target.read_bytes()))
            except Exception:  # noqa: BLE001 - whatever is wrong with it, the old one is the only good one
                raise Unusable(f"{target} is there and cannot be read. Correct or remove it first") from None
        _compare(item, today)
        if item.kind == "kept":
            linked = [doc.path for doc in today.reference_docs]
            item.notes += [f'not linked. To link it: ww feature edit {folder.name} --add-doc "{doc.title}|{doc.path}"'
                           for doc in item.made.reference_docs if doc.path not in linked]
    except Unusable as why:
        item.kind, item.made, item.notes = "left", None, [str(why)]
    return item


# ── the conversion ──────────────────────────────────────────────────────────


def _text(data: Any) -> str:
    return yaml.safe_dump(data, default_flow_style=False, sort_keys=False, allow_unicode=True)


def _unfinished(path: Path) -> Path:
    """Where _put writes first. Always the same name, so that the next run clears away what a killed one left."""
    return path.with_name(f".{path.name}.tmp")


def _put(path: Path, text: str, like: Path) -> None:
    """Write a file in one step, readable by nobody who may not read `like`.

    Where `like` is another file, `path` is new: FileExistsError when there is one, also one that came a moment ago.
    """
    tmp, mode = _unfinished(path), like.stat().st_mode & 0o777
    try:
        tmp.unlink(missing_ok=True)
        with open(tmp, "x", encoding="utf-8") as out:
            out.write(text)
        os.chmod(tmp, mode if like == path else mode & tmp.stat().st_mode | 0o600)
        (os.replace if like == path else os.link)(tmp, path)
    finally:
        with suppress(OSError):
            tmp.unlink()


def _add_projects(new: list[ProjectEntry]) -> None:
    """Behind what the catalog holds. The file is not read into today's form, so a field unknown there stays."""
    path = (places.folder() / "project.yaml").resolve()  # it may be a link into the user's own dotfiles
    held = (yaml.safe_load(path.read_bytes()) if path.exists() else None) or {}
    held["projects"] = [*(held.get("projects") or []), *(project.model_dump(exclude_none=True) for project in new)]
    _put(path, _text(held), like=path if path.exists() else _registry())


def _take_away(path: Path, data: bytes, rest: dict | None = None) -> str:
    """Remove the old file, or leave only `rest` in it. Returns why not, or ""."""
    try:
        if path.read_bytes() != data:
            return f"{path} was changed a moment ago and stays. Run ww migrate again"
        if rest:
            _put(path, _text(rest), like=path)
        else:
            path.unlink()
    except OSError as error:
        return f"{path} could not be removed: {error.strerror}. Run ww migrate again"
    return ""


def migrate(dry_run: bool = False) -> Report:
    """Convert what is there. A dry run says the same and writes nothing."""
    if not (os.path.lexists(_registry()) or _records() or _dead_links()):
        return Report()
    report = _migrate(dry_run=True)
    if dry_run or all(item.kind in ("left", "note") for item in report.items):
        return report  # nothing to write, so not even the file of the lock
    with config.catalog_alone():
        return _migrate(dry_run=False)


def _migrate(dry_run: bool) -> Report:
    report = Report()
    registry, data, held, projects = _registry(), b"", {}, []
    catalog = places.folder() / "project.yaml"
    if os.path.lexists(registry):
        try:
            data, read = _read(registry)
            held = {} if read is None else read
            entries = held.get("projects") if isinstance(held, dict) else None
            if not isinstance(held, dict) or not isinstance(entries, (list, type(None))):
                raise Unusable(f"{registry} has no list of projects under projects:")
            projects = _projects(entries or [])
            others = [str(key) for key in held if key != "projects"]
            if not entries:
                projects = [Item(REGISTRY, "empty")]
            if others and any(item.kind != "left" for item in projects):
                report.items.append(Item(REGISTRY, "note", [f"today's catalog has no place for: {_fields(others)}"]))
        except Unusable as why:
            projects = [Item(REGISTRY, "left", [str(why)])]
    features = [_one_feature(record) for record in _records()]
    dead = [Item(f"feature {_shown(at.name)}", "left", [f"{_shown(str(at))} is a link that leads nowhere"]) for at in _dead_links()]
    report.items += [*projects, *features, *dead]
    done = [item for item in projects if item.kind != "left"]
    new = [item.made for item in done if item.kind == "new"]
    ready = [item for item in features if item.kind != "left"]
    if dry_run or not (done or ready):
        return report

    was_there = catalog.exists()
    try:
        report.saved = backup.snapshot([registry] * bool(done) + [catalog] * bool(new) + [item.source for item in ready], "old-layout")
    except OSError as error:  # shutil.Error too
        raise NoBackup(error.strerror or type(error).__name__) from None
    if done:
        try:
            if new:
                _add_projects(new)
                report.written += [] if was_there else [catalog]
            stay = [item.entry for item in projects if item.kind == "left"]
            if why := _take_away(registry, data, {**held, "projects": stay} if stay else None):
                report.items.append(Item(REGISTRY, "left", [why]))
        except OSError as error:
            for item in done:
                item.kind, item.notes = "left", [f"{catalog} could not be written: {error.strerror}"]
    for item in ready:
        target = item.source.parent.with_name(f"{item.source.parent.name}.yaml")
        try:
            if item.kind == "new":
                _put(target, _text(item.made.model_dump(exclude_none=True)), like=item.source)
                report.written.append(target)
            _unfinished(target).unlink(missing_ok=True)
            why = _take_away(item.source, item.data)
        except FileExistsError:
            why = f"{target} appeared a moment ago. Run ww migrate again"
        except OSError as error:
            why = f"{target} could not be written: {error.strerror}"
        if why:
            item.kind, item.notes = "left", [why]
        with suppress(OSError):  # only a folder that is empty now
            item.source.parent.rmdir()
    return report
