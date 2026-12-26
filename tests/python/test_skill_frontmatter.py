"""G11: All skills/*/SKILL.md must conform to the canonical frontmatter schema.
Required fields: name, version, description, triggers (list, >=1), when-to-use."""
import re
from pathlib import Path
import pytest
import yaml

SKILLS_DIR = Path(__file__).resolve().parents[2] / "skills"
REQUIRED = {"name", "version", "description", "triggers", "when-to-use"}
OPTIONAL = {"aliases", "license", "compatibility", "user-invocable", "disable-model-invocation"}


def _skill_files():
    return sorted(SKILLS_DIR.glob("*/SKILL.md"))


def _parse_fm(path):
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return None, "no opening ---"
    closing = text.find("---", 3)
    if closing == -1:
        return None, "no closing ---"
    try:
        fm = yaml.safe_load(text[3:closing])
    except yaml.YAMLError as e:
        return None, f"YAML error: {e}"
    return fm, None


@pytest.mark.parametrize("skill_file", _skill_files(), ids=lambda p: p.parent.name)
def test_frontmatter_has_required_fields(skill_file):
    fm, err = _parse_fm(skill_file)
    assert err is None, f"{skill_file}: {err}"
    assert isinstance(fm, dict), f"{skill_file}: frontmatter must be a YAML mapping"
    missing = REQUIRED - set(fm.keys())
    assert not missing, f"{skill_file}: missing required fields: {missing}"
    assert isinstance(fm["version"], str) and fm["version"], f"{skill_file}: version required"
    triggers = fm.get("triggers", [])
    assert isinstance(triggers, list) and len(triggers) >= 1, \
        f"{skill_file}: triggers must be a non-empty list"
    when = fm.get("when-to-use", "")
    assert isinstance(when, str) and when.strip(), f"{skill_file}: when-to-use required and non-empty"


def faults(fm):
    """The rules of skills/SCHEMA.md that a frontmatter breaks, besides the required fields."""
    found = [f"{key} is not in the schema" for key in fm if key not in REQUIRED | OPTIONAL]
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", str(fm.get("name"))):
        found.append("name")
    if not re.fullmatch(r"\d+\.\d+\.\d+", str(fm.get("version"))):
        found.append("version")
    if any(t != str(t).lower() for t in fm.get("triggers", [])):
        found.append("triggers")
    if "compatibility" in fm and not re.fullmatch(r"[a-z-]+(,[a-z-]+)*", str(fm["compatibility"])):
        found.append("compatibility")
    return found + [key for key in ("user-invocable", "disable-model-invocation") if not isinstance(fm.get(key, True), bool)]


@pytest.mark.parametrize("skill_file", _skill_files(), ids=lambda p: p.parent.name)
def test_each_value_follows_the_rule_of_its_field(skill_file):
    assert faults(_parse_fm(skill_file)[0]) == []


def test_names_are_unique():
    names = [_parse_fm(f)[0]["name"] for f in _skill_files()]
    assert len(names) == len(set(names))


@pytest.mark.parametrize("wrong, named", [
    ({"color": "red"}, "color is not in the schema"), ({"name": "My_Skill"}, "name"), ({"version": "0.2"}, "version"),
    ({"triggers": ["PR mode"]}, "triggers"), ({"compatibility": ["claude-code"]}, "compatibility"),
    ({"user-invocable": "yes please"}, "user-invocable"),
])
def test_a_broken_rule_is_found(wrong, named):
    right = {"name": "a-skill", "version": "0.1.0", "triggers": ["a skill"], "compatibility": "claude-code,opencode"}
    assert faults(right) == [] and faults(right | wrong) == [named]


def test_the_schema_file_names_every_field():
    text = (SKILLS_DIR / "SCHEMA.md").read_text(encoding="utf-8")
    assert not [key for key in REQUIRED | OPTIONAL if f"- `{key}`:" not in text]


def test_scaffold_conforms(monkeypatch):
    """Running 'coworker skill new test-skill' produces schema-compliant output."""
    from click.testing import CliRunner
    from coworker.cli import main
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        monkeypatch.setattr("coworker.cli.GLOBAL_DIR", Path(tmp))
        runner = CliRunner()
        monkeypatch.chdir(tmp)
        result = runner.invoke(main, ["skill", "new", "test-skill"])
        assert result.exit_code == 0

        skill_md = Path(tmp) / "skills" / "test-skill" / "SKILL.md"
        assert skill_md.exists()

        fm, err = _parse_fm(skill_md)
        assert err is None
        assert fm["name"] == "test-skill"
        assert fm["version"] == "0.1.0"
        assert isinstance(fm["triggers"], list) and len(fm["triggers"]) >= 1
        assert fm["when-to-use"].strip()
        assert faults(fm) == []


@pytest.mark.parametrize("skill_file", _skill_files(), ids=lambda p: p.parent.name)
def test_no_positional_parameters(skill_file):
    """A client replaces $1, $2 ... in a skill's text with the words of the skill's
    arguments, so a shell snippet that uses them breaks when it is invoked with
    arguments (#58). Use named variables instead."""
    hits = [
        f"{n}: {line.strip()}"
        for n, line in enumerate(skill_file.read_text(encoding="utf-8").splitlines(), 1)
        if re.search(r"\$\d", line)
    ]
    assert not hits, f"{skill_file}: $<digit> is replaced by skill arguments:\n" + "\n".join(hits)
