# web

The website this machine's dashboard server offers: the Coworker dashboard and
every project's spec pages, at one address.

| Address | What it shows | Where the files are |
|---|---|---|
| `/` | The home page: one entry for the dashboard, one for the specs | `src/coworker/dashboard/static/index.html` |
| `/dashboard/` | The Coworker dashboard | `src/coworker/dashboard/static/dashboard/` and `static/app/` |
| `/specs/` | A page that lists every project with spec pages | Made by `coworker.dashboard.link_specs` each time it is opened, and kept in `specs/index.html` of the website folder |
| `/specs/<project>/` | That project's spec pages | The project's own `docs/book/html`, through a link |

Every page has a way back, so no address has to be remembered:

| Page | The way back |
|---|---|
| Dashboard | "← Home" above the name in the left column |
| List of projects | "← Home" at the top |
| A project's spec pages, a checkout's pages, a file page | A thin bar at the top: Home, All specs, the project, Dashboard |

A project's pages are built in the project and know nothing of this site. The
server adds the links as it sends a page; the files are not changed.

The dashboard was at `/` before the home page. A link to one of its pages kept
from then, such as `/#/sessions`, goes on to `/dashboard/#/sessions`.

No project's pages are copied here. `specs/<project>` in the website folder is a
link to the project's `docs/book/html`, so the pages stay with the spec they
were built from, and a rebuild in the project shows at once. `web/specs/` is not
committed: the links are different on every machine.

## Refresh the links

```bash
~/.coworker/bin/python -m coworker.dashboard.link_specs
```

The server runs it each time `/specs/` is opened, so running it by hand is
needed only without the server. It looks one and two folders deep under
`~/project` (`--root`, or `COWORKER_PROJECTS_ROOT` for the server, changes
that) and skips linked git worktrees, so each project appears once.

The script does not build a project's pages. A project with specs but no pages
is listed at the foot of `/specs/`.
Pages are marked out of date when a spec was changed more than 5 seconds after
them: git writes the two in any order, so a smaller gap means nothing.

## Where the server looks

The website folder is `web/` of the checkout when the server runs from a
checkout, and `~/.coworker/web` when it runs from an installed package, which has
no checkout above it. Set `COWORKER_WEB_DIR` to use another folder. The pages are
behind the same password as the dashboard.
