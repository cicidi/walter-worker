"""The Markdown files on this machine's disk behind the tiles of a session's row (analytics-dashboard DSGN-CR).

A browser does not open a file:// address from a page that came over http, so
the server reads the file and sends it as a page, at the moment it is asked.
"""

from __future__ import annotations

import html
import os
import re
from pathlib import Path

from markdown_it import MarkdownIt

from .. import look, project_files

RULES = (project_files.SHARED, project_files.OLD_SHARED, *project_files.PRIVATE_NAMES)  # at the top of a checkout; below docs/ every Markdown file can be read
HEADERS = {"Cache-Control": "no-cache", "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'"}
_FRONT = re.compile(r"\A---\n(.*?)\n---\n", re.S)
# HTML inside a file is shown as text, never run.
_markdown = MarkdownIt("commonmark", {"html": False}).enable(["table", "strikethrough"])

# {c[…]}: a color of look.py by its name.
PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{name}</title><style>
body {{ margin: 0; background: {c[ocean-800]}; color: {c[ink]}; font: 15px/1.6 Inter, "Segoe UI", system-ui, "Noto Sans", "Noto Sans CJK SC", sans-serif; }}
header {{ position: sticky; top: 0; padding: .7rem 1.5rem; background: {c[ocean-700]}; border-bottom: 1px solid {c[line-strong]}; }}
header code {{ color: {c[crayon]}; user-select: all; overflow-wrap: anywhere; background: none; padding: 0; }}
nav {{ display: flex; flex-wrap: wrap; gap: 0 1rem; margin-top: .25rem; font-size: .9rem; }}
main {{ max-width: 62rem; padding: 1rem 1.5rem 4rem; overflow-wrap: anywhere; }}
h1, h2, h3, h4 {{ line-height: 1.3; margin: 1.8em 0 .5em; scroll-margin-top: 5rem; }} h1 {{ margin-top: .5em; }}
h2 {{ border-bottom: 1px solid {c[line]}; padding-bottom: .2em; }}
a {{ color: {c[apricot]}; }} s {{ color: {c[ink-2]}; }}
code, pre {{ font-family: ui-monospace, "JetBrains Mono", "DejaVu Sans Mono", monospace; font-size: .9em; background: {c[ocean-700]}; border-radius: 4px; }}
code {{ padding: .1em .3em; }} pre {{ padding: .8rem 1rem; overflow-x: auto; }} pre code {{ padding: 0; }}
table {{ display: block; max-width: 100%; overflow-x: auto; border-collapse: collapse; margin: 1em 0; }} th, td {{ border: 1px solid {c[line]}; padding: .35rem .6rem; text-align: left; vertical-align: top; }}
th {{ background: {c[ocean-700]}; }} blockquote {{ margin: 1em 0; padding-left: 1rem; border-left: 3px solid {c[clay]}; color: {c[ink-2]}; }}
</style></head><body><header><code>{path}</code>{parts}</header><main>{body}</main></body></html>
"""


def find(checkout: Path, path: str) -> Path | None:
    """The file a path names, when it is one the page may show: the rule files, and Markdown below docs/."""
    top = checkout.resolve()
    file = Path(os.path.normpath(top / path))
    allowed = [top / name for name in RULES]
    if file.suffix != ".md" or not (file in allowed or file.is_relative_to(top / "docs")):
        return None
    real = file.resolve()  # a link must not lead out of the checkout, nor to another kind of file
    return file if real.is_file() and real.is_relative_to(top) and real.suffix == ".md" else None


def _slug(title: str) -> str:
    """The name of a heading in a link, as GitHub makes it."""
    return re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-")


def page(file: Path) -> str:
    text = file.read_text(encoding="utf-8", errors="replace")
    front = _FRONT.match(text)
    tokens = _markdown.parse(text[front.end():] if front else text)
    for opening, inline in zip(tokens, tokens[1:]):
        if opening.type == "heading_open":
            opening.attrSet("id", _slug("".join(t.content for t in inline.children or [])))
    body = _markdown.renderer.render(tokens, _markdown.options, {})
    if front:
        body = f"<pre>{html.escape(front[1])}</pre>" + body
    # A document can have several parts beside its entry file.
    parts = [] if file.name in RULES else sorted(p.name for p in file.parent.glob("*.md"))
    links = "".join(f"<b>{html.escape(name)}</b>" if name == file.name
                    else f'<a href="{html.escape(name)}">{html.escape(name)}</a>' for name in parts)
    return PAGE.format(c=look.PALETTE, name=html.escape(file.name), path=html.escape(str(file)), body=body,
                       parts=f"<nav>{links}</nav>" if len(parts) > 1 else "")
