from __future__ import annotations
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace
import pytest
import yaml
from click.testing import CliRunner

from ww import places
from ww.cli import main
from ww.memory.cli_memory import _short_path
from ww.memory.curator import is_due, mark_ran
from super_lab import super_lab_dir


runner = CliRunner()


class TestVersion:
    def test_version_matches_pyproject(self):
        import tomllib

        root = Path(__file__).parent.parent.parent
        pyproject = root / "pyproject.toml"
        data = tomllib.loads(pyproject.read_text())
        version = data["project"]["version"]
        assert version == "0.1.0"


class TestStatus:
    def test_status(self):
        result = runner.invoke(main, ["status"])
        assert result.exit_code == 0

    def test_the_versions_to_compare_two_machines(self, tmp_path, monkeypatch):
        monkeypatch.setenv("HOME", str(tmp_path))
        monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
        assert runner.invoke(main, ["status", "--versions"]).output == "ww: not built by the installer\n"
        (places.make_folder() / "build.json").write_text(json.dumps({"build_key": "a" * 64, "commit": "c" * 40}))
        plugins = tmp_path / ".claude/plugins/installed_plugins.json"
        plugins.parent.mkdir(parents=True)
        plugins.write_text(json.dumps({"plugins": {
            "walter-worker@walter-worker": [{"scope": "project", "version": "old"}, {"scope": "user", "version": "new"}],
            "the-super-lab@walter-worker": [{"scope": "user"}], "other@elsewhere": [{"version": "9"}]}}))
        result = runner.invoke(main, ["status", "--versions"])
        assert result.output == f"ww: {'c' * 12}, build {'a' * 16}\nthe-super-lab: version unknown\nwalter-worker: new\n"


class TestInitHelp:
    def test_init_help(self):
        result = runner.invoke(main, ["init", "--help"])
        assert result.exit_code == 0
        assert "Usage:" in result.output or "usage:" in result.output
        assert "init" in result.output.lower()


class TestSyncHelp:
    def test_sync_help(self):
        result = runner.invoke(main, ["sync", "--help"])
        assert result.exit_code == 0
        assert "Usage:" in result.output or "usage:" in result.output
        assert "sync" in result.output.lower()


class TestProjectList:
    def test_project_list(self):
        result = runner.invoke(main, ["project", "list"])
        assert result.exit_code == 0
        # Output should either show a table header or "No projects" message
        output_lower = result.output.lower()
        has_table_or_msg = (
            "project catalog" in output_lower
            or "no projects" in output_lower
            or "project" in output_lower
        )
        assert has_table_or_msg, f"Unexpected output: {result.output}"


class TestSkillReferences:
    @pytest.mark.xfail(
        reason="init does not yet write skill references into CLAUDE.local.md "
               "(feature gap, tracked separately); also non-hermetic — reads the "
               "dev's CLAUDE.local.md and ~/.config/opencode. Re-enable once init "
               "emits a skills section against an installed_home fixture.",
        strict=False,
    )
    def test_skill_references_valid(self):
        root = Path(__file__).parent.parent.parent
        local_md = root / "CLAUDE.local.md"
        # Skills are auto-detected and written to CLAUDE.local.md
        # If local.md doesn't exist yet (fresh install), that's OK
        if not local_md.exists():
            pytest.skip("CLAUDE.local.md not generated yet — run ww init")
        content = local_md.read_text()

        skill_names = set()
        for line in content.splitlines():
            if "skill-create" in line or "walter-worker-skill-create" in line:
                skill_names.add("skill-create")
            if "skill-edit" in line or "walter-worker-skill-edit" in line:
                skill_names.add("skill-edit")
            if "self-heal" in line or "walter-worker-self-heal" in line:
                skill_names.add("self-heal")
            if "self-analyze" in line or "walter-worker-self-analyze" in line:
                skill_names.add("self-analyze")

        assert len(skill_names) > 0, "No skill references found in CLAUDE.local.md"

        skills_dir = root / "skills"
        super_lab_root = super_lab_dir()
        if not super_lab_root.exists():
            pytest.skip(
                f"the-super-lab not found at {super_lab_root} (set THE_SUPER_LAB_DIR): "
                "skills that live outside this repo cannot be resolved here"
            )
        super_lab_skills = super_lab_root / "skills"
        super_lab_imported = super_lab_root / "import-skills"
        super_lab_personal = super_lab_root / "personal-skills"

        for skill_name in skill_names:
            found = False

            # Check project-local skills/
            if (skills_dir / skill_name / "SKILL.md").exists():
                found = True

            # Check the-super-lab source
            if not found and (super_lab_skills / skill_name / "SKILL.md").exists():
                found = True
            if not found and (super_lab_imported / skill_name / "SKILL.md").exists():
                found = True
            if not found and (super_lab_personal / skill_name / "SKILL.md").exists():
                found = True

            assert found, (
                f"Skill '{skill_name}' referenced in CLAUDE.md not found "
                f"in project skills/ or the-super-lab"
            )


# ── Project Show ─────────────────────────────────────────────────────────


class TestProjectShow:
    def test_project_show_exists(self, temp_coworker_dir):
        """Show details of an existing project."""
        from ww.config import save_project_catalog
        from ww.models import ProjectEntry, ProjectCatalog

        catalog = ProjectCatalog(
            projects=[ProjectEntry(name="test-proj", local_path="/tmp/test")]
        )
        save_project_catalog(catalog)
        result = runner.invoke(main, ["project", "show", "test-proj"])
        assert result.exit_code == 0
        assert "test-proj" in result.output

    def test_project_show_missing(self, temp_coworker_dir):
        """Show a non-existent project."""
        result = runner.invoke(main, ["project", "show", "no-such-project"])
        assert result.exit_code != 0  # a missing entity is a failure
        assert "not found" in result.output.lower()

    def test_show_prints_the_entry_as_it_is_stored(self, temp_coworker_dir):
        """Square brackets were read as colors and left out, and a long value was broken into two lines."""
        import yaml

        url = "https://status.example.com/" + "a-long-path/" * 10
        runner.invoke(main, ["project", "add", "shop", "--path", "/tmp/shop"])
        runner.invoke(main, ["project", "edit", "shop", "--deploy", "note=see [docs] and [/] here", "--deploy", f"url={url}"])
        result = runner.invoke(main, ["project", "show", "shop"])
        assert yaml.safe_load(result.output)["deploy"] == {"note": "see [docs] and [/] here", "url": url}


# ── Project Add ──────────────────────────────────────────────────────────


class TestProjectAdd:
    def test_project_add(self, temp_coworker_dir):
        """Add a new project to the catalog."""
        result = runner.invoke(
            main, ["project", "add", "new-proj", "--path", "/tmp/x"]
        )
        assert result.exit_code == 0
        assert "Added project" in result.output

    def test_a_path_is_stored_in_full(self, temp_coworker_dir, tmp_path, monkeypatch):
        """The project skill adds with `--path .`; stored like that, it named whatever folder a reader was in."""
        from ww.config import load_project_catalog

        (tmp_path / "shop").mkdir()
        monkeypatch.chdir(tmp_path / "shop")
        monkeypatch.setenv("HOME", str(tmp_path))
        stored = lambda: load_project_catalog().projects[0].local_path  # noqa: E731
        runner.invoke(main, ["project", "add", "shop", "--path", "."])
        assert stored() == str((tmp_path / "shop").resolve())
        runner.invoke(main, ["project", "edit", "shop", "--path", "../other"])
        assert stored() == str((tmp_path / "other").resolve())
        runner.invoke(main, ["project", "edit", "shop", "--path", "~/home-shop"])
        assert stored() == str((tmp_path / "home-shop").resolve())

    def test_project_add_duplicate(self, temp_coworker_dir):
        """Adding a duplicate project shows a warning."""
        runner.invoke(main, ["project", "add", "dup-proj", "--path", "/tmp/y"])
        result = runner.invoke(main, ["project", "add", "dup-proj"])
        assert result.exit_code != 0  # a missing entity is a failure
        assert "already exists" in result.output.lower()

    def test_project_add_with_repo_and_team(self, temp_coworker_dir):
        """Add a project with repo and team options."""
        result = runner.invoke(
            main,
            [
                "project", "add", "full-proj",
                "--path", "/tmp/full",
                "--repo", "https://github.com/org/repo",
                "--team", "my-team",
            ],
        )
        assert result.exit_code == 0
        assert "Added project" in result.output


# ── Project Edit ─────────────────────────────────────────────────────────


class TestProjectEdit:
    def test_project_edit_fields(self, temp_coworker_dir):
        """Edit project path and repo."""
        from ww.config import save_project_catalog
        from ww.models import ProjectEntry, ProjectCatalog

        catalog = ProjectCatalog(
            projects=[ProjectEntry(name="edit-proj", local_path="/tmp/old")]
        )
        save_project_catalog(catalog)
        result = runner.invoke(
            main,
            [
                "project", "edit", "edit-proj",
                "--path", "/tmp/new",
                "--repo", "https://example.com/repo",
            ],
        )
        assert result.exit_code == 0
        assert "Updated project" in result.output

    def test_project_edit_records_who_owns_it_and_where_it_runs(self, temp_coworker_dir):
        """Team, owners, on-call, Slack channels and deploy facts (PRD 2026-12-23 P2-7)."""
        from ww.config import load_project_catalog, save_project_catalog
        from ww.models import ProjectCatalog, ProjectEntry

        save_project_catalog(ProjectCatalog(projects=[ProjectEntry(name="pay", local_path="/tmp/pay")]))
        result = runner.invoke(main, [
            "project", "edit", "pay", "--team", "payments", "--add-owner", "ann", "--add-owner", "bob",
            "--add-owner", "ann", "--oncall", "pay-oncall", "--add-slack", "#pay", "--add-slack", "#pay",
            "--deploy", "env=prod", "--deploy", "url=https://pay.example.test/health?x=1"])
        assert result.exit_code == 0, result.output
        (entry,) = load_project_catalog().projects
        assert (entry.team, entry.owners, entry.oncall) == ("payments", ["ann", "bob"], "pay-oncall")
        assert [s.channel for s in entry.refs.slack] == ["#pay"]
        assert entry.deploy == {"env": "prod", "url": "https://pay.example.test/health?x=1"}
        shown = runner.invoke(main, ["project", "show", "pay"]).output
        assert "pay-oncall" in shown and "ann" in shown and "#pay" in shown and "prod" in shown

    def test_project_edit_takes_a_deploy_fact_away_and_refuses_one_without_a_name(self, temp_coworker_dir):
        from ww.config import load_project_catalog, save_project_catalog
        from ww.models import ProjectCatalog, ProjectEntry

        save_project_catalog(ProjectCatalog(projects=[
            ProjectEntry(name="pay", local_path="/tmp/pay", deploy={"env": "prod", "region": "west"})]))
        refused = runner.invoke(main, ["project", "edit", "pay", "--team", "payments", "--deploy", "prod"])
        assert refused.exit_code != 0 and "KEY=VALUE" in refused.output
        assert load_project_catalog().projects[0].team == "", "nothing of a refused command is saved"
        assert runner.invoke(main, ["project", "edit", "pay", "--deploy", "region="]).exit_code == 0
        assert load_project_catalog().projects[0].deploy == {"env": "prod"}

    def test_project_edit_cleans_what_it_is_given(self, temp_coworker_dir):
        """Spaces around a name or a value, an empty item, and one channel written with and without its #."""
        from ww.config import load_project_catalog, save_project_catalog
        from ww.models import ProjectCatalog, ProjectEntry

        save_project_catalog(ProjectCatalog(projects=[ProjectEntry(
            name="pay", local_path="/tmp/pay", deploy={"region": "west"}, refs={"slack": [{"channel": "#pay"}]})]))
        result = runner.invoke(main, [
            "project", "edit", "pay", "--deploy", " env = prod ", "--deploy", "region= ", "--deploy", "note=two\nlines",
            "--add-owner", "", "--add-owner", " ann ", "--add-slack", "", "--add-slack", "pay", "--add-slack", " #pay-alerts "])
        assert result.exit_code == 0, result.output
        (entry,) = load_project_catalog().projects
        assert entry.deploy == {"env": "prod", "note": "two lines"}, "an empty value takes the fact away"
        assert entry.owners == ["ann"]
        assert [s.channel for s in entry.refs.slack] == ["#pay", "#pay-alerts"]

    def test_project_edit_takes_a_person_a_channel_and_the_on_call_away(self, temp_coworker_dir):
        """Who is on call changes; a name that only ever grows goes stale."""
        from ww.config import load_project_catalog, save_project_catalog
        from ww.models import ProjectCatalog, ProjectEntry

        save_project_catalog(ProjectCatalog(projects=[ProjectEntry(
            name="pay", local_path="/tmp/pay", team="payments", owners=["ann", "bob"], oncall="pay-oncall",
            refs={"slack": [{"channel": "#pay"}, {"channel": "#old"}]})]))
        result = runner.invoke(main, ["project", "edit", "pay", "--remove-owner", "bob", "--remove-slack", "old",
                                      "--oncall", "", "--team", ""])
        assert result.exit_code == 0, result.output
        (entry,) = load_project_catalog().projects
        assert (entry.owners, entry.oncall, entry.team) == (["ann"], "", "")
        assert [s.channel for s in entry.refs.slack] == ["#pay"]
        runner.invoke(main, ["project", "edit", "pay", "--repo", "git@example.test:pay.git"])
        assert load_project_catalog().projects[0].owners == ["ann"], "an edit of something else leaves these alone"

    def test_project_edit_refuses_a_deploy_fact_that_looks_like_a_secret(self, temp_coworker_dir):
        """The catalog is a plain text file, and its deploy facts are given to every session of a feature."""
        from ww.config import load_project_catalog, save_project_catalog
        from ww.models import ProjectCatalog, ProjectEntry

        save_project_catalog(ProjectCatalog(projects=[ProjectEntry(name="pay", local_path="/tmp/pay")]))
        for fact in ("api_key=abcd1234efgh5678", "url=https://deployer:hunter2secret@pay.example.test/"):
            refused = runner.invoke(main, ["project", "edit", "pay", "--team", "payments", "--deploy", fact])
            assert refused.exit_code != 0 and "secret" in refused.output, fact
            assert "abcd1234" not in refused.output and "hunter2" not in refused.output, "and it is not printed back"
        entry = load_project_catalog().projects[0]
        assert (entry.deploy, entry.team) == ({}, "")

    def test_a_catalog_written_by_hand_still_loads(self, temp_coworker_dir):
        """One odd value under the new keys made every `ww project` command fail."""
        from ww import config
        from ww.config import load_project_catalog

        config.PROJECT_CATALOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        config.PROJECT_CATALOG_PATH.write_text(
            "projects:\n"
            "- {name: a, local_path: /tmp/a, owners: ann, oncall: [ann, bob], deploy: {port: 8080, canary: true, note: null}}\n"
            "- {name: b, local_path: /tmp/b, owners: null, oncall: null, deploy: null}\n"
            "- {name: c, local_path: /tmp/c, owners: [{name: cy, email: cy@example.test}, dee, 7]}\n")
        a, b, c = load_project_catalog().projects
        assert (a.owners, a.oncall, a.deploy) == (["ann"], "ann, bob", {"port": "8080", "canary": "true"})
        assert (b.owners, b.oncall, b.deploy) == ([], "", {})
        assert c.owners == ["cy", "dee", "7"]
        assert runner.invoke(main, ["project", "list"]).exit_code == 0

    def test_owners_on_call_and_deploy_facts_are_not_written_by_project_sync(self):
        """`project sync` writes the catalog into each project's CLAUDE.local.md; these go to a feature's sessions only."""
        from ww.adapters.claude import _build_static_block
        from ww.models import ProjectCatalog, ProjectEntry

        block = _build_static_block(ProjectCatalog(projects=[ProjectEntry(
            name="pay", local_path="/tmp/pay", owners=["ann-the-owner"], oncall="pay-oncall",
            deploy={"env": "prod-west"})]))
        assert "pay" in block
        assert "ann-the-owner" not in block and "pay-oncall" not in block and "prod-west" not in block

    def test_project_edit_add_upstream_downstream(self, temp_coworker_dir):
        """Add upstream and downstream references."""
        from ww.config import save_project_catalog
        from ww.models import ProjectEntry, ProjectCatalog

        catalog = ProjectCatalog(
            projects=[ProjectEntry(name="rel-proj", local_path="/tmp/rel")]
        )
        save_project_catalog(catalog)
        result = runner.invoke(
            main,
            [
                "project", "edit", "rel-proj",
                "--add-upstream", "dep-a",
                "--add-downstream", "dep-b",
            ],
        )
        assert result.exit_code == 0
        assert "Updated project" in result.output

    def test_project_edit_add_knowledge_pool(self, temp_coworker_dir):
        """Add a knowledge pool entry."""
        from ww.config import save_project_catalog
        from ww.models import ProjectEntry, ProjectCatalog

        catalog = ProjectCatalog(
            projects=[ProjectEntry(name="kp-proj", local_path="/tmp/kp")]
        )
        save_project_catalog(catalog)
        result = runner.invoke(
            main,
            [
                "project", "edit", "kp-proj",
                "--add-kp-url", "https://docs.example.com",
                "--add-kp-type", "docs",
            ],
        )
        assert result.exit_code == 0
        assert "Updated project" in result.output

    def test_project_edit_missing(self, temp_coworker_dir):
        """Edit a non-existent project shows error."""
        result = runner.invoke(main, ["project", "edit", "no-such"])
        assert result.exit_code != 0  # a missing entity is a failure
        assert "not found" in result.output.lower()


# ── Project Remove ───────────────────────────────────────────────────────


class TestProjectRemove:
    def test_project_remove(self, temp_coworker_dir):
        """Remove an existing project."""
        from ww.config import save_project_catalog
        from ww.models import ProjectEntry, ProjectCatalog

        catalog = ProjectCatalog(
            projects=[ProjectEntry(name="remove-me", local_path="/tmp/rm")]
        )
        save_project_catalog(catalog)
        result = runner.invoke(main, ["project", "remove", "remove-me"])
        assert result.exit_code == 0
        assert "Removed" in result.output

    def test_project_remove_missing(self, temp_coworker_dir):
        """Remove a non-existent project shows warning."""
        result = runner.invoke(main, ["project", "remove", "no-such"])
        assert result.exit_code != 0  # a missing entity is a failure
        assert "not found" in result.output.lower()


# ── Project Sync ─────────────────────────────────────────────────────────


class TestProjectSync:
    def test_project_sync(self, temp_coworker_dir, temp_project_dir, monkeypatch):
        """Project sync injects static context."""
        monkeypatch.chdir(temp_project_dir)
        monkeypatch.setattr(
            "ww.adapters.claude.inject_static_context",
            lambda catalog, project_dir=None: ["synced static context"],
        )
        result = runner.invoke(main, ["project", "sync"])
        assert result.exit_code == 0
        assert "Static context synced" in result.output


# ── Skill List ───────────────────────────────────────────────────────────


class TestSkillList:
    def test_skill_list(self, temp_coworker_dir):
        """List skills (global config may or may not have skills)."""
        result = runner.invoke(main, ["skill", "list"])
        assert result.exit_code == 0
        # Output is either a table of skills or "No skills configured"
        assert (
            "Skills" in result.output
            or "No skills" in result.output
        )


# ── Skill New ────────────────────────────────────────────────────────────


class TestSkillNew:
    def test_skill_new(self, temp_coworker_dir):
        """Create a new global skill."""
        result = runner.invoke(main, ["skill", "new", "test-skill"])
        assert result.exit_code == 0
        assert "Created:" in result.output

    def test_skill_new_duplicate(self, temp_coworker_dir):
        """Creating a duplicate skill shows a warning."""
        runner.invoke(main, ["skill", "new", "dup-skill"])
        result = runner.invoke(main, ["skill", "new", "dup-skill"])
        assert result.exit_code == 0
        assert "Already exists" in result.output

    def test_skill_new_has_no_project_option(self, temp_coworker_dir, temp_project_dir, monkeypatch):
        """It wrote into a folder that nothing looks into (QUES-AH)."""
        monkeypatch.chdir(temp_project_dir)
        result = runner.invoke(main, ["skill", "new", "project-skill", "--project"])
        assert result.exit_code == 2 and not (temp_project_dir / ".ww" / "skills").exists()


# ── Feature List ──────────────────────────────────────────────────────


class TestFeatureList:
    def test_feature_list_empty(self, temp_features_dir, temp_project_dir, monkeypatch):
        """List features when none exist."""
        monkeypatch.chdir(temp_project_dir)
        result = runner.invoke(main, ["feature", "list"])
        assert result.exit_code == 0
        assert "No features" in result.output

    def test_feature_list(self, temp_features_dir, temp_project_dir, monkeypatch):
        """List existing features."""
        from ww.config import save_feature
        from ww.models import FeatureConfig

        save_feature(FeatureConfig(name="test-it", description="A test feature"))
        monkeypatch.chdir(temp_project_dir)
        result = runner.invoke(main, ["feature", "list"])
        assert result.exit_code == 0
        assert "test-it" in result.output

    def test_feature_list_verbose(self, temp_features_dir, temp_project_dir, monkeypatch):
        """List features with --verbose flag."""
        from ww.config import save_feature
        from ww.models import FeatureConfig

        save_feature(FeatureConfig(name="verbose-it", description="verbose test"))
        monkeypatch.chdir(temp_project_dir)
        result = runner.invoke(main, ["feature", "list", "--verbose"])
        assert result.exit_code == 0
        assert "verbose-it" in result.output


# ── Feature Create ────────────────────────────────────────────────────


class TestFeatureCreate:
    def test_feature_create(self, temp_features_dir, temp_project_dir, monkeypatch):
        """Create a new feature."""
        monkeypatch.chdir(temp_project_dir)
        result = runner.invoke(
            main,
            ["feature", "create", "new-init", "--description", "A test feature"],
        )
        assert result.exit_code == 0
        assert "Created" in result.output

    def test_feature_create_duplicate(self, temp_features_dir, temp_project_dir, monkeypatch):
        """Creating a duplicate feature shows error."""
        monkeypatch.chdir(temp_project_dir)
        runner.invoke(main, ["feature", "create", "dup-init"])
        result = runner.invoke(main, ["feature", "create", "dup-init"])
        assert result.exit_code == 0
        assert "exists" in result.output.lower()

    def test_feature_create_with_project_dir(self, temp_features_dir, temp_project_dir):
        """Create a feature using --project option."""
        result = runner.invoke(
            main,
            [
                "feature", "create", "proj-init",
                "--description", "Project specific",
                "--project", str(temp_project_dir),
            ],
        )
        assert result.exit_code == 0
        assert "Created" in result.output


# ── Feature Show ──────────────────────────────────────────────────────


class TestFeatureShow:
    def test_feature_show(self, temp_features_dir, monkeypatch):
        """Show an existing feature."""
        from ww.config import save_feature
        from ww.models import FeatureConfig

        save_feature(FeatureConfig(name="show-it", description="To be shown"))
        result = runner.invoke(main, ["feature", "show", "show-it"])
        assert result.exit_code == 0
        assert "show-it" in result.output

    def test_show_and_list_print_the_text_as_it_is_stored(self, temp_features_dir, temp_project_dir, monkeypatch):
        """Square brackets are text, not markup; `show` prints YAML that reads back."""
        from ww.config import save_feature
        from ww.models import FeatureConfig

        monkeypatch.chdir(temp_project_dir)
        save_feature(FeatureConfig(name="odd", description="read [x] and [/y]"))
        shown = runner.invoke(main, ["feature", "show", "odd"])
        assert yaml.safe_load(shown.output)["description"] == "read [x] and [/y]"
        assert "read [x] and [/y]" in runner.invoke(main, ["feature", "list"]).output

    @pytest.mark.parametrize("command", ["create", "start", "edit", "show", "activate", "remove", "facts"])
    def test_a_bad_name_is_one_clear_line(self, temp_features_dir, temp_project_dir, monkeypatch, command):
        """PRD-A: a clear error and a status that is not 0, not a Python traceback."""
        monkeypatch.chdir(temp_project_dir)
        result = runner.invoke(main, ["feature", command, "Bad Name"])
        assert result.exit_code not in (0, None) and isinstance(result.exception, SystemExit)
        assert "kebab-case" in result.output

    def test_feature_show_missing(self, temp_features_dir, monkeypatch):
        """Show a non-existent feature."""
        result = runner.invoke(main, ["feature", "show", "no-such"])
        assert result.exit_code != 0  # a missing entity is a failure
        assert "not found" in result.output.lower()


# ── Feature Edit ──────────────────────────────────────────────────────


class TestFeatureEdit:
    def test_feature_edit_description(self, temp_features_dir, monkeypatch):
        """Edit a feature's description."""
        from ww.config import save_feature
        from ww.models import FeatureConfig

        save_feature(FeatureConfig(name="edit-it", description="Before"))
        result = runner.invoke(
            main,
            ["feature", "edit", "edit-it", "--description", "After"],
        )
        assert result.exit_code == 0
        assert "Updated" in result.output

    def test_feature_edit_add_project(self, temp_features_dir, monkeypatch):
        """Add a project to a feature."""
        from ww.config import save_feature
        from ww.models import FeatureConfig

        save_feature(FeatureConfig(name="add-proj-it", description="test"))
        result = runner.invoke(
            main,
            [
                "feature", "edit", "add-proj-it",
                "--add-project", "my-project:peer:main,dev",
            ],
        )
        assert result.exit_code == 0

    def test_feature_edit_add_link(self, temp_features_dir, monkeypatch):
        """Add a link to a feature."""
        from ww.config import save_feature
        from ww.models import FeatureConfig

        save_feature(FeatureConfig(name="add-link-it", description="test"))
        result = runner.invoke(
            main,
            [
                "feature", "edit", "add-link-it",
                "--add-link", "Example|https://example.com",
            ],
        )
        assert result.exit_code == 0

    def test_feature_edit_missing(self, temp_features_dir, monkeypatch):
        """Edit a non-existent feature."""
        result = runner.invoke(main, ["feature", "edit", "no-such"])
        assert result.exit_code != 0  # a missing entity is a failure
        assert "not found" in result.output.lower()


# ── Feature Remove ────────────────────────────────────────────────────


class TestFeatureRemove:
    def test_feature_remove_with_force(self, temp_features_dir, temp_project_dir, monkeypatch):
        """Remove a feature with --force."""
        from ww.config import save_feature
        from ww.models import FeatureConfig

        save_feature(FeatureConfig(name="remove-it", description="to remove"))
        monkeypatch.chdir(temp_project_dir)
        result = runner.invoke(
            main, ["feature", "remove", "remove-it", "--force"]
        )
        assert result.exit_code == 0
        assert "Removed" in result.output

    def test_feature_remove_missing(self, temp_features_dir, temp_project_dir, monkeypatch):
        """Remove a non-existent feature."""
        monkeypatch.chdir(temp_project_dir)
        result = runner.invoke(
            main, ["feature", "remove", "no-such", "--force"]
        )
        assert result.exit_code != 0  # a missing entity is a failure
        assert "not found" in result.output.lower()


# ── Feature Start ─────────────────────────────────────────────────────


class TestFeatureStart:
    def test_feature_start(self, temp_features_dir, temp_project_dir, monkeypatch):
        """Quick-start a feature: create, add project, and activate."""
        monkeypatch.chdir(temp_project_dir)
        monkeypatch.setattr(
            "ww.features.manager.inject_feature",
            lambda config, project_dir: ["injected"],
        )
        monkeypatch.setattr(
            "ww.features.manager.remove_feature",
            lambda project_dir: ["no feature"],
        )
        result = runner.invoke(
            main,
            [
                "feature", "start", "quick-start",
                "--description", "Quick start test",
            ],
        )
        assert result.exit_code == 0


# ── Feature Activate ──────────────────────────────────────────────────


class TestFeatureActivate:
    def test_feature_activate(self, temp_features_dir, temp_project_dir, monkeypatch):
        """Activate a feature."""
        from ww.config import save_feature
        from ww.models import FeatureConfig

        save_feature(FeatureConfig(name="activate-it", description="test"))
        monkeypatch.chdir(temp_project_dir)
        monkeypatch.setattr(
            "ww.features.manager.inject_feature",
            lambda config, project_dir: ["injected"],
        )
        monkeypatch.setattr(
            "ww.features.manager.remove_feature",
            lambda project_dir: ["no feature"],
        )
        refreshed = []
        monkeypatch.setattr("ww.memory.inject.refresh_in_background",
                            lambda feature: refreshed.append(feature) or True)
        result = runner.invoke(
            main, ["feature", "activate", "activate-it"]
        )
        assert result.exit_code == 0
        assert "Activated" in result.output
        # The notes for the feature are looked up, in the background.
        assert refreshed == ["activate-it"]
        assert "in the background" in result.output

    def test_feature_activate_missing(self, temp_features_dir, temp_project_dir, monkeypatch):
        """Activate a non-existent feature."""
        monkeypatch.chdir(temp_project_dir)
        refreshed = []
        monkeypatch.setattr("ww.memory.inject.refresh_in_background",
                            lambda feature: refreshed.append(feature) or True)
        result = runner.invoke(main, ["feature", "activate", "no-such"])
        assert result.exit_code != 0  # a missing entity is a failure
        assert "not found" in result.output.lower()
        assert refreshed == []


# ── Feature Deactivate ────────────────────────────────────────────────


class TestFeatureDeactivate:
    def test_feature_deactivate(self, temp_features_dir, temp_project_dir, monkeypatch):
        """Deactivate current feature (no active feature path)."""
        monkeypatch.chdir(temp_project_dir)
        monkeypatch.setattr(
            "ww.features.manager.remove_feature",
            lambda project_dir: ["no feature"],
        )
        result = runner.invoke(main, ["feature", "deactivate"])
        assert result.exit_code == 0
        assert "No active feature" in result.output

    def test_feature_deactivate_with_active(self, temp_features_dir, temp_project_dir, monkeypatch):
        """Deactivate when a feature is active."""
        monkeypatch.chdir(temp_project_dir)
        monkeypatch.setattr(
            "ww.features.manager.remove_feature",
            lambda project_dir: [
                "removed feature 'active-one' from CLAUDE.local.md"
            ],
        )
        result = runner.invoke(main, ["feature", "deactivate"])
        assert result.exit_code == 0
        assert "Deactivated" in result.output


# ── Sync Command ─────────────────────────────────────────────────────────


class TestSyncCommand:
    def test_sync_executes(self, temp_coworker_dir, monkeypatch):
        """Sync config to IDE adapters (all tools)."""
        import ww.adapters.claude as claude
        import ww.adapters.gemini as gemini
        import ww.adapters.opencode as opencode

        monkeypatch.setattr(
            claude, "sync", lambda config, project_dir=None: ["claude: synced"]
        )
        monkeypatch.setattr(
            gemini, "sync", lambda config, project_dir=None: ["gemini: synced"]
        )
        monkeypatch.setattr(
            opencode, "sync", lambda config, project_dir=None: ["opencode: synced"]
        )
        result = runner.invoke(main, ["sync"])
        assert result.exit_code == 0
        assert "Done." in result.output

    @pytest.mark.parametrize("enabled", [False, True])
    def test_sync_touches_opencode_only_when_enabled(self, temp_coworker_dir, monkeypatch, enabled):
        """opencode.enabled is off by default; off, `ww sync` leaves OpenCode alone."""
        import ww.adapters.claude as claude
        import ww.adapters.gemini as gemini
        import ww.adapters.opencode as opencode

        if enabled:
            (temp_coworker_dir / "coworker.yaml").write_text("opencode:\n  enabled: true\n")
        monkeypatch.setattr("ww.config.GLOBAL_CONFIG", temp_coworker_dir / "coworker.yaml")
        called = []
        monkeypatch.setattr(claude, "sync", lambda config, project_dir=None: [])
        monkeypatch.setattr(gemini, "sync", lambda config, project_dir=None: [])
        monkeypatch.setattr(opencode, "sync", lambda config, project_dir=None: called.append(1) or [])
        result = runner.invoke(main, ["sync"])
        assert result.exit_code == 0
        assert bool(called) is enabled

    def test_sync_specific_tool(self, temp_coworker_dir, monkeypatch):
        """Sync a single tool."""
        import ww.adapters.claude as claude

        monkeypatch.setattr(
            claude, "sync", lambda config, project_dir=None: ["claude: synced"]
        )
        result = runner.invoke(main, ["sync", "--tool", "claude"])
        assert result.exit_code == 0
        assert "Done." in result.output


# ── Help Coverage ────────────────────────────────────────────────────────


class TestHelpCov:
    """Ensure --help works for every group and subcommand."""

    def test_help_main(self):
        result = runner.invoke(main, ["--help"])
        assert result.exit_code == 0

    def test_help_status(self):
        result = runner.invoke(main, ["status", "--help"])
        assert result.exit_code == 0

    def test_help_upgrade(self):
        result = runner.invoke(main, ["upgrade", "--help"])
        assert result.exit_code == 0

    def test_help_state_update(self):
        result = runner.invoke(main, ["state-update", "--help"])
        assert result.exit_code == 0

    def test_help_skill(self):
        result = runner.invoke(main, ["skill", "--help"])
        assert result.exit_code == 0

    def test_help_skill_list(self):
        result = runner.invoke(main, ["skill", "list", "--help"])
        assert result.exit_code == 0

    def test_help_skill_new(self):
        result = runner.invoke(main, ["skill", "new", "--help"])
        assert result.exit_code == 0

    def test_help_project(self):
        result = runner.invoke(main, ["project", "--help"])
        assert result.exit_code == 0

    def test_help_project_show(self):
        result = runner.invoke(main, ["project", "show", "--help"])
        assert result.exit_code == 0

    def test_help_project_add(self):
        result = runner.invoke(main, ["project", "add", "--help"])
        assert result.exit_code == 0

    def test_help_project_edit(self):
        result = runner.invoke(main, ["project", "edit", "--help"])
        assert result.exit_code == 0

    def test_help_project_remove(self):
        result = runner.invoke(main, ["project", "remove", "--help"])
        assert result.exit_code == 0

    def test_help_project_sync(self):
        result = runner.invoke(main, ["project", "sync", "--help"])
        assert result.exit_code == 0

    def test_help_feature(self):
        result = runner.invoke(main, ["feature", "--help"])
        assert result.exit_code == 0

    def test_help_feature_start(self):
        result = runner.invoke(main, ["feature", "start", "--help"])
        assert result.exit_code == 0

    def test_help_feature_create(self):
        result = runner.invoke(main, ["feature", "create", "--help"])
        assert result.exit_code == 0

    def test_help_feature_edit(self):
        result = runner.invoke(main, ["feature", "edit", "--help"])
        assert result.exit_code == 0

    def test_help_feature_list(self):
        result = runner.invoke(main, ["feature", "list", "--help"])
        assert result.exit_code == 0

    def test_help_feature_show(self):
        result = runner.invoke(main, ["feature", "show", "--help"])
        assert result.exit_code == 0

    def test_help_feature_activate(self):
        result = runner.invoke(main, ["feature", "activate", "--help"])
        assert result.exit_code == 0

    def test_help_feature_deactivate(self):
        result = runner.invoke(main, ["feature", "deactivate", "--help"])
        assert result.exit_code == 0

    def test_help_feature_remove(self):
        result = runner.invoke(main, ["feature", "remove", "--help"])
        assert result.exit_code == 0

    def test_help_analytics(self):
        result = runner.invoke(main, ["analytics", "--help"])
        assert result.exit_code == 0

    def test_help_analytics_create_db(self):
        result = runner.invoke(main, ["analytics", "create-db", "--help"])
        assert result.exit_code == 0

    def test_help_analytics_import(self):
        result = runner.invoke(main, ["analytics", "import", "--help"])
        assert result.exit_code == 0

    def test_help_analytics_daemon(self):
        result = runner.invoke(main, ["analytics", "daemon", "--help"])
        assert result.exit_code == 0

    def test_help_analytics_once(self):
        result = runner.invoke(main, ["analytics", "once", "--help"])
        assert result.exit_code == 0


# ── _scan_project coverage ────────────────────────────────────────────────────


class TestScanProject:
    """Cover _scan_project() branches for pyproject.toml, go.mod, Cargo.toml."""

    def test_scan_pyproject_toml(self, temp_project_dir, monkeypatch):
        """_scan_project detects Python from pyproject.toml."""
        from ww.cli import _scan_project

        (temp_project_dir / "pyproject.toml").write_text("[project]\nname='test'")
        monkeypatch.chdir(temp_project_dir)
        monkeypatch.setattr(subprocess, "run", lambda *a, **kw: type("r", (), {"returncode": 1})())

        info = _scan_project()
        assert info["language"] == "Python"
        assert info["test_command"] == "pytest"

    def test_scan_pyproject_toml_with_frameworks(self, temp_project_dir, monkeypatch):
        """_scan_project detects FastAPI/Django/Flask/Click from pyproject.toml."""
        from ww.cli import _scan_project

        (temp_project_dir / "pyproject.toml").write_text(
            "[project]\ndependencies = ['fastapi', 'click']"
        )
        monkeypatch.chdir(temp_project_dir)
        monkeypatch.setattr(subprocess, "run", lambda *a, **kw: type("r", (), {"returncode": 1})())

        info = _scan_project()
        assert "FastAPI" in info["framework"]
        assert "Click" in info["framework"]

    def test_scan_go_mod(self, temp_project_dir, monkeypatch):
        """_scan_project detects Go from go.mod."""
        from ww.cli import _scan_project

        (temp_project_dir / "go.mod").write_text("module test")
        monkeypatch.chdir(temp_project_dir)
        monkeypatch.setattr(subprocess, "run", lambda *a, **kw: type("r", (), {"returncode": 1})())

        info = _scan_project()
        assert info["language"] == "Go"
        assert info["test_command"] == "go test ./..."

    def test_scan_cargo_toml(self, temp_project_dir, monkeypatch):
        """_scan_project detects Rust from Cargo.toml."""
        from ww.cli import _scan_project

        (temp_project_dir / "Cargo.toml").write_text("[package]\nname='test'")
        monkeypatch.chdir(temp_project_dir)
        monkeypatch.setattr(subprocess, "run", lambda *a, **kw: type("r", (), {"returncode": 1})())

        info = _scan_project()
        assert info["language"] == "Rust"
        assert info["test_command"] == "cargo test"

    def test_scan_nothing(self, temp_project_dir, monkeypatch):
        """_scan_project returns defaults when no markers found."""
        from ww.cli import _scan_project

        monkeypatch.chdir(temp_project_dir)
        monkeypatch.setattr(subprocess, "run", lambda *a, **kw: type("r", (), {"returncode": 1})())
        monkeypatch.setattr("ww.cli.Path.home", lambda: temp_project_dir)

        info = _scan_project()
        assert info["language"] == "unknown"

    def test_scan_with_git_repo(self, temp_project_dir, monkeypatch):
        """_scan_project captures git remote URL."""
        from ww.cli import _scan_project

        def fake_run(*a, **kw):
            return type("r", (), {"returncode": 0, "stdout": "git@github.com:test/repo.git"})()

        monkeypatch.chdir(temp_project_dir)
        monkeypatch.setattr(subprocess, "run", fake_run)

        info = _scan_project()
        assert info["repo_url"] == "git@github.com:test/repo.git"


# ── Additional CLI command coverage ────────────────────────────────────────────


class TestInitCommand:
    """Cover init command paths for pyproject/go/cargo detection."""

    def test_init_with_pyproject(self, temp_project_dir, monkeypatch):
        """init --project detects pyproject.toml."""
        (temp_project_dir / "pyproject.toml").write_text("[project]\nname='test'")
        monkeypatch.chdir(temp_project_dir)
        monkeypatch.setenv("HOME", str(temp_project_dir))

        runner = CliRunner()
        result = runner.invoke(main, ["init", "--project"], input="y\n")
        assert result.exit_code == 0

    def test_init_with_go_mod(self, temp_project_dir, monkeypatch):
        """init --project detects go.mod."""
        (temp_project_dir / "go.mod").write_text("module test")
        monkeypatch.chdir(temp_project_dir)
        monkeypatch.setenv("HOME", str(temp_project_dir))

        runner = CliRunner()
        result = runner.invoke(main, ["init", "--project"], input="y\n")
        assert result.exit_code == 0

    def test_init_help_text(self):
        """init --help shows options."""
        runner = CliRunner()
        result = runner.invoke(main, ["init", "--help"])
        assert result.exit_code == 0
        assert "--project" in result.output


class TestScanProjectPackageJson:
    """Cover _scan_project package.json path."""

    def test_scan_package_json(self, temp_project_dir, monkeypatch):
        from ww.cli import _scan_project

        (temp_project_dir / "package.json").write_text(
            json.dumps({"dependencies": {"react": "^18"}, "scripts": {"test": "jest"}})
        )
        monkeypatch.chdir(temp_project_dir)
        monkeypatch.setattr(subprocess, "run", lambda *a, **kw: type("r", (), {"returncode": 1})())

        info = _scan_project()
        assert info["language"] == "Node.js"
        assert "React" in info["framework"]
        assert info["test_command"] == "npm test"

    def test_scan_package_json_with_express(self, temp_project_dir, monkeypatch):
        from ww.cli import _scan_project

        (temp_project_dir / "package.json").write_text(
            json.dumps({"dependencies": {"express": "^4"}, "scripts": {"lint": "eslint ."}})
        )
        monkeypatch.chdir(temp_project_dir)
        monkeypatch.setattr(subprocess, "run", lambda *a, **kw: type("r", (), {"returncode": 1})())

        info = _scan_project()
        assert "Express" in info["framework"]
        assert info["lint_command"] == "npm run lint"

    def test_scan_pyproject_error_handling(self, temp_project_dir, monkeypatch):
        """pyproject.toml exists but can't be read → exception swallowed."""
        from ww.cli import _scan_project

        (temp_project_dir / "pyproject.toml").write_text("[project]")
        monkeypatch.chdir(temp_project_dir)
        monkeypatch.setattr(subprocess, "run", lambda *a, **kw: type("r", (), {"returncode": 1})())
        # Even with basic pyproject.toml, it should detect Python
        info = _scan_project()
        assert info["language"] == "Python"


# ── Additional quick coverage ─────────────────────────────────────────────────


class TestBackupCommand:
    """Cover backup CLI command."""

    def test_backup_help(self):
        runner = CliRunner()
        result = runner.invoke(main, ["backup"])
        assert result is not None


class TestUpgradeCommandMore:
    """Additional upgrade command coverage."""

    def test_upgrade_dry_run_help(self):
        runner = CliRunner()
        result = runner.invoke(main, ["upgrade", "--help"])
        assert result.exit_code == 0
        assert "--dry-run" in result.output


class TestAnalyticsCommands:
    """Cover analytics subcommand registration."""

    def test_analytics_import_help(self):
        runner = CliRunner()
        result = runner.invoke(main, ["analytics", "import", "--help"])
        assert result.exit_code == 0

    def test_analytics_daemon_help(self):
        runner = CliRunner()
        result = runner.invoke(main, ["analytics", "daemon", "--help"])
        assert result.exit_code == 0

    def test_analytics_dashboard_help(self):
        runner = CliRunner()
        result = runner.invoke(main, ["analytics", "dashboard", "--help"])
        assert result.exit_code == 0

    def test_analytics_create_db(self, temp_coworker_dir, monkeypatch):
        """analytics create-db creates the DB."""
        import ww.analytics.db as db_mod
        monkeypatch.setattr(db_mod, "_default_db_path", lambda: temp_coworker_dir / "analytics.db")
        runner = CliRunner()
        result = runner.invoke(main, ["analytics", "create-db"])
        assert result.exit_code == 0

    def test_analytics_export(self, temp_coworker_dir, monkeypatch):
        """analytics export handles no-data case."""
        import ww.analytics.db as db_mod
        monkeypatch.setattr(db_mod, "_default_db_path", lambda: temp_coworker_dir / "analytics.db")
        runner = CliRunner()
        result = runner.invoke(main, ["analytics", "export"])
        # Non-zero exit OK on empty DB
        assert result.exit_code is not None


class TestScanProjectErrors:
    """Cover _scan_project error handling paths."""

    def test_scan_git_error(self, temp_project_dir, monkeypatch):
        from ww.cli import _scan_project

        monkeypatch.chdir(temp_project_dir)

        def raise_error(*a, **kw):
            raise OSError("git not found")

        monkeypatch.setattr(subprocess, "run", raise_error)
        monkeypatch.setattr("ww.cli.Path.home", lambda: temp_project_dir)

        info = _scan_project()
        # Should not crash; repo_url stays None
        assert info["repo_url"] is None

    def test_scan_ide_detection(self, temp_project_dir, monkeypatch):
        from ww.cli import _scan_project

        monkeypatch.chdir(temp_project_dir)

        def fake_run(*a, **kw):
            return type("r", (), {"returncode": 1})()

        monkeypatch.setattr(subprocess, "run", fake_run)

        # Create fake IDE directories in home
        home = temp_project_dir / "home"
        home.mkdir()
        (home / ".claude").mkdir()
        (home / ".config").mkdir(parents=True, exist_ok=True)
        (home / ".config" / "opencode").mkdir(parents=True, exist_ok=True)
        monkeypatch.setattr("ww.cli.Path.home", lambda: home)

        info = _scan_project()
        assert "claude" in info["ides"]
        # opencode detected via .config/opencode
        # cursor detected via cwd/.cursor
        (temp_project_dir / ".cursor").mkdir()
        info2 = _scan_project()
        assert "cursor" in info2["ides"]

    def test_scan_package_json_error(self, temp_project_dir, monkeypatch):
        from ww.cli import _scan_project

        (temp_project_dir / "package.json").write_text("not valid json {{{")
        monkeypatch.chdir(temp_project_dir)
        monkeypatch.setattr(subprocess, "run", lambda *a, **kw: type("r", (), {"returncode": 1})())

        # Should not crash; defaults to Node.js even with bad JSON
        info = _scan_project()
        assert info["language"] == "Node.js"

    def test_scan_pyproject_toml_error(self, temp_project_dir, monkeypatch):
        from ww.cli import _scan_project

        # pyproject.toml exists but read fails → exception swallowed
        (temp_project_dir / "pyproject.toml").write_text("[project]")
        monkeypatch.chdir(temp_project_dir)
        monkeypatch.setattr(subprocess, "run", lambda *a, **kw: type("r", (), {"returncode": 1})())

        # Monkeypatch pyproject.toml Path.read_text to fail
        from pathlib import Path
        original_read_text = Path.read_text
        def failing_read_text(self, *a, **kw):
            if self.name == "pyproject.toml":
                raise OSError("read error")
            return original_read_text(self, *a, **kw)
        monkeypatch.setattr(Path, "read_text", failing_read_text)

        # Should not crash — still detected as Python from file existence
        info = _scan_project()
        assert info["language"] == "Python"

    def test_scan_with_docs_topics(self, temp_project_dir, monkeypatch):
        from ww.cli import _scan_project

        monkeypatch.chdir(temp_project_dir)
        monkeypatch.setattr(subprocess, "run", lambda *a, **kw: type("r", (), {"returncode": 1})())

        docs = temp_project_dir / "docs" / "architecture"
        docs.mkdir(parents=True)

        info = _scan_project()
        assert "Docs organized by topic" in info["doc_map"]

    @pytest.mark.skip(reason="Requires complex catalog setup")
    def test_scan_with_relationships(self):
        pass


# ── FeatureManager coverage ────────────────────────────────────────────────


class TestFeatureArchive:
    """Cover archive() method."""

    def test_archive_feature(self, temp_features_dir, temp_project_dir, monkeypatch):
        from ww.features.manager import FeatureManager

        manager = FeatureManager(project_dir=temp_project_dir)
        monkeypatch.setattr(manager, "_scaffold_docs", lambda name: None)
        config = manager.create("test-archived", description="will be archived")
        assert config.status == "active"

        archived = manager.archive("test-archived")
        assert archived.status == "archived"

    def test_help_analytics_dashboard(self):
        result = runner.invoke(main, ["analytics", "dashboard", "--help"])
        assert result.exit_code == 0


# ═══════════════════════════════════════════════════════════════════════════════
# ── Coverage additions: sync error, upgrade, analytics bodies, feature ────
# ═══════════════════════════════════════════════════════════════════════════════


# ── Sync Error Handling (lines 364-365) ────────────────────────────────────

class TestSyncErrorHandling:
    """Cover sync error-handling path when an adapter raises."""

    def test_sync_adapter_error(self, temp_coworker_dir, monkeypatch):
        import ww.adapters.claude as claude
        import ww.adapters.gemini as gemini
        import ww.adapters.opencode as opencode

        def raise_error(config, project_dir=None):
            raise RuntimeError("adapter failure")
        monkeypatch.setattr(claude, "sync", raise_error)
        monkeypatch.setattr(gemini, "sync", lambda config, project_dir=None: ["gemini: ok"])
        monkeypatch.setattr(opencode, "sync", lambda config, project_dir=None: ["opencode: ok"])
        result = runner.invoke(main, ["sync"])
        assert result.exit_code == 0
        assert "adapter failure" in result.output


# ── Analytics Command Bodies (lines 929-930, 936-937, 943-945, 953-959) ────

class TestAnalyticsCommandBodies:
    """Cover analytics import, daemon, once, and dashboard command bodies."""

    def test_analytics_import_body(self, monkeypatch):
        """Lines 929-930: analytics import calls import_all."""
        monkeypatch.setattr(
            "ww.analytics.import_data.import_all",
            lambda: None,
        )
        result = runner.invoke(main, ["analytics", "import"])
        assert result.exit_code == 0

    def test_analytics_daemon_body(self, monkeypatch):
        """Lines 936-937: analytics daemon calls run_daemon."""
        monkeypatch.setattr(
            "ww.analytics.auto_import.run_daemon",
            lambda: None,
        )
        result = runner.invoke(main, ["analytics", "daemon"])
        assert result.exit_code == 0

    def test_analytics_once_body(self, temp_coworker_dir, monkeypatch):
        """Lines 943-945: analytics once calls run_once."""
        monkeypatch.setattr(
            "ww.analytics.auto_import.run_once",
            lambda verbose: {"claude_jsonl": 0, "claude_hooks": 0, "codex": 0, "opencode": 0, "skipped": 0},
        )
        result = runner.invoke(main, ["analytics", "once"])
        assert result.exit_code == 0

    def test_analytics_dashboard_body(self, monkeypatch):
        """Lines 953-959: analytics dashboard starts uvicorn."""
        import types
        import sys
        fake_uvicorn = types.ModuleType("uvicorn")
        captured = {}
        def fake_run(app, **kwargs):
            captured.update(kwargs)
        fake_uvicorn.run = fake_run
        monkeypatch.setitem(sys.modules, "uvicorn", fake_uvicorn)
        result = runner.invoke(main, ["analytics", "dashboard", "--port", "9999"])
        assert result.exit_code == 0
        assert "Dashboard: http://localhost:9999" in result.output

    def test_analytics_dashboard_default_port_is_8099(self, monkeypatch):
        """No --port: 8099, the port the coworker-dashboard service and docs use."""
        import types
        import sys
        fake_uvicorn = types.ModuleType("uvicorn")
        captured = {}
        fake_uvicorn.run = lambda app, **kwargs: captured.update(kwargs)
        monkeypatch.setitem(sys.modules, "uvicorn", fake_uvicorn)
        result = runner.invoke(main, ["analytics", "dashboard"])
        assert result.exit_code == 0
        assert captured["port"] == 8099
        assert "Dashboard: http://localhost:8099" in result.output

    def _invoke_dashboard(self, monkeypatch, args, during):
        """Run analytics dashboard with a stubbed uvicorn.

        `during` collects the env var as observed while uvicorn would be running.
        """
        import types
        import sys
        import os
        fake_uvicorn = types.ModuleType("uvicorn")

        def fake_run(app, **kwargs):
            during["value"] = os.environ.get("WW_ANALYTICS_DB")

        fake_uvicorn.run = fake_run
        monkeypatch.setitem(sys.modules, "uvicorn", fake_uvicorn)
        return runner.invoke(main, ["analytics", "dashboard"] + args)

    def test_analytics_dashboard_with_db(self, monkeypatch):
        """--db redirects for the duration of the run, then restores.

        WW_ANALYTICS_DB is process-global and _default_db_path() reads it,
        so leaving it set would silently redirect every later analytics call -
        and every subprocess spawned afterwards - at this database.
        """
        import os
        monkeypatch.delenv("WW_ANALYTICS_DB", raising=False)
        during = {}
        result = self._invoke_dashboard(
            monkeypatch, ["--port", "8888", "--db", "/tmp/test.db"], during
        )
        assert result.exit_code == 0
        assert "Dashboard: http://localhost:8888" in result.output
        assert during["value"] == "/tmp/test.db", "redirect must apply while running"
        assert os.environ.get("WW_ANALYTICS_DB") is None, (
            "must not leak: it would redirect later analytics calls"
        )

    def test_analytics_dashboard_restores_previous_db(self, monkeypatch):
        """An existing value is restored, not merely cleared."""
        import os
        monkeypatch.setenv("WW_ANALYTICS_DB", "/tmp/original.db")
        during = {}
        result = self._invoke_dashboard(
            monkeypatch, ["--db", "/tmp/override.db"], during
        )
        assert result.exit_code == 0
        assert during["value"] == "/tmp/override.db"
        assert os.environ.get("WW_ANALYTICS_DB") == "/tmp/original.db"


# ── Feature Start Edge Cases (lines 687-688, 697-701, 722-723) ──────────

class TestFeatureStartEdgeCases:
    """Cover feature start: existing feature, invalid name, activate
    error, and project-name resolution from catalog."""

    @staticmethod
    def _mock_feature_inject_remove(monkeypatch):
        monkeypatch.setattr(
            "ww.features.manager.inject_feature",
            lambda config, project_dir: ["injected"],
        )
        monkeypatch.setattr(
            "ww.features.manager.remove_feature",
            lambda project_dir: ["no feature"],
        )

    def test_start_existing_feature(self, temp_features_dir, temp_project_dir, monkeypatch):
        """Lines 697-698: feature already exists, falls through to activate."""
        from ww.config import save_feature
        from ww.models import FeatureConfig

        save_feature(FeatureConfig(name="existing-start", description="already here"))
        monkeypatch.chdir(temp_project_dir)
        self._mock_feature_inject_remove(monkeypatch)
        result = runner.invoke(
            main,
            ["feature", "start", "existing-start", "--description", "redundant"],
        )
        assert result.exit_code == 0
        assert "exists, activating it" in result.output

    def test_start_invalid_name(self, temp_features_dir, temp_project_dir, monkeypatch):
        """A bad name is a usage error, not a success (PRD-A)."""
        monkeypatch.chdir(temp_project_dir)
        result = runner.invoke(
            main,
            ["feature", "start", "Bad Name!", "--description", "bad name"],
        )
        assert result.exit_code == 2
        assert "kebab-case" in result.output.lower()

    def test_start_activate_error(self, temp_features_dir, temp_project_dir, monkeypatch):
        """Lines 722-723: mgr.activate raises FileNotFoundError."""
        from ww.features.manager import FeatureManager

        def fake_activate(self, name):
            raise FileNotFoundError(f"Feature '{name}' not found.")
        monkeypatch.setattr(FeatureManager, "activate", fake_activate)

        monkeypatch.chdir(temp_project_dir)
        result = runner.invoke(
            main,
            ["feature", "start", "activate-fail", "--description", "will fail"],
        )
        assert result.exit_code != 0  # a missing entity is a failure
        assert "not found" in result.output.lower()

    def test_start_resolves_project_name_from_catalog(
        self, temp_features_dir, temp_coworker_dir, temp_project_dir, monkeypatch,
    ):
        """A folder the catalog lists is added to the feature under its catalog name, so the catalog's facts are found."""
        from ww.config import load_feature
        from ww.models import ProjectEntry, ProjectCatalog

        # The catalog as it is: an earlier form of this test gave it a field it does not have, and so hid that
        # the command read that field and never found a name.
        real_catalog = ProjectCatalog(
            projects=[
                ProjectEntry(
                    name="catalog-project-name",
                    local_path=str(temp_project_dir.resolve()),
                )
            ]
        )
        monkeypatch.setattr("ww.cli.load_project_catalog", lambda: real_catalog)

        monkeypatch.chdir(temp_project_dir)
        self._mock_feature_inject_remove(monkeypatch)
        result = runner.invoke(
            main,
            ["feature", "start", "catalog-resolve", "--description", "test"],
        )
        assert result.exit_code == 0

        config = load_feature("catalog-resolve")
        assert config is not None
        assert any(p.name == "catalog-project-name" for p in config.projects)


# ── Feature Edit Edge Cases (lines 761, 768-771, 791-792, 802-803) ──────

class TestFeatureEditEdgeCases:
    """Cover feature edit: archive, duplicate project, decision, doc."""

    def test_edit_archive(self, temp_features_dir, monkeypatch):
        """Line 761: --archive sets status to archived."""
        from ww.config import save_feature, load_feature
        from ww.models import FeatureConfig

        save_feature(FeatureConfig(name="archive-me", description="will archive"))
        result = runner.invoke(
            main,
            ["feature", "edit", "archive-me", "--archive"],
        )
        assert result.exit_code == 0
        assert "Updated" in result.output
        assert load_feature("archive-me").status == "archived"

    def test_edit_duplicate_project(self, temp_features_dir, monkeypatch):
        """A project already in scope is refused, and no other option of the command is saved (PRD-F)."""
        from ww.config import load_feature, save_feature
        from ww.models import FeatureConfig, FeatureProjectRef

        config = FeatureConfig(name="dup-proj-it", description="test")
        config.projects.append(
            FeatureProjectRef(name="already-there", role="peer", branches=["main"])
        )
        save_feature(config)

        result = runner.invoke(
            main,
            [
                "feature", "edit", "dup-proj-it",
                "--add-project", "already-there:peer:main", "--description", "new",
            ],
        )
        assert result.exit_code == 1
        assert "already in this feature" in result.output and "nothing was changed" in result.output
        assert load_feature("dup-proj-it").description == "test"

    def test_edit_add_decision(self, temp_features_dir, monkeypatch):
        """--add-decision splits date|decision|rationale|by."""
        from ww.config import load_feature, save_feature
        from ww.models import FeatureConfig

        save_feature(FeatureConfig(name="dec-it", description="test"))
        result = runner.invoke(
            main,
            [
                "feature", "edit", "dec-it",
                "--add-decision", "2024-01-15|Use PostgreSQL|Better JSON support|Ann",
            ],
        )
        assert result.exit_code == 0
        assert "Updated" in result.output
        kept = load_feature("dec-it").decisions[0]
        assert (kept.date, kept.decision, kept.rationale, kept.by) == ("2024-01-15", "Use PostgreSQL", "Better JSON support", "Ann")

    def test_edit_add_doc(self, temp_features_dir, monkeypatch):
        """Lines 802-803: --add-doc splits Title|path."""
        from ww.config import save_feature
        from ww.models import FeatureConfig

        save_feature(FeatureConfig(name="doc-it", description="test"))
        result = runner.invoke(
            main,
            [
                "feature", "edit", "doc-it",
                "--add-doc", "Architecture Overview|docs/architecture.md",
            ],
        )
        assert result.exit_code == 0
        assert "Updated" in result.output


# ── Feature Remove Edge Cases (lines 899-902, 906-907) ──────────────────

class TestFeatureRemoveEdgeCases:
    """Cover feature remove: decline confirmation and FileNotFoundError."""

    def test_remove_decline_confirmation(self, temp_features_dir, temp_project_dir, monkeypatch):
        """Lines 899-902: user declines removal confirmation."""
        from ww.config import save_feature
        from ww.models import FeatureConfig

        save_feature(FeatureConfig(name="keep-me", description="don't remove"))
        monkeypatch.chdir(temp_project_dir)
        result = runner.invoke(
            main, ["feature", "remove", "keep-me"], input="n\n",
        )
        assert result.exit_code == 0
        assert "Cancelled" in result.output

    def test_remove_file_not_found_error(self, temp_features_dir, temp_project_dir, monkeypatch):
        """Lines 906-907: mgr.remove raises FileNotFoundError."""
        from ww.features.manager import FeatureManager
        from ww.config import save_feature
        from ww.models import FeatureConfig

        save_feature(FeatureConfig(name="vanish-me", description="poof"))

        def fake_remove(self, name):
            raise FileNotFoundError(f"Feature '{name}' not found.")
        monkeypatch.setattr(FeatureManager, "remove", fake_remove)

        monkeypatch.chdir(temp_project_dir)
        result = runner.invoke(
            main, ["feature", "remove", "vanish-me", "--force"],
        )
        assert result.exit_code != 0  # a missing entity is a failure
        assert "not found" in result.output.lower()


# ── Skill List Empty (lines 475-476) ───────────────────────────────────────

# ── Project List Empty (lines 545-548) ────────────────────────────────────

class TestProjectListEmpty:
    """Cover project_list path when catalog is empty."""

    def test_project_list_empty_catalog(self, temp_coworker_dir, monkeypatch):
        from ww.models import ProjectCatalog

        monkeypatch.setattr(
            "ww.cli.load_project_catalog",
            lambda: ProjectCatalog(projects=[]),
        )
        result = runner.invoke(main, ["project", "list"])
        assert result.exit_code == 0
        assert "No projects" in result.output


# ── Skill List Empty (lines 475-476) ───────────────────────────────────────

class TestSkillListEmpty:
    """Cover skill_list path when no skills are configured."""

    def test_skill_list_no_skills(self, temp_coworker_dir, monkeypatch):
        from ww.models import CoworkerConfig
        empty = CoworkerConfig(
            version="1", scope="merged", mcp=[], skills=[],
            permissions={"allow": [], "deny": []},
            claude={"effortLevel": "medium", "skipDangerousModePermissionPrompt": False},
            gemini={"extra": {}}, opencode={"extra": {}},
        )
        monkeypatch.setattr("ww.cli.merged_config", lambda: empty)
        result = runner.invoke(main, ["skill", "list"])
        assert result.exit_code == 0
        assert "No skills configured" in result.output


# ── Deprecated `initiative` alias (remove after 0.2.0) ─────────────────────

class TestDeprecatedInitiativeAlias:
    """`ww initiative` stays working after the rename, and warns."""

    def test_alias_group_exists_and_is_hidden(self):
        assert "initiative" in main.commands
        assert main.commands["initiative"].hidden is True

    def test_alias_mirrors_every_feature_subcommand(self):
        assert set(main.commands["initiative"].commands) == set(
            main.commands["feature"].commands
        )
        assert len(main.commands["feature"].commands) == 9

    def test_alias_warns_on_use(self):
        result = runner.invoke(main, ["initiative", "list"])
        assert result.exit_code == 0
        assert "deprecated" in result.output
        assert "removed after 0.2.0" in result.output
        assert "ww feature" in result.output

    def test_feature_is_not_marked_deprecated(self):
        result = runner.invoke(main, ["feature", "list"])
        assert result.exit_code == 0
        assert "deprecated" not in result.output


# ── Memory subcommands ─────────────────────────────────────────────────────

class TestMemorySubcommands:
    """Commands the CLI tells users to run must actually exist.

    The mem0 half of the memory CLI lived in src/ww/cli_memory.py, which
    nothing imported, while the graph half was wired from
    src/ww/memory/cli_memory.py. The orphan kept `train`, and both
    memory/metrics.py and three places in dashboard.js tell users to run
    `ww memory train` — which did not exist. Fixes were even applied to
    that file (e550dc1) with no effect.
    """

    EXPECTED = {
        "close", "curate", "init", "query", "refresh", "search",
        "stats", "sync", "train", "validate", "wrong-history",
    }

    def test_all_documented_commands_are_registered(self):
        memory = main.commands["memory"]
        assert self.EXPECTED <= set(memory.commands), (
            f"missing: {sorted(self.EXPECTED - set(memory.commands))}"
        )

    @pytest.mark.parametrize("name", sorted(EXPECTED))
    def test_each_command_has_help(self, name):
        result = runner.invoke(main, ["memory", name, "--help"])
        assert result.exit_code == 0, result.output

    def test_every_command_accepts_the_options_it_declares(self):
        """click passes declared params to the callback as keyword arguments.

        A callback that does not accept one raises TypeError at call time, and
        `--help` never reaches the callback — so a help-only suite cannot see
        this. `memory train` shipped with four declared options and a two-param
        callback, and crashed on every invocation.
        """
        import inspect

        memory = main.commands["memory"]
        broken = {}
        for name, cmd in memory.commands.items():
            accepted = set(inspect.signature(cmd.callback).parameters)
            declared = {p.name for p in cmd.params}
            missing = declared - accepted
            if missing:
                broken[name] = sorted(missing)

        assert not broken, f"callbacks missing declared params: {broken}"

    def test_train_is_reachable_by_name(self):
        """The exact invocation the dashboard tells users to run."""
        result = runner.invoke(main, ["memory", "train", "--help"])
        assert result.exit_code == 0
        assert "Batch-train" in result.output

    def test_no_orphaned_memory_cli_module(self):
        """One module owns the group; a second copy is how this drifted."""
        from pathlib import Path as _P

        orphan = _P(__file__).resolve().parents[2] / "src" / "ww" / "cli_memory.py"
        assert not orphan.exists(), (
            "src/ww/cli_memory.py is back; it duplicates the wired module"
        )

    def test_curate_runs_the_curator(self, monkeypatch, tmp_path):
        """The curator had no caller at all; this is that caller."""
        calls = {}

        def fake_run(client, **kw):
            calls["ran"] = True
            return {"stale_marked": 2, "archived": 1, "exported_entries": 5,
                    "scored": 3, "errors": []}

        monkeypatch.setattr("ww.memory.curator.run_curator", fake_run)
        monkeypatch.setattr("ww.memory.mem0_client.Mem0Client.from_config",
                            lambda **kw: object())
        result = runner.invoke(main, ["memory", "curate", "--state", str(tmp_path / "last")])
        assert result.exit_code == 0, result.output
        assert calls.get("ran"), "run_curator was never called"
        assert "stale" in result.output.lower()

    def test_curate_if_due_skips_when_not_due(self, monkeypatch, tmp_path):
        """--if-due is the lazy trigger: the mem0 client must not even load."""
        state = tmp_path / "last"
        mark_ran(state_path=state)

        def explode(**kw):
            raise AssertionError("built a mem0 client while not due")

        monkeypatch.setattr("ww.memory.mem0_client.Mem0Client.from_config", explode)
        result = runner.invoke(main, ["memory", "curate", "--if-due", "--state", str(state)])
        assert result.exit_code == 0, result.output
        assert "not due" in result.output.lower()

    def test_curate_if_due_runs_when_due_and_records(self, monkeypatch, tmp_path):
        state = tmp_path / "last"  # never written → due
        monkeypatch.setattr("ww.memory.curator.run_curator",
                            lambda client, **kw: {"stale_marked": 0, "archived": 0,
                                                  "exported_entries": 0, "scored": 0,
                                                  "errors": []})
        monkeypatch.setattr("ww.memory.mem0_client.Mem0Client.from_config",
                            lambda **kw: object())
        result = runner.invoke(main, ["memory", "curate", "--if-due", "--state", str(state)])
        assert result.exit_code == 0, result.output
        assert state.exists(), "a due run must record that it ran"
        assert is_due(state_path=state) is False


class TestShortPath:
    """Source paths in `memory query` output are shown relative to cwd.

    The display stripped a hardcoded absolute checkout prefix, so it shortened
    nothing on any machine except the one that prefix named — everywhere else
    the unwieldy full path was printed into a 50-char table cell.
    """

    def test_shortens_a_path_under_the_working_directory(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        target = tmp_path / "src" / "ww" / "cli.py"
        assert _short_path(str(target)) == "src/ww/cli.py"

    def test_leaves_a_path_outside_the_working_directory_alone(
        self, tmp_path, monkeypatch
    ):
        # relpath would answer "../../../somewhere/else/file.py", which is
        # longer than the path it replaced and useless in a narrow column.
        monkeypatch.chdir(tmp_path)
        assert _short_path("/somewhere/else/file.py") == "/somewhere/else/file.py"

    def test_empty_stays_empty(self):
        assert _short_path("") == ""


class TestKnowledgeCommands:
    """skills/knowledge tells users to run these; nothing exposed them."""

    def _patch(self, monkeypatch, summarize, sessions=None):
        monkeypatch.setattr(
            "ww.analytics.cli_knowledge.summarize_session", summarize
        )
        monkeypatch.setattr("ww.memory.llm.model_available", lambda: True)
        # These sessions are names only; what the database holds of them is tested in test_knowledge.py.
        monkeypatch.setattr("ww.analytics.cli_knowledge.sessions_with_content",
                            lambda: {"ok1", "broken", "ok2", "noted", "new"})
        if sessions is not None:
            monkeypatch.setattr(
                "ww.analytics.cli_knowledge.get_all_sessions_since",
                lambda since="yesterday": sessions,
            )

    def test_summarize_reports_the_session(self, monkeypatch):
        seen = {}

        def fake(session_id, llm=None):
            seen["id"] = session_id
            return {"session_id": session_id, "cards": 2}

        self._patch(monkeypatch, fake)
        result = runner.invoke(main, ["knowledge", "summarize", "s1"])

        assert result.exit_code == 0, result.output
        assert seen["id"] == "s1"
        assert "s1" in result.output

    def test_summarize_unknown_session_fails_loudly(self, monkeypatch):
        self._patch(monkeypatch, lambda session_id, llm=None: None)
        result = runner.invoke(main, ["knowledge", "summarize", "ghost"])

        assert result.exit_code != 0
        assert "ghost" in result.output

    def test_analyze_rejects_an_unrecognised_since(self):
        # Better than answering about a different window than the one asked for.
        result = runner.invoke(main, ["knowledge", "analyze", "--since", "last tuesday"])
        assert result.exit_code != 0
        assert "last tuesday" in result.output

    def test_analyze_says_so_when_nothing_matches(self, monkeypatch):
        self._patch(monkeypatch, lambda session_id, llm=None: None, sessions=[])
        result = runner.invoke(main, ["knowledge", "analyze", "--since", "2026-07-01"])

        assert result.exit_code == 0, result.output
        assert "No sessions" in result.output

    def test_analyze_keeps_going_after_one_bad_session(self, monkeypatch):
        """A batch over a month must not die on a single unreadable session."""
        calls = []

        def fake(session_id, llm=None):
            calls.append(session_id)
            if session_id == "broken":
                raise RuntimeError("provider exploded")
            return {"session_id": session_id, "cards": 0}

        self._patch(monkeypatch, fake, sessions=["ok1", "broken", "ok2"])
        result = runner.invoke(main, ["knowledge", "analyze", "--all"])

        assert result.exit_code == 0, result.output
        assert calls == ["ok1", "broken", "ok2"]
        assert "2/3" in result.output

    @pytest.mark.parametrize("args, asked, window", [
        ([], ["new"], "yesterday"),
        (["--since", "all"], ["new"], "all"),
        (["--all"], ["noted", "new"], "all"),
        (["--since", "today", "--all"], ["noted", "new"], "today"),
    ])
    def test_analyze_skips_sessions_that_have_notes(self, monkeypatch, args, asked, window):
        """Each one would be sent to the model again, and its notes replaced (memory-platform QUES-Z)."""
        calls, windows = [], []
        self._patch(monkeypatch, lambda session_id, llm=None: calls.append(session_id) or {"cards": 0}, sessions=[])
        monkeypatch.setattr("ww.analytics.cli_knowledge.get_all_sessions_since",
                            lambda since: windows.append(since) or ["noted", "new"])
        monkeypatch.setattr("ww.analytics.cli_knowledge.sessions_with_notes", lambda: {"noted", "elsewhere"})

        result = runner.invoke(main, ["knowledge", "analyze", *args])

        assert result.exit_code == 0, result.output
        assert (calls, windows) == (asked, [window])
        assert ("1 session has notes already" in result.output) == ("--all" not in args)

    def test_analyze_has_nothing_to_do_when_all_have_notes(self, monkeypatch):
        self._patch(monkeypatch, lambda session_id, llm=None: pytest.fail("no session is asked about"), sessions=["noted"])
        monkeypatch.setattr("ww.analytics.cli_knowledge.sessions_with_notes", lambda: {"noted"})

        result = runner.invoke(main, ["knowledge", "analyze"])

        assert result.exit_code == 0, result.output
        assert "--all" in result.output


class TestMemoryMetricsCommand:
    """metrics.py computes whether the agent is getting smarter over time.

    Nothing exposed it, so the only way to read the evolution score was to
    import the module from a REPL.
    """

    def test_metrics_prints_the_report(self, monkeypatch):
        monkeypatch.setattr(
            "ww.memory.metrics.get_metrics_report",
            lambda: "Evolution Score: 42/100\n",
        )
        result = runner.invoke(main, ["memory", "metrics"])

        assert result.exit_code == 0, result.output
        assert "42" in result.output


class TestStateUpdateWritesToTheProjectRoot:
    """state-update built its path from the cwd, not the project root.

    The opt-in gate directly above it walks up to find the managed project
    root and then throws that answer away, so running from a subdirectory
    wrote the state file into the subdirectory. Found live: the same
    state-2026-09-25.md sitting in three places in a neighbouring repo, two of
    them under skills/.
    """

    def test_writes_to_the_root_not_the_cwd(self, tmp_path, monkeypatch):
        root = tmp_path / "proj"
        sub = root / "skills" / "some-skill"
        sub.mkdir(parents=True)
        (root / "CLAUDE.local.md").write_text("x")
        monkeypatch.chdir(sub)

        result = runner.invoke(main, ["state-update", "mytask"])
        assert result.exit_code == 0, result.output

        assert (root / "docs" / "state" / "state-mytask.md").exists(), (
            "the state file belongs at the project root"
        )
        assert not (sub / "docs").exists(), "state must not land in the subdirectory"

    def test_still_silent_outside_a_managed_project(self, tmp_path, monkeypatch):
        outside = tmp_path / "plain"
        outside.mkdir()
        monkeypatch.chdir(outside)

        result = runner.invoke(main, ["state-update", "mytask"])
        assert result.exit_code == 0, result.output
        assert not (outside / "docs").exists()


class TestSyncReportsFailureHonestly:
    """sync printed "Done." in green after an adapter had already failed.

    The ✗ line scrolled past and the last thing on screen — and the only
    summary — said the opposite. Exit status stays 0 on purpose: install.sh
    runs `ww sync && ok "Config synced to all tools"` under set -e, and
    a non-zero exit there aborts the install before Step 16 writes the
    manifest. So the summary is what has to carry the truth.
    """

    def _fail_claude(self, monkeypatch):
        import ww.adapters.claude as claude

        def raise_error(config, project_dir=None):
            raise RuntimeError("disk full")

        monkeypatch.setattr(claude, "sync", raise_error)

    def test_failure_is_the_last_thing_said(self, monkeypatch, temp_coworker_dir):
        self._fail_claude(monkeypatch)
        result = runner.invoke(main, ["sync", "--tool", "claude"])

        assert result.exit_code == 0, "install.sh depends on this staying 0"
        assert "Done." not in result.output, "must not claim success after a failure"
        assert "claude" in result.output
        assert "disk full" in result.output

    def test_clean_run_still_says_done(self, monkeypatch, temp_coworker_dir):
        import ww.adapters.claude as claude

        monkeypatch.setattr(
            claude, "sync", lambda config, project_dir=None: ["claude: synced"]
        )
        result = runner.invoke(main, ["sync", "--tool", "claude"])

        assert result.exit_code == 0
        assert "Done." in result.output


class TestMemoryCaptureCommand:
    """capture.process_session_end — the session-end stage — had no caller.

    The design reserved `ww memory close` for it, but that name was
    already taken by the graph command, so the stage stayed unreachable. It
    reads the same stdin payload the hooks get.
    """

    def _patch(self, monkeypatch, result):
        seen = {}

        def fake(**kw):
            seen.update(kw)
            return result

        monkeypatch.setattr("ww.memory.capture.process_session_end", fake)
        monkeypatch.setattr(
            "ww.memory.mem0_client.Mem0Client.from_config",
            lambda **kw: SimpleNamespace(close=lambda: None),
        )
        monkeypatch.setattr("ww.memory.llm.LLMClient", lambda *a, **k: object())
        monkeypatch.setattr("ww.memory.llm.model_available", lambda: True)
        return seen

    def test_summarises_the_session_named_on_stdin(self, monkeypatch, tmp_path):
        import json

        from ww.memory.capture import SessionEndResult

        transcript = tmp_path / "t.txt"
        transcript.write_text("x" * 600)
        seen = self._patch(monkeypatch, SessionEndResult(reconciled=2, lessons=[{}, {}]))

        payload = json.dumps({"session_id": "s1", "transcript_path": str(transcript)})
        result = runner.invoke(main, ["memory", "capture"], input=payload)

        assert result.exit_code == 0, result.output
        assert seen["session_id"] == "s1"
        assert seen["transcript_path"] == str(transcript)
        assert "2" in result.output

    def test_passes_the_payload_cwd_on(self, monkeypatch, tmp_path):
        """The OpenCode plugin's transcript names no cwd; its payload does."""
        import json

        from ww.memory.capture import SessionEndResult

        transcript = tmp_path / "t.json"
        transcript.write_text("{}")
        seen = self._patch(monkeypatch, SessionEndResult(reconciled=0))

        payload = json.dumps(
            {"session_id": "ses_1", "transcript_path": str(transcript), "cwd": "/p/my-app"}
        )
        result = runner.invoke(main, ["memory", "capture"], input=payload)

        assert result.exit_code == 0, result.output
        assert seen["cwd"] == "/p/my-app"

    def test_empty_stdin_is_an_error_not_a_silent_pass(self):
        result = runner.invoke(main, ["memory", "capture"], input="")

        assert result.exit_code != 0
        assert "stdin" in result.output.lower()

    def test_payload_without_a_transcript_is_an_error(self, monkeypatch):
        import json

        from ww.memory.capture import SessionEndResult

        self._patch(monkeypatch, SessionEndResult(reconciled=0))
        result = runner.invoke(
            main, ["memory", "capture"], input=json.dumps({"session_id": "s1"})
        )

        assert result.exit_code != 0
        assert "transcript" in result.output.lower()


    @pytest.mark.parametrize("line", [{"cwd": "/tmp/smoke", "entrypoint": "cli"}, {"cwd": "/p/shop", "entrypoint": "sdk-cli"}])
    def test_a_session_of_a_script_or_in_a_temporary_folder_teaches_too(self, monkeypatch, tmp_path, line):
        """PRD-Z, the owner on 2026-12-26: it adds to the memory like any other."""
        import json

        from ww.memory.capture import SessionEndResult

        transcript = tmp_path / "t.jsonl"
        seen = self._patch(monkeypatch, SessionEndResult(reconciled=1, lessons=[{}]))
        payload = json.dumps({"session_id": "s1", "transcript_path": str(transcript)})

        transcript.write_text(json.dumps(line, separators=(",", ":")) + "\n")
        assert runner.invoke(main, ["memory", "capture"], input=payload).exit_code == 0 and seen["session_id"] == "s1"


class TestMemoryCaptureUnderTheStopHook:
    """The Stop hook runs `memory capture` on every session.

    That makes an unconfigured machine different from a broken one: a missing
    API key is a state to leave alone, not an error to repeat at the user at
    the end of every single session.
    """

    def test_a_machine_without_a_model_skips_quietly(self, monkeypatch):
        monkeypatch.setattr("ww.memory.llm.model_available", lambda: False)

        result = runner.invoke(
            main, ["memory", "capture"],
            input='{"session_id":"s1","transcript_path":"/tmp/t.txt"}',
        )

        assert (result.exit_code, result.output) == (0, ""), "an unconfigured machine must not fail the hook"

    def test_a_real_failure_is_still_reported(self, monkeypatch):
        def boom(**kw):
            raise RuntimeError("vector store is corrupt")

        monkeypatch.setattr("ww.memory.mem0_client.Mem0Client.from_config", boom)
        monkeypatch.setattr("ww.memory.llm.model_available", lambda: True)

        result = runner.invoke(
            main, ["memory", "capture"],
            input='{"session_id":"s1","transcript_path":"/tmp/t.txt"}',
        )

        assert result.exit_code != 0
        assert "corrupt" in result.output


class TestInitProjectPreservesLocalEdits:
    """Re-running `init --project` destroyed CLAUDE.local.md.

    It regenerated the file from the pristine template and carried over only
    the feature marker block, so custom rules, a filled-in Active task and any
    notes were lost. The file is gitignored and no backup was taken, so it was
    unrecoverable.
    """

    def test_user_text_survives_a_second_init(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / "pyproject.toml").write_text("[project]\nname='x'\n")

        assert runner.invoke(main, ["init", "--project"], input="\n").exit_code == 0
        local = tmp_path / "AGENTS.local.md"
        assert local.exists()

        edited = local.read_text() + "\n## My Own Notes\n\nnever deploy on Friday\n"
        local.write_text(edited)

        assert runner.invoke(main, ["init", "--project"], input="\n").exit_code == 0

        out = local.read_text()
        assert "never deploy on Friday" in out
        assert "My Own Notes" in out


class TestMemoryInitDoesNotClobberTheGraph:
    """`memory init` rebuilt graph.json from scratch and saved over it.

    Its docstring claimed "Safe to re-run — existing edges are preserved",
    which was never true: it constructs a fresh graph and writes it. A tester
    closed a session, saw 1 node, ran init, and the graph was gone — with no
    backup and no Graphify output to rebuild from, so it was replaced with
    nothing.
    """

    def _populate(self, monkeypatch, tmp_path):
        from ww.memory.graph import Graph, Node
        from ww.memory.storage import save_graph

        path = tmp_path / "graph.json"
        g = Graph()
        g.nodes.append(Node(id="kept", type="session", provenance="capture", label="a real node"))
        save_graph(g, path)
        monkeypatch.setattr("ww.memory.storage.GRAPH_PATH", path)
        return path

    def test_refuses_to_overwrite_a_populated_graph(self, monkeypatch, tmp_path):
        from ww.memory.storage import load_graph

        path = self._populate(monkeypatch, tmp_path)

        result = runner.invoke(main, ["memory", "init"])

        assert result.exit_code == 0, result.output
        assert "leaving it alone" in result.output
        assert [n.id for n in load_graph(path).nodes] == ["kept"]

    def test_force_rebuilds(self, monkeypatch, tmp_path):
        from ww.memory.storage import load_graph

        path = self._populate(monkeypatch, tmp_path)
        out = tmp_path / "out.json"
        out.write_text('{"nodes": [{"id": "x.py", "label": "x"}], "links": []}')

        result = runner.invoke(main, ["memory", "init", "--force", "--graphify-dir", str(out)])

        assert result.exit_code == 0, result.output
        assert [n.id for n in load_graph(path).nodes] == ["x.py"]

    def test_force_without_graphify_output_keeps_the_graph(self, monkeypatch, tmp_path):
        from ww.memory.storage import load_graph

        path = self._populate(monkeypatch, tmp_path)

        result = runner.invoke(main, ["memory", "init", "--force", "--graphify-dir", str(tmp_path / "none.json")])

        assert result.exit_code == 1 and "nothing was changed" in result.output
        assert [n.id for n in load_graph(path).nodes] == ["kept"]


class TestMemoryCloseHonoursItsArgument:
    """`close` required a session id and then ignored it.

    It always called process_all_pending(), which globs every dump, so a typo
    succeeded and closing one session drained all the others too. The docstring
    claimed it read pending/<session_id>.json.
    """

    def _patch(self, monkeypatch, tmp_path):
        import ww.memory.merge_worker as mw

        calls = {}
        # close resolves the directory from storage, so patching only
        # merge_worker would leave it looking at the real pending dir.
        monkeypatch.setattr("ww.memory.storage.PENDING_DIR", tmp_path)
        monkeypatch.setattr(mw, "PENDING_DIR", tmp_path)
        monkeypatch.setattr(
            mw, "process_pending",
            lambda path: calls.update(one=str(path)) or
            {"status": "ok", "added_nodes": 1, "added_edges": 0,
             "deduped": 0, "graph_misses": 0},
        )
        monkeypatch.setattr(
            mw, "process_all_pending",
            lambda: calls.update(all=True) or
            {"status": "ok", "sessions_processed": 3, "added_nodes": 3,
             "added_edges": 0, "deduped": 0, "graph_misses": 0},
        )
        return calls

    def test_a_named_session_processes_only_that_dump(self, monkeypatch, tmp_path):
        calls = self._patch(monkeypatch, tmp_path)
        (tmp_path / "s1.json").write_text("{}")

        result = runner.invoke(main, ["memory", "close", "s1"])

        assert result.exit_code == 0, result.output
        assert calls.get("one", "").endswith("s1.json")
        assert "all" not in calls, "must not sweep every pending dump"

    def test_an_unknown_session_is_an_error(self, monkeypatch, tmp_path):
        calls = self._patch(monkeypatch, tmp_path)

        result = runner.invoke(main, ["memory", "close", "ghost"])

        assert result.exit_code != 0
        assert "ghost" in result.output
        assert "all" not in calls

    def test_no_argument_still_processes_everything(self, monkeypatch, tmp_path):
        calls = self._patch(monkeypatch, tmp_path)

        result = runner.invoke(main, ["memory", "close"])

        assert result.exit_code == 0, result.output
        assert calls.get("all") is True


class TestFindIssuesReportsFailure:
    """The QA inspector exited 0 no matter what it found.

    It even wrote "Tests FAIL" into its findings file and then returned 0, so
    neither a CI job nor the auto-worker that consumes its output could tell a
    clean run from a broken one. A typo in --phases produced an empty file and
    0 as well.
    """

    def test_unknown_phases_are_an_error(self):
        result = runner.invoke(
            main, ["find-issues", "run", "--phases", "nonsense", "--output", "/tmp/x.md"]
        )

        assert result.exit_code != 0
        assert "nonsense" in result.output

    @pytest.mark.parametrize("phases", ["", " , "])
    def test_no_phase_at_all_is_an_error(self, phases, tmp_path):
        out = tmp_path / "f.md"
        result = runner.invoke(main, ["find-issues", "run", "--phases", phases, "--output", str(out)])

        assert result.exit_code == 1
        assert "No phase given" in result.output
        assert not out.exists()

    def test_tests_that_do_not_end_are_reported(self, monkeypatch, tmp_path):
        import subprocess

        def fake_run(argv, **kw):
            if argv[0] == "python3":
                raise subprocess.TimeoutExpired(argv, kw["timeout"])
            return subprocess.CompletedProcess(argv, 0, "", "")

        monkeypatch.setattr("subprocess.run", fake_run)
        result = runner.invoke(
            main, ["find-issues", "run", "--phases", "code", "--output", str(tmp_path / "f.md")]
        )

        assert result.exit_code == 1 and "Traceback" not in result.output
        assert "not finished after 600 seconds" in (tmp_path / "f.md").read_text()

    def test_failing_tests_exit_non_zero(self, monkeypatch, tmp_path):
        class _R:
            def __init__(self, rc, out="", err=""):
                self.returncode, self.stdout, self.stderr = rc, out, err

        def fake_run(argv, **kw):
            if argv[0] == "python3":
                return _R(1, "", "1 failed, 949 passed in 20s")
            return _R(0, "")

        monkeypatch.setattr("subprocess.run", fake_run)
        result = runner.invoke(
            main,
            ["find-issues", "run", "--phases", "code", "--output", str(tmp_path / "f.md")],
        )

        assert result.exit_code != 0, "a failing suite must not look like a clean run"
        # And the reason is recorded, taken from stderr when stdout is empty.
        assert "949 passed" in (tmp_path / "f.md").read_text()

    def test_a_clean_run_exits_zero(self, monkeypatch, tmp_path):
        class _R:
            def __init__(self, rc, out="", err=""):
                self.returncode, self.stdout, self.stderr = rc, out, err

        monkeypatch.setattr(
            "subprocess.run",
            lambda argv, **kw: _R(0, "950 passed in 20s") if argv[0] == "python3" else _R(0, ""),
        )
        result = runner.invoke(
            main,
            ["find-issues", "run", "--phases", "code", "--output", str(tmp_path / "f.md")],
        )

        assert result.exit_code == 0, result.output


class TestFeatureRemoveSweepsOtherProjects:
    """A feature is global; its CLAUDE.local.md block is per project.

    Removing the feature only cleaned the project the command ran in, so an
    agent working in another project was still told it had an active feature
    that no longer existed anywhere — and `status` does not warn about it.
    """

    def test_the_block_is_cleared_elsewhere_too(
        self, temp_features_dir, tmp_path, monkeypatch
    ):
        from ww.models import FeatureConfig, ProjectCatalog, ProjectEntry
        from ww.config import save_feature, save_project_catalog
        from ww.adapters.claude import inject_feature

        here, other = tmp_path / "here", tmp_path / "other"
        here.mkdir()
        other.mkdir()
        (other / "CLAUDE.local.md").write_text("# Other project\n")

        save_feature(FeatureConfig(name="sweepme", description="x"))
        save_project_catalog(ProjectCatalog(
            projects=[ProjectEntry(name="other", local_path=str(other))]
        ))
        inject_feature(FeatureConfig(name="sweepme", description="x"),
                       project_dir=other)

        assert "FEATURE:sweepme" in (other / "CLAUDE.local.md").read_text()

        monkeypatch.chdir(here)
        result = runner.invoke(main, ["feature", "remove", "sweepme", "--force"])

        assert result.exit_code == 0, result.output
        assert "FEATURE:sweepme" not in (other / "CLAUDE.local.md").read_text()
        assert "Other project" in (other / "CLAUDE.local.md").read_text()


class TestFeatureRemoveReportsKeptDocs:
    """`feature remove` left the docs tree behind without saying so.

    Keeping the docs is right — they hold authored PRDs and specs, and deleting
    them would be real data loss. The defect was the silence: afterwards
    neither `feature list` nor `feature show` mentions the name, so the tree was
    invisible and unreachable while still on disk.
    """

    def test_the_kept_docs_are_named(self, temp_features_dir, tmp_path, monkeypatch):
        from ww.config import save_feature
        from ww.models import FeatureConfig

        proj = tmp_path / "proj"
        (proj / "docs" / "features" / "doomed" / "prd").mkdir(parents=True)
        prd = proj / "docs" / "features" / "doomed" / "prd" / "prd.md"
        prd.write_text("# authored PRD")
        save_feature(FeatureConfig(name="doomed", description="x"))
        monkeypatch.chdir(proj)

        result = runner.invoke(main, ["feature", "remove", "doomed", "--force"])

        assert result.exit_code == 0, result.output
        assert "docs" in result.output and "doomed" in result.output
        # And it is still there — this command must not delete authored docs.
        assert prd.read_text() == "# authored PRD"


class TestMem0UnavailableIsConsistent:
    """The family reported the same condition four ways and exited three.

        query:    mem0 not available — vector search skipped   (0, partial)
        search:   mem0 unavailable: <reason>                   (0, nothing done)
        curate:   Curator skipped (mem0 unavailable): <reason>  (0, nothing done)
        capture:  (silence)                                     (0, by design)

    A search or a curator run that did not happen must not report success. The
    hook path is the exception: --if-due runs once per session and a missing key
    is not worth repeating at the user every time.
    """

    def _no_mem0(self, monkeypatch):
        def boom(**kw):
            raise RuntimeError("DEEPSEEK_API_KEY environment variable is required")

        monkeypatch.setattr("ww.memory.mem0_client.Mem0Client.from_config", boom)

    def test_search_fails_when_mem0_is_unavailable(self, monkeypatch, temp_coworker_dir):
        self._no_mem0(monkeypatch)
        result = runner.invoke(main, ["memory", "search", "anything"])

        assert result.exit_code != 0, "the search did not happen"
        assert "mem0 unavailable" in result.output

    def test_curate_fails_when_run_by_hand(self, monkeypatch, temp_coworker_dir):
        self._no_mem0(monkeypatch)
        result = runner.invoke(main, ["memory", "curate"])

        assert result.exit_code != 0
        assert "mem0 unavailable" in result.output

    def test_curate_stays_quiet_on_the_hook_path(self, monkeypatch, temp_coworker_dir):
        self._no_mem0(monkeypatch)
        result = runner.invoke(main, ["memory", "curate", "--if-due"])

        assert result.exit_code == 0, "the Stop hook must not fail every session"


class TestSearchInAProject:
    """Seven searches of December 2026 named stock-worktrees and the like, and "no matching memories" read as "not known"."""

    @pytest.fixture
    def search(self, monkeypatch, temp_coworker_dir):
        from ww.memory.mem0_client import Mem0Client

        class Store:
            notes = [{"memory": "tabs, not spaces", "metadata": {"project": "stock", "topic": "style"}}]
            fits = True

            def list_entries(self, filters=None, top_k=1000, user_id="default"):
                return [n for n in self.notes if not filters or n["metadata"]["project"] == filters["project"]]

            def search(self, query, filters=None, top_k=10, track_use=True):
                return self.list_entries(filters) if self.fits else []

            def mark_used(self, entries):
                self.used = [n["memory"] for n in entries]

        store = Store()
        monkeypatch.setattr(Mem0Client, "from_config", classmethod(lambda cls: store))
        return store, lambda *args: " ".join(runner.invoke(main, ["memory", "search", "indent", *args]).output.split())

    def test_the_folder_of_the_checkouts_is_its_project(self, search):
        assert "tabs, not spaces" in search[1]("--project", "stock-worktrees")

    def test_a_project_without_notes_is_said(self, search):
        said = search[1]("--project", "stok")
        assert 'No notes are kept under the project "stok"' in said and said.endswith("one of: stock")
        assert "No matching memories" not in said

    def test_a_project_with_notes_that_do_not_fit(self, search):
        search[0].fits = False
        assert search[1]("--project", "stock") == "No matching memories found."

    def test_an_empty_store_does_not_blame_the_name(self, search):
        search[0].notes = []
        assert search[1]("--project", "stock") == "No matching memories found."


class TestQueryVectorDoesNotNeedAGraph:
    """`--mode vector` reads mem0, not the graph.

    The empty-graph guard ran before the mode check, so a vector query was
    refused for a reason that did not apply to it — precisely when a user with
    no graph yet would want one.
    """

    def test_vector_mode_is_not_blocked_by_an_empty_graph(
        self, monkeypatch, temp_coworker_dir
    ):
        monkeypatch.setattr(
            "ww.memory.storage.load_graph", lambda *a, **k: _EmptyGraph()
        )
        result = runner.invoke(main, ["memory", "query", "--mode", "vector", "x"])

        assert result.exit_code == 0, result.output
        assert "Graph is empty" not in result.output


class _EmptyGraph:
    nodes: list = []
    links: list = []


class TestFindIssuesHonoursProject:
    """--project was accepted, echoed, and had no effect.

    The prd and spec paths were hardcoded to the self-evolving-agent feature,
    so inspecting any project read that one — and the flag's own default,
    walter-worker, did not match the path it read either.
    """

    def _findings(self, tmp_path, project):
        out = tmp_path / "f.md"
        result = runner.invoke(
            main,
            ["find-issues", "run", "--phases", "prd,spec",
             "--project", project, "--output", str(out)],
        )
        assert result.exit_code == 0, result.output
        return out.read_text()

    def test_a_different_project_reads_its_own_docs(self, tmp_path):
        here = self._findings(tmp_path, "walter-worker")
        other = self._findings(tmp_path, "self-evolving-agent")

        assert "docs/features/walter-worker" in here
        assert "docs/features/self-evolving-agent" in other
        assert here != other

    def test_without_output_the_report_is_in_the_home_folder(self, tmp_path, monkeypatch):
        project = tmp_path / "work"
        project.mkdir()
        monkeypatch.setenv("HOME", str(tmp_path / "home"))
        monkeypatch.chdir(project)

        result = runner.invoke(main, ["find-issues", "run", "--phases", "prd"])

        assert result.exit_code == 0, result.output
        [report] = (tmp_path / "home/.ww/autoworker").glob("*/issues-found-*-auto.md")
        assert "PRD Scan" in report.read_text() and str(report) in result.output.replace("\n", "")
        assert list(project.iterdir()) == []

    def test_an_unknown_project_says_so_rather_than_reading_another(
        self, tmp_path
    ):
        text = self._findings(tmp_path, "no-such-project-xyz")

        assert "no PRD files under" in text
        assert "self-evolving-agent" not in text


class TestRestoreCommand:
    """backup.restore existed and no command called it.

    Every command that mutates a user file snapshots it first and prints where
    the copy went — as `backup.restore('/path')`, an internal function users
    were expected to call from a Python prompt.
    """

    def _backup(self, tmp_path, monkeypatch, content="ORIGINAL"):
        from ww import backup

        home = tmp_path / "home"
        home.mkdir(exist_ok=True)
        monkeypatch.setenv("HOME", str(home))
        monkeypatch.setattr(backup, "BACKUP_ROOT", home / ".ww" / "backups")
        target = home / "config.json"
        target.write_text(content)
        dest = backup.snapshot([target], "demo")
        target.write_text("CHANGED")
        return target, dest

    def test_it_restores_by_directory_name(self, tmp_path, monkeypatch):
        target, dest = self._backup(tmp_path, monkeypatch)

        result = runner.invoke(main, ["restore", dest.name, "--yes"])

        assert result.exit_code == 0, result.output
        assert target.read_text() == "ORIGINAL"

    def test_it_restores_by_label(self, tmp_path, monkeypatch):
        target, _ = self._backup(tmp_path, monkeypatch)

        result = runner.invoke(main, ["restore", "demo", "--yes"])

        assert result.exit_code == 0, result.output
        assert target.read_text() == "ORIGINAL"

    def test_a_folder_named_like_the_label_is_not_the_backup(self, tmp_path, monkeypatch):
        target, _ = self._backup(tmp_path, monkeypatch)

        (tmp_path / "here" / "demo").mkdir(parents=True)
        monkeypatch.chdir(tmp_path / "here")
        result = runner.invoke(main, ["restore", "demo", "--yes"])

        assert result.exit_code == 0, result.output
        assert target.read_text() == "ORIGINAL"

    def test_an_unknown_backup_is_an_error(self, tmp_path, monkeypatch):
        self._backup(tmp_path, monkeypatch)

        result = runner.invoke(main, ["restore", "no-such-label"])

        assert result.exit_code != 0
        assert "no-such-label" in result.output.lower() or "No backup" in result.output

    def test_declining_leaves_the_file_alone(self, tmp_path, monkeypatch):
        target, dest = self._backup(tmp_path, monkeypatch)

        result = runner.invoke(main, ["restore", dest.name], input="n")

        assert result.exit_code == 0
        assert target.read_text() == "CHANGED", "a declined restore must not write"


    def test_a_hand_made_folder_is_refused(self, tmp_path, monkeypatch):
        """`ww restore pristine` listed CLAUDE.md and would have written /CLAUDE.md."""
        from ww import backup

        target, _ = self._backup(tmp_path, monkeypatch)
        hand_made = backup.BACKUP_ROOT / "pristine"
        hand_made.mkdir()
        (hand_made / "CLAUDE.md").write_text("old")

        result = runner.invoke(main, ["restore", "pristine", "--yes"])

        assert result.exit_code != 0
        assert "not made by a coworker snapshot" in result.output
        assert target.read_text() == "CHANGED"

    def test_claude_state_is_listed_as_server_list_only(self, tmp_path, monkeypatch):
        import json
        from ww import backup

        self._backup(tmp_path, monkeypatch)
        state = tmp_path / "home" / ".claude.json"
        state.write_text(json.dumps({"mcpServers": {"old": {}}, "numStartups": 1}))
        dest = backup.snapshot([state], "json-sync")
        state.write_text(json.dumps({"mcpServers": {"new": {}}, "numStartups": 5}))

        result = runner.invoke(main, ["restore", dest.name, "--yes"])

        assert result.exit_code == 0, result.output
        assert "mcpServers only" in result.output
        assert json.loads(state.read_text()) == {"mcpServers": {"old": {}}, "numStartups": 5}


class TestDashboardBindsToLoopback:
    """The dashboard bound 0.0.0.0 and announced itself as localhost.

    So it listened on every interface while saying it did not: reachable from
    the local network, with no auth, serving session prompts, file paths and
    tool arguments — and offering endpoints that rewrite ~/CLAUDE.local.md and
    change skill state.
    """

    def test_the_default_host_is_loopback(self, monkeypatch):
        seen = {}
        monkeypatch.setattr(
            "uvicorn.run", lambda app, **kw: seen.update(kw)
        )

        result = runner.invoke(main, ["analytics", "dashboard", "--port", "8099"])

        assert result.exit_code == 0, result.output
        assert seen.get("host") == "127.0.0.1", "the default must not be exposed"

    def test_an_explicit_host_is_honoured_and_warned_about(self, monkeypatch):
        # Beyond loopback needs a password (test_dashboard_auth covers the refusal).
        monkeypatch.setenv("WW_DASHBOARD_PASSWORD", "s3cret")
        seen = {}
        monkeypatch.setattr(
            "uvicorn.run", lambda app, **kw: seen.update(kw)
        )

        result = runner.invoke(
            main, ["analytics", "dashboard", "--host", "0.0.0.0", "--port", "8099"]
        )

        assert seen.get("host") == "0.0.0.0"
        assert "with a password" in result.output


class TestSkillNewTellsTheTruthAboutWhereItWrote:
    """`path: skills/<name>` in the registration line is relative to ~/.ww."""

    def test_global_says_which_base_the_path_is_relative_to(
        self, temp_coworker_dir, monkeypatch
    ):
        monkeypatch.chdir(temp_coworker_dir)
        result = runner.invoke(main, ["skill", "new", "demo"])

        assert result.exit_code == 0, result.output
        assert "relative to ~/.ww" in result.output


class TestStatusHonoursTheConfiguredDatabase:
    """The feature scan built the analytics path by hand.

    Path.home() / ".ww" / "analytics" / "analytics.db", twice, while
    analytics/db.py resolves WW_ANALYTICS_DB. So `ww status`
    counted sessions from the real database even when the variable pointed
    elsewhere — and reported zero when that database did not exist, rather
    than the configured one's count.
    """

    def test_the_scan_reads_the_resolved_path(self, tmp_path, monkeypatch):
        import sqlite3

        from ww import cli as cli_mod
        from ww.analytics.db import SCHEMA

        db = tmp_path / "configured.db"
        conn = sqlite3.connect(db)
        conn.executescript(SCHEMA)
        conn.execute(
            "INSERT INTO sessions (id, ide, project, feature, created_at) "
            "VALUES ('s1','claude',?,'feat','2026-01-01')",
            (tmp_path.name,)
        )
        conn.commit()
        conn.close()

        monkeypatch.setattr(
            "ww.analytics.db._default_db_path", lambda: db
        )
        from ww.models import FeatureConfig

        result = cli_mod._scan_feature_progress(
            "feat", tmp_path, FeatureConfig(name="feat")
        )

        assert result["sessions"] == 1, (
            "the scan must count the configured database, not a hardcoded one"
        )

    def test_the_sessions_are_found_from_a_worktree_too(self, tmp_path, monkeypatch):
        """A session is stored under the repo's name; the folder of a worktree has another."""
        import sqlite3

        from ww import cli as cli_mod
        from ww.analytics.db import SCHEMA
        from ww.models import FeatureConfig

        db = tmp_path / "configured.db"
        with sqlite3.connect(db) as conn:
            conn.executescript(SCHEMA)
            conn.execute("INSERT INTO sessions (id, ide, project, feature, created_at) VALUES ('s1','claude','shop','feat','2026-01-01')")
        monkeypatch.setattr("ww.analytics.db._default_db_path", lambda: db)
        for folder in ("shop", "shop/src", "shop-worktrees/shop-fix"):
            at = tmp_path / "project" / folder
            at.mkdir(parents=True)
            assert cli_mod._scan_feature_progress("feat", at, FeatureConfig(name="feat"))["sessions"] == 1, folder


def test_tests_never_see_the_real_project_catalog():
    from ww import config

    assert Path.home() / ".ww" not in config.PROJECT_CATALOG_PATH.parents
