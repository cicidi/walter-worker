# web

The website this machine's dashboard server offers: the Coworker dashboard and
every project's spec pages, at one address.

| Address | What it shows | Where the files are |
|---|---|---|
| `/` | The home page: one entry for the dashboard, one for the specs | `src/coworker/dashboard/static/index.html` |
| `/dashboard/` | The Coworker dashboard | `src/coworker/dashboard/static/dashboard/` and `static/app/` |
| `/specs/` | A page that lists every project with spec pages | `web/specs/index.html`, written by `link_specs.py` |
| `/specs/<project>/` | That project's spec pages | The project's own `docs/book/html`, through a link |

Every page has a way back, so no address has to be remembered:

| Page | The way back |
|---|---|
| Dashboard | "← Home" above the name in the left column |
| List of projects | "← Home" at the top |
| A project's spec pages | Links in the lower right corner of the window: Home, Specs, Dashboard |

A project's pages are built in the project and know nothing of this site. The
server adds the links as it sends a page; the files are not changed.

The dashboard was at `/` before the home page. A link to one of its pages kept
from then, such as `/#/sessions`, goes on to `/dashboard/#/sessions`.

No project's pages are copied here. `web/specs/<project>` is a link to the
project's `docs/book/html`, so the pages stay with the spec they were built
from, and a rebuild in the project shows at once. `web/specs/` is not committed:
the links are different on every machine.

## Refresh the links

```bash
python3 web/link_specs.py
```

Run it when a project gets its first spec pages, or is moved or removed. It
looks one and two folders deep under `~/project` (`--root` changes that) and
skips linked git worktrees, so each project appears once.

The script does not build a project's pages. A project with specs but no pages
is listed at the foot of `/specs/`.

## Where the server looks

The dashboard serves `web/specs` of the checkout it is installed from. Set
`COWORKER_WEB_DIR` to use another folder. The pages are behind the same
password as the dashboard.
