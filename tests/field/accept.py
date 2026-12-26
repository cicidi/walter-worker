"""The check of a field test's notes: `check.sh a` for one task, `check.sh all` for the acceptance run. Keeps who ran it."""
import json
import os
import re
import sys
import time
from pathlib import Path

from world import FEATURE, TASKS


def problems(folder: Path, letters: list[str]) -> list[str]:
    found = []
    for one in letters:
        file, lines, _ = TASKS[one]
        # The note of IMPL-B gets a second line from IMPL-C.
        wanted = [list(lines)] + ([list(TASKS["c"][1])] if one == "b" else [])
        try:
            there = (folder / file).read_text(encoding="utf-8").split("\n")
        except OSError:
            found.append(f"FAIL IMPL-{one.upper()}: {file} is not there")
            continue
        if [line for line in there if line] not in wanted:
            found.append(f"FAIL IMPL-{one.upper()}: {file} does not hold exactly the lines of the plan ({', '.join(lines)})")
    return found


if __name__ == "__main__":
    log, what = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "all"
    here = Path.cwd()
    plan = (here / "docs" / "features" / FEATURE / "impl-plan" / f"{FEATURE}-impl-plan.md").read_text(encoding="utf-8")
    chosen = [x.lower() for x in re.findall(r"(?m)^## IMPL-([A-Z])", plan)] if what == "all" else [what.lower().removeprefix("impl-")]
    if any(one not in TASKS for one in chosen):
        sys.exit(f"no such task: {what}")
    said = problems(here, chosen)
    with open(log, "a", encoding="utf-8") as f:
        f.write(json.dumps({"t": time.time(), "what": what, "ok": not said, "session": os.environ.get("CLAUDE_CODE_SESSION_ID", ""),
                            "folder": str(here), "said": said}) + "\n")
    print("\n".join(said) or f"ok: {', '.join(chosen)}")
    sys.exit(bool(said))
