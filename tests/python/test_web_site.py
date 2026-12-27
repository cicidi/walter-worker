"""The website folder: every project's spec pages beside the dashboard (web/README.md).

The pages stay in each project. link_specs links them into the website folder,
and the dashboard serves that folder at /specs.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest
from coworker.dashboard import app as dashboard
from coworker.dashboard import link_specs as link_specs_module
from fastapi import FastAPI
from fastapi.testclient import TestClient

REPO = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def link_specs():
    return link_specs_module


def _project(root: Path, rel: str, *, pages: bool = True, git: str | None = "dir") -> Path:
    repo = root / rel
    (repo / "docs/features/demo/prd").mkdir(parents=True)
    (repo / "docs/features/demo/prd/demo-prd.md").write_text("# Demo\n", encoding="utf-8")
    if pages:
        (repo / "docs/book/html").mkdir(parents=True)
        (repo / "docs/book/html/index.html").write_text(f"<h1>{rel} specs</h1>", encoding="utf-8")
    if git == "dir":
        (repo / ".git").mkdir()
    elif git == "file":  # a linked worktree
        (repo / ".git").write_text("gitdir: elsewhere\n", encoding="utf-8")
    return repo


@pytest.fixture
def projects(tmp_path, monkeypatch):
    root = tmp_path / "project"
    monkeypatch.setenv("COWORKER_PROJECTS_ROOT", str(root))  # the server lists these, not the developer's
    _project(root, "alpha")
    _project(root, "group-worktrees/beta")
    _project(root, "group-worktrees/beta-feature", git="file")
    _project(root, "notes", git=None)  # a folder that is not a git checkout still counts
    _project(root, "gamma", pages=False)
    (root / "no-specs").mkdir()
    return root


def test_each_project_is_found_once(link_specs, projects):
    built, unbuilt = link_specs.discover(projects)
    assert [p["name"] for p in built] == ["alpha", "beta", "notes"]
    assert unbuilt == ["gamma"]
    assert all(p["features"] == 1 for p in built)


def test_pages_are_linked_and_never_copied(link_specs, projects, tmp_path):
    out = tmp_path / "web" / "specs"
    built, _ = link_specs.discover(projects)
    link_specs.link(out, built)
    assert sorted(p.name for p in out.iterdir()) == ["alpha", "beta", "notes"]
    assert all(p.is_symlink() for p in out.iterdir())
    assert (out / "beta").resolve() == projects / "group-worktrees/beta/docs/book/html"

    # A rebuild in the project shows through the link.
    (projects / "alpha/docs/book/html/index.html").write_text("rebuilt", encoding="utf-8")
    assert (out / "alpha/index.html").read_text(encoding="utf-8") == "rebuilt"


def test_a_link_to_a_project_that_is_gone_is_dropped(link_specs, projects, tmp_path):
    out = tmp_path / "web" / "specs"
    built, _ = link_specs.discover(projects)
    link_specs.link(out, built)
    link_specs.link(out, [p for p in built if p["name"] != "notes"])
    assert sorted(p.name for p in out.iterdir()) == ["alpha", "beta"]
    assert (projects / "notes/docs/book/html/index.html").is_file(), "the project's own pages must stay"


def test_a_real_folder_is_never_replaced(link_specs, projects, tmp_path):
    out = tmp_path / "web" / "specs"
    (out / "alpha").mkdir(parents=True)
    built, _ = link_specs.discover(projects)
    with pytest.raises(SystemExit):
        link_specs.link(out, built)


def test_the_home_page_lists_projects_and_names_stale_ones(link_specs, projects):
    built, unbuilt = link_specs.discover(projects)
    built[0]["stale"] = True
    page = link_specs.render(built, unbuilt)
    assert 'href="alpha/index.html"' in page and '<a href="/">&larr; Home</a>' in page
    assert page.count('class="stale"') == 1
    assert "Specs with no pages built yet: gamma." in page


@pytest.mark.parametrize(("newer_by", "stale"), [(0.02, False), (60, True), (-60, False)])
def test_pages_are_out_of_date_only_when_a_spec_was_really_changed_later(link_specs, projects, newer_by, stale):
    """git writes docs/book before docs/features, so after each clone or pull the Markdown is newer by milliseconds."""
    index = projects / "alpha/docs/book/html/index.html"
    at = index.stat().st_mtime
    os.utime(projects / "alpha/docs/features/demo/prd/demo-prd.md", (at + newer_by, at + newer_by))
    built, _ = link_specs.discover(projects)
    assert [p["stale"] for p in built if p["name"] == "alpha"] == [stale]


def test_the_server_follows_the_links(link_specs, projects, tmp_path):
    web = tmp_path / "web"
    built, unbuilt = link_specs.discover(projects)
    link_specs.link(web / "specs", built)
    (web / "specs" / "index.html").write_text(link_specs.render(built, unbuilt), encoding="utf-8")
    server = FastAPI()
    dashboard.mount_specs(server, web)
    client = TestClient(server)
    assert "Specs" in client.get("/specs/").text
    assert client.get("/specs", follow_redirects=False).headers["location"] == "/specs/"
    assert client.get("/specs/beta/index.html").text.endswith("<h1>group-worktrees/beta specs</h1>")
    assert client.get("/specs/gamma/index.html").status_code == 404


def test_a_projects_pages_get_the_way_up(link_specs, projects, tmp_path):
    """The pages are built in the project and know nothing of this site, so the server adds the links."""
    web = tmp_path / "web"
    built, unbuilt = link_specs.discover(projects)
    link_specs.link(web / "specs", built)
    (web / "specs" / "index.html").write_text(link_specs.render(built, unbuilt), encoding="utf-8")
    pages = projects / "alpha/docs/book/html"
    (pages / "prd").mkdir()
    (pages / "prd" / "a.html").write_text('<html><body class="doc"><h1>PRD</h1></body></html>', encoding="utf-8")
    (pages / "styles.css").write_text("body { color: red; }", encoding="utf-8")
    server = FastAPI()
    dashboard.mount_specs(server, web)
    client = TestClient(server)

    up = ('<a href="/" style="color:#d98a3a">&larr; Home</a><span>/</span>'
          '<a href="/specs/" style="color:#d98a3a">All specs</a><span>/</span>'
          '<span style="color:#eef3f8">alpha</span>')
    deep = client.get("/specs/alpha/prd/a.html").text
    assert deep.startswith('<html><body class="doc"><nav aria-label="Site"') and deep.endswith("<h1>PRD</h1></body></html>")
    assert up in deep and 'href="/dashboard/"' in deep
    # A page with no body tag, and a project's address with no file name.
    assert up in client.get("/specs/alpha/index.html").text and up in client.get("/specs/alpha/").text
    # Nothing is written into the project, and only its pages are changed.
    assert (pages / "prd" / "a.html").read_text(encoding="utf-8") == '<html><body class="doc"><h1>PRD</h1></body></html>'
    assert client.get("/specs/alpha/styles.css").text == "body { color: red; }"
    # The list of projects carries its own link and gets no second one.
    listing = client.get("/specs/").text
    assert 'aria-label="Site"' not in listing and '<a href="/">&larr; Home</a>' in listing


def test_every_kind_of_spec_page_has_the_bar_on_top(link_specs, projects, tmp_path, monkeypatch):
    """TST-ES: a checkout's pages and the file pages of the tiles lead back up too, from the top of the page."""
    repo = projects / "alpha"
    (repo / "docs/book/html/prd").mkdir()
    (repo / "docs/book/html/prd/a.html").write_text("<html><body><h1>PRD</h1></body></html>", encoding="utf-8")
    monkeypatch.setattr(dashboard.live, "checkouts", {"alpha-tree": repo})
    client = TestClient(dashboard.app)
    for address in ("/checkouts/alpha-tree/prd/a.html", "/local/alpha-tree/docs/features/demo/prd/demo-prd.md"):
        page = client.get(address)
        assert page.status_code == 200, address
        body = page.text.split("<body", 1)[1]
        assert body.split(">", 1)[1].startswith('<nav aria-label="Site"'), address  # the first thing in the page
        for link in ('href="/"', 'href="/specs/"', ">All specs<", 'href="/dashboard/"', ">alpha-tree<"):
            assert link in body, (address, link)
    assert "position:fixed" not in dashboard.SITE_BAR  # it is not a corner that covers the page


def test_the_list_of_specs_is_made_when_it_is_opened(link_specs, projects, tmp_path, monkeypatch):
    """TST-ET: a project that got pages after the server started shows; one that is gone, and its link, go."""
    web = tmp_path / "web"
    server = FastAPI()
    dashboard.mount_specs(server, web)
    client = TestClient(server)
    listing = client.get("/specs/").text
    assert "alpha/index.html" in listing and "gamma/index.html" not in listing
    _project(projects, "delta")  # gets pages while the server runs
    (projects / "gamma/docs/book/html").mkdir(parents=True)
    (projects / "gamma/docs/book/html/index.html").write_text("<h1>gamma specs</h1>", encoding="utf-8")
    shutil.rmtree(projects / "notes")
    listing = client.get("/specs/index.html").text
    assert "delta/index.html" in listing and "gamma/index.html" in listing and "notes/index.html" not in listing
    assert client.get("/specs/delta/index.html").text.endswith("<h1>delta specs</h1>")  # its card opens
    assert not (web / "specs" / "notes").exists()


def test_the_home_page_leads_to_both_parts():
    client = TestClient(dashboard.app)
    home = client.get("/").text
    assert 'href="/dashboard/"' in home and 'href="/specs/"' in home
    # A link to a dashboard page kept from before the home page goes on to the dashboard.
    assert 'if (location.hash.startsWith("#/")) location.replace("/dashboard/" + location.hash)' in home
    assert 'addEventListener("hashchange", onward)' in home

    page = client.get("/dashboard/")
    assert page.status_code == 200 and 'type="module" src="/app/main.js' in page.text
    assert client.get("/dashboard", follow_redirects=False).headers["location"].endswith("/dashboard/")
    main = client.get("/app/main.js").text
    assert 'h("a", { class: "up", href: "/" }, "← Home")' in main  # the way back up from the dashboard


def test_a_machine_with_no_spec_pages_gets_an_empty_list(tmp_path, monkeypatch):
    # No website folder and no project yet: the list is made and is empty, and no page fails.
    monkeypatch.setenv("COWORKER_PROJECTS_ROOT", str(tmp_path / "project"))
    server = FastAPI()
    dashboard.mount_specs(server, tmp_path / "web")
    client = TestClient(server)
    assert client.get("/specs/alpha/index.html").status_code == 404
    listing = client.get("/specs/")
    assert listing.status_code == 200 and "0 projects" in listing.text


def test_the_page_is_told_where_the_specs_are():
    assert TestClient(dashboard.app).get("/api/v2/site").json() == {"specs": "/specs/"}


def test_the_website_folder_of_an_installed_package(tmp_path, monkeypatch):
    """An installed package has no checkout above it: the folder was looked for inside the Python
    installation, so /specs was never found. It is ~/.coworker/web there."""
    monkeypatch.delenv("COWORKER_WEB_DIR", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    installed = tmp_path / "venv/lib/python3.12/site-packages/coworker/dashboard/link_specs.py"
    monkeypatch.setattr(link_specs_module, "__file__", str(installed))
    assert link_specs_module.web_dir() == tmp_path / "home/.coworker/web"

    checkout = tmp_path / "checkout"
    (checkout / "web").mkdir(parents=True)
    monkeypatch.setattr(link_specs_module, "__file__", str(checkout / "src/coworker/dashboard/link_specs.py"))
    assert link_specs_module.web_dir() == checkout / "web"

    monkeypatch.setenv("COWORKER_WEB_DIR", str(tmp_path / "chosen"))
    assert link_specs_module.web_dir() == tmp_path / "chosen"


def test_no_spec_pages_are_committed_here():
    ignore = (REPO / "web" / ".gitignore").read_text(encoding="utf-8")
    assert "specs/" in ignore.split()


@pytest.mark.parametrize("path", ["/specs/", "/specs/alpha/", "/specs/alpha/pic.svg", "/specs/alpha/data.xml"])
def test_every_file_of_a_spec_site_is_kept_apart(tmp_path, path):
    """An SVG opened by itself ran its script as a part of the dashboard, with the user's login."""
    (tmp_path / "specs/alpha").mkdir(parents=True)
    for name in ("index.html", "alpha/index.html", "alpha/pic.svg", "alpha/data.xml"):
        (tmp_path / "specs" / name).write_text("<svg/>", encoding="utf-8")
    site = FastAPI()
    dashboard.mount_specs(site, tmp_path)
    response = TestClient(site).get(path)
    assert response.status_code == 200
    assert response.headers["content-security-policy"].startswith("sandbox ")
    assert "allow-same-origin" not in response.headers["content-security-policy"]
