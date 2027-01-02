"""TST-AP: a project written wrongly in the catalog costs only itself (core-cli PRD-AA)."""
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from click.testing import CliRunner

from ww import config, places
from ww.cli import main
from ww.purge import PurgeError, _catalog

HOOKS = Path(__file__).resolve().parents[2] / "src/ww/analytics/hooks"

# One wrong value for each field of an entry, and the field the message has to name.
WRONG = {
    "name": "7",
    "local_path": "[/tmp/bad]",
    "repo": "{url: x}",
    "team": "[a, b]",
    "owners": "[{email: ann@example.test}]",
    "oncall": "{who: ann}",
    "deploy": "prod",
    "env": "[PORT]",
    "upstream": "[pay]",
    "downstream": "pay",
    "knowledge_pool": "[https://example.test]",
    "refs": "{slack: [pay-help]}",
}


@pytest.fixture(autouse=True)
def _said_nothing_yet():
    config._tell.cache_clear()


def write(text: str) -> Path:
    config.PROJECT_CATALOG_PATH.write_text(text)
    return config.PROJECT_CATALOG_PATH


def with_wrong(field: str) -> str:
    fields = {"name": "bad", "local_path": "/tmp/bad", field: WRONG[field]}
    entry = ", ".join(f"{key}: {value}" for key, value in fields.items())
    return f"projects:\n- {{name: a, local_path: /tmp/a}}\n- {{{entry}}}\n- {{name: z, local_path: /tmp/z}}\n"


#: Fields that take any value. A kind that is neither personal nor company is no answer, and is kept (walter-worker DSGN-U).
ANY = {"kind"}


def test_every_field_of_an_entry_has_a_case():
    from ww.models import ProjectEntry

    assert set(WRONG) | ANY == set(ProjectEntry.model_fields)


@pytest.mark.parametrize("value", ["work", "{a: b}", "[x]", "7"])
def test_any_kind_is_read_and_kept(value):
    path = write(f"projects:\n- {{name: a, local_path: /tmp/a, kind: {value}}}\n")
    catalog = config.load_project_catalog()
    assert [p.name for p in catalog.projects] == ["a"] and catalog.projects[0].kind not in ("personal", "company")
    assert CliRunner().invoke(main, ["project", "edit", "a", "--team", "store"]).exit_code == 0
    assert yaml.safe_load(path.read_text())["projects"][0]["kind"] == str(yaml.safe_load(value))


@pytest.mark.parametrize("field", WRONG)
def test_a_wrong_field_costs_only_its_own_project(field):
    path = write(with_wrong(field))
    wrong = yaml.safe_load(path.read_text())["projects"][1]

    listed = CliRunner().invoke(main, ["project", "list"])
    assert listed.exit_code == 0
    assert "/tmp/a" in listed.stdout and "/tmp/z" in listed.stdout and "/tmp/bad" not in listed.stdout
    assert ("entry 2" if field == "name" else "'bad'") in listed.stderr and f"'{field}" in listed.stderr

    assert CliRunner().invoke(main, ["project", "add", "new", "--path", "/tmp/new"]).exit_code == 0
    assert CliRunner().invoke(main, ["project", "edit", "a", "--team", "store"]).exit_code == 0
    assert CliRunner().invoke(main, ["project", "remove", "z"]).exit_code == 0
    kept = yaml.safe_load(path.read_text())["projects"]
    assert wrong in kept, "a save must not delete what the user wrote"
    assert sorted(str(p["name"]) for p in kept) == sorted(["a", "new", str(wrong["name"])])


@pytest.mark.parametrize("entry", ["just text", "[a, b]", "null", "{local_path: /tmp/x}"])
def test_an_entry_that_is_no_project_is_left_out_too(entry, capsys):
    path = write(f"projects:\n- {{name: a, local_path: /tmp/a}}\n- {entry}\n")
    catalog = config.load_project_catalog()
    assert [p.name for p in catalog.projects] == ["a"]
    assert "entry 2" in capsys.readouterr().err
    config.save_project_catalog(catalog)
    assert yaml.safe_load(path.read_text())["projects"][1] == yaml.safe_load(entry)


def test_a_wrong_project_is_told_once_in_a_process(capsys):
    write(with_wrong("team"))
    config.load_project_catalog()
    config.load_project_catalog()
    assert capsys.readouterr().err.count("'bad'") == 1


def test_a_project_of_the_name_of_a_wrong_one_is_not_added_beside_it():
    path = write(with_wrong("team"))
    before = path.read_text()
    assert CliRunner().invoke(main, ["project", "add", "bad", "--path", "/tmp/other"]).exit_code != 0
    assert path.read_text() == before


@pytest.mark.parametrize("text, line", [
    ("projects:\n- name: a\n  local_path: [/tmp/a\n- name: b\n", 4),
    ("projects:\n\t- name: a\n", 2),
    ("projects:\n- name: a\x07\n", 2),
])
def test_a_file_that_is_no_yaml_names_the_line(text, line):
    path = write(text)
    result = CliRunner().invoke(main, ["project", "add", "new", "--path", "/tmp/new"])
    assert result.exit_code == 1 and isinstance(result.exception, SystemExit), "a message, not a stack trace"
    assert str(path) in result.stderr and f"line {line}" in result.stderr
    assert path.read_text() == text


def test_a_file_that_is_no_text_names_the_line():
    config.PROJECT_CATALOG_PATH.write_bytes(b"projects:\n- name: a\n  team: \xff\n")
    result = CliRunner().invoke(main, ["project", "list"])
    assert result.exit_code == 1 and "line 3" in result.stderr


@pytest.mark.parametrize("text", ["- name: a\n", "projects: {a: /tmp/a}\n", "just text\n"])
def test_a_file_without_a_list_of_projects_is_refused(text):
    path = write(text)
    result = CliRunner().invoke(main, ["project", "add", "new", "--path", "/tmp/new"])
    assert result.exit_code == 1 and "projects" in result.stderr
    assert path.read_text() == text


@pytest.mark.parametrize("text", ["", "projects:\n", "projects: []\n"])
def test_an_empty_catalog_is_no_error(text):
    write(text)
    assert config.load_project_catalog().projects == []


def test_purge_refuses_and_names_the_project_and_the_field(tmp_path, monkeypatch):
    """It would leave the blocks in that project and delete the only record of where the project is."""
    monkeypatch.setenv("HOME", str(tmp_path))
    (places.make_folder() / "project.yaml").write_text(with_wrong("local_path"))
    with pytest.raises(PurgeError, match="(?s)'bad'.*local_path.*nothing was deleted"):
        _catalog(tmp_path)


def test_the_hooks_still_know_the_other_projects(tmp_path, monkeypatch):
    """feature_gate.py reads the file itself, line by line; on-correction.py asks it."""
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    good = tmp_path / "good"
    good.mkdir()
    (places.make_folder() / "project.yaml").write_text(
        f"projects:\n- name: bad\n  local_path: [/tmp/bad]\n  team: [a]\n- name: good\n  local_path: {good}\n")
    code = "import feature_gate, sys; print(feature_gate.listed(sys.argv[1]), feature_gate.listed('/tmp/bad'))"
    said = subprocess.run([sys.executable, "-c", code, str(good)], cwd=HOOKS, env={"HOME": str(home), "PATH": "/usr/bin:/bin"},
                          capture_output=True, text=True, check=True).stdout
    assert said.split() == ["True", "False"]


def test_a_folder_in_place_of_the_name_is_added_under_its_own_name(tmp_path):
    """`ww project add ~/code/shop` made a project called "/home/me/code/shop"."""
    (tmp_path / "shop").mkdir()
    assert CliRunner().invoke(main, ["project", "add", str(tmp_path / "shop")]).exit_code == 0
    assert [(p.name, p.local_path) for p in config.load_project_catalog().projects if p.name == "shop"] == [
        ("shop", str((tmp_path / "shop").resolve()))]
    said = CliRunner().invoke(main, ["project", "add", str(tmp_path / "none")])
    assert said.exit_code == 1 and "--path" in said.output
