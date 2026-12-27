"""Link every project's spec site into the website folder and write the page that lists them.

A project's spec pages stay where its builder writes them, in
<project>/docs/book/html. Nothing is copied: for each project specs/<name> in
the website folder becomes a link to that folder, and specs/index.html lists
them. The dashboard serves that folder at /specs (web/README.md) and runs this
each time /specs/ is opened.

By hand, without the server: python -m coworker.dashboard.link_specs
"""

from __future__ import annotations

import argparse
import html
import os
from datetime import datetime
from pathlib import Path

from .. import look, settings
from .spec_progress import BUILT_S

SITE = Path("docs/book/html")
FEATURES = Path("docs/features")


def web_dir() -> Path:
    """The website folder: where the links to each project's spec pages are kept.

    The setting dashboard.web_dir (COWORKER_WEB_DIR) when set. Else the web/
    folder of the checkout this runs from, and for an installed package, which
    has no checkout above it, ~/.coworker/web.
    """
    chosen = settings.chosen_path("dashboard.web_dir")
    if chosen:
        return chosen
    checkout = Path(__file__).resolve().parents[3] / "web"
    return checkout if checkout.is_dir() else Path.home() / ".coworker" / "web"


def is_linked_worktree(repo: Path) -> bool:
    """A linked git worktree has a .git file; a main checkout has a .git folder."""
    return (repo / ".git").is_file()


def _newest_spec(repo: Path) -> float:
    times = [p.stat().st_mtime for p in (repo / FEATURES).rglob("*.md") if "raw" not in p.parts]
    return max(times, default=0.0)


def _has_specs(repo: Path) -> bool:
    try:
        return (repo / FEATURES).is_dir() and not is_linked_worktree(repo)
    except OSError:
        return False  # a folder this user may not read, such as a database's own


def projects(root: Path) -> list[Path]:
    """The main checkouts under root, one or two folders deep, that have specs."""
    return sorted(p for p in [*root.glob("*"), *root.glob("*/*")] if _has_specs(p))


def discover(root: Path) -> tuple[list[dict], list[str]]:
    """Projects under root, one or two folders deep: those with spec pages, and the names of those with specs only."""
    built, unbuilt, names = [], [], set()
    for repo in projects(root):
        name = repo.name if repo.name not in names else f"{repo.parent.name}-{repo.name}"
        names.add(name)
        index = repo / SITE / "index.html"
        if not index.is_file():
            unbuilt.append(name)
            continue
        version = repo / SITE / "build-version.txt"
        built.append({
            "name": name,
            "site": repo / SITE,
            "features": sum(1 for p in (repo / FEATURES).iterdir() if p.is_dir()),
            "build": version.read_text(encoding="utf-8").strip() if version.is_file() else "",
            "updated": datetime.fromtimestamp(index.stat().st_mtime).strftime("%Y-%m-%d %H:%M"),
            "stale": _newest_spec(repo) > index.stat().st_mtime + BUILT_S,
        })
    return built, unbuilt


def link(out: Path, projects: list[dict]) -> None:
    """Make out/<name> a link to each project's pages; drop links no project has any more."""
    out.mkdir(parents=True, exist_ok=True)
    wanted = {p["name"]: p["site"] for p in projects}
    for entry in out.iterdir():
        if entry.is_symlink() and entry.name not in wanted:
            entry.unlink()
    for name, site in wanted.items():
        entry = out / name
        if entry.is_symlink():
            if Path(os.readlink(entry)) == site:
                continue
            entry.unlink()
        elif entry.exists():
            raise SystemExit(f"{entry} exists and is not a link; move it away and run again")
        entry.symlink_to(site, target_is_directory=True)


# {c[…]}: a color of look.py by its name.
PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Specs · walter-worker</title>
<link rel="icon" href="data:,">
<style>
  body {{ margin: 0; padding: 2.5rem 3rem; background: {c[ocean-800]}; color: {c[ink]};
         font: 16px/1.5 Inter, "Segoe UI", system-ui, sans-serif; }}
  a {{ color: {c[clay]}; }}
  h1 {{ font: 2rem "Iowan Old Style", Palatino, serif; margin: 1rem 0 0.25rem; }}
  p {{ color: {c[ink-2]}; max-width: 46rem; }}
  .cards {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(17rem, 1fr)); gap: 1rem; margin: 1.5rem 0; }}
  .card {{ display: block; padding: 1rem 1.25rem; border: 1px solid {c[line-strong]}; border-radius: 6px;
           background: {c[ocean-700]}; color: inherit; text-decoration: none; }}
  .card:hover, .card:focus {{ border-color: {c[clay]}; }}
  .card h2 {{ margin: 0 0 0.35rem; font-size: 1.15rem; color: {c[clay]}; }}
  .card span {{ display: block; color: {c[ink-2]}; font-size: 0.9rem; }}
  .card .stale {{ color: {c[crayon]}; }}
</style>
</head>
<body>
<a href="/">&larr; Home</a>
<h1>Specs</h1>
<p>{count} projects. Each card opens that project's own pages, in its <code>docs/book/html</code> folder.</p>
<div class="cards">
{cards}
</div>
{unbuilt}
</body>
</html>
"""


def render(projects: list[dict], unbuilt: list[str]) -> str:
    cards = "\n".join(
        f'<a class="card" href="{html.escape(p["name"])}/index.html"><h2>{html.escape(p["name"])}</h2>'
        f'<span>{p["features"]} feature{"" if p["features"] == 1 else "s"}'
        f'{" · build " + html.escape(p["build"]) if p["build"] else ""}</span>'
        f'<span>pages built {p["updated"]}</span>'
        + ('<span class="stale">a spec changed after the pages were built</span>' if p["stale"] else "")
        + "</a>"
        for p in projects
    )
    missing = (
        f"<p>Specs with no pages built yet: {html.escape(', '.join(unbuilt))}.</p>" if unbuilt else ""
    )
    return PAGE.format(c=look.PALETTE, count=len(projects), cards=cards, unbuilt=missing)


def main() -> None:
    parser = argparse.ArgumentParser(description="Link every project's spec site into the website folder.")
    parser.add_argument("--root", type=Path, default=settings.path("dashboard.projects_root"), help="folder that holds the projects")
    parser.add_argument("--out", type=Path, default=web_dir() / "specs", help="folder for the links and the home page")
    args = parser.parse_args()
    projects, unbuilt = discover(args.root.resolve())
    link(args.out, projects)
    (args.out / "index.html").write_text(render(projects, unbuilt), encoding="utf-8")
    for p in projects:
        print(f"linked  {p['name']:28} -> {p['site']}{'  (pages out of date)' if p['stale'] else ''}")
    for name in unbuilt:
        print(f"no pages {name}")


if __name__ == "__main__":
    main()
