"""The Markdown files behind the tiles of a session's row (analytics-dashboard DSGN-CR)."""

import pytest
from fastapi.testclient import TestClient

from ww.dashboard import app as dashboard
from ww.dashboard import live, local_files


@pytest.fixture
def repo(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    folder = repo / "docs/features/login/prd"
    folder.mkdir(parents=True)
    (repo / "CLAUDE.local.md").write_text("# Local\n", encoding="utf-8")
    (repo / "AGENTS.md").write_text("# Agents\n", encoding="utf-8")
    (repo / "CLAUDE.md").symlink_to("AGENTS.md")
    (repo / "README.md").write_text("secret", encoding="utf-8")
    (repo / "docs/.env").write_text("secret", encoding="utf-8")
    (tmp_path / "outside.md").write_text("secret", encoding="utf-8")
    (repo / "docs/out.md").symlink_to(tmp_path / "outside.md")
    (repo / "docs/env.md").symlink_to(repo / "docs/.env")
    (folder / "login-prd.md").write_text(
        "---\nstate: <draft>\n---\n# Log in\n\n## PRD-A — The `name`\n\n| a | b |\n|---|---|\n| ~~x~~ | y |\n\n"
        "<script>alert(1)</script> [bad](javascript:alert(1)) [next](#prd-a--the-name)\n", encoding="utf-8")
    (folder / "login-prd-live.md").write_text("# Live part\n", encoding="utf-8")
    monkeypatch.setattr(live, "checkouts", {"repo": repo})
    return repo


def test_a_document_is_shown_as_it_is_on_the_disk_now(repo):
    client, url = TestClient(dashboard.app), "/local/repo/docs/features/login/prd/login-prd.md"
    answer = client.get(url)
    body = answer.text
    assert f"<code>{repo}/docs/features/login/prd/login-prd.md</code>" in body
    assert '<h2 id="prd-a--the-name">' in body and "<td><s>x</s></td>" in body and "state: &lt;draft&gt;" in body
    assert "<script" not in body and 'href="javascript' not in body
    assert "default-src 'none'" in answer.headers["content-security-policy"]
    assert '<a href="login-prd-live.md">' in body  # the other part of the document
    (repo / "docs/features/login/prd/login-prd.md").write_text("# Changed\n", encoding="utf-8")
    assert "Changed" in client.get(url).text


def test_the_rule_files_are_shown_also_through_a_link(repo):
    client = TestClient(dashboard.app)
    assert "Agents" in client.get("/local/repo/CLAUDE.md").text
    assert "Agents" in client.get("/local/repo/AGENTS.md").text
    assert "Local" in client.get("/local/repo/CLAUDE.local.md").text


@pytest.mark.parametrize("path", ["README.md", "docs/.env", "docs/out.md", "docs/env.md", "docs", "docs/none.md",
                                  "docs/..%2fREADME.md", "..%2foutside.md", "%2fetc%2fpasswd", "docs/%2e%2e/%2e%2e/outside.md"])
def test_no_other_file_is_shown(repo, path):
    answer = TestClient(dashboard.app).get("/local/repo/" + path)
    assert answer.status_code == 404 and "secret" not in answer.text
    assert TestClient(dashboard.app).get("/local/other/CLAUDE.md").status_code == 404


def test_the_page_can_be_shown_without_parts(repo):
    assert "<nav>" not in local_files.page(repo / "CLAUDE.md")


def test_the_page_lists_the_private_file_that_is_there(repo):
    """walter-worker TST-AM."""
    client = TestClient(dashboard.app)
    assert client.get("/local/repo/AGENTS.local.md").status_code == 404
    (repo / "CLAUDE.local.md").rename(repo / "AGENTS.local.md")
    assert "Local" in client.get("/local/repo/AGENTS.local.md").text
    assert client.get("/local/repo/CLAUDE.local.md").status_code == 404
    assert live.spec_progress.of_session(None, str(repo))[1] == {"local": 1, "name": "AGENTS.local.md"}
