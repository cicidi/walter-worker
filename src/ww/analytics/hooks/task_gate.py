"""Refuse a task that a worktree lead's team may not create (walter-worker-swarm DSGN-H, ARD-AD).

Claude Code runs this for TaskCreated, with the task as JSON on stdin. Exit code 0
lets the task through. Exit code 2 refuses it, and the session gets what stands on
stderr. Only `ww lead start` gives a session this hook (lead.start_argv).

A title passes when it begins with the id of an open task of the feature's
implementation plan while no question of the design blocks, with `lead:`, or with
the number of an issue the lead works on (`issue-170`, skill lead-watch, ARD-AH).
A feature without any plan file has no ids to check, so there every title passes
while no question blocks (ARD-AY).
Unlike the other hooks, an error here refuses.
"""
import json
import re
import sys
from pathlib import Path

# The id ends at a colon, a space, a second number (impl-k-2) or the end of the title.
LABEL = re.compile(r"(impl-[a-z]+(?:-[a-z]+)?)(?:-\d+)?(?=[\s:：]|$)", re.I)
OWN_STEP = re.compile(r"lead[:：]|issue-\d+(?:-\d+)?(?=[\s:：]|$)", re.I)  # neither is in the plan
ASK = "Ask the owner, who changes the plan first; do not rename the task to get it through."


def plan_tasks(folder: Path) -> dict[str, bool]:
    """Every task of the plan's files and whether it is open. ValueError or OSError when the plan cannot be read."""
    from ww.dashboard.spec_progress import _FENCE, _STATUS, _STATUS_BEFORE, _TASK, _TASK_WORDS, _meaning, _sections

    tasks: dict[str, bool] = {}
    for path in sorted(folder.rglob("*.md")):
        try:
            text = path.read_text(encoding="utf-8")
        except ValueError as why:
            raise ValueError(f"{path.name}: {why}") from why
        for found, body in _sections(_FENCE.sub("", text), _TASK):
            said = next((m[1] for form in (_STATUS, _STATUS_BEFORE) for line in body if (m := form.search(line))), None)
            closed = found[2] or _meaning(said, _TASK_WORDS) in ("done", "dropped")
            tasks[found[3]] = tasks.get(found[3], False) or not closed
    if not tasks:
        raise ValueError("it has no task")
    return tasks


def refusal(title: str, cwd: str) -> str:
    """Why a task of this title may not be created by a session in the folder `cwd`; "" when it may."""
    from ww import lead, project_files
    from ww.dashboard.spec_progress import checkout_of, named

    title = title.strip()
    if OWN_STEP.match(title):
        return ""
    checkout = checkout_of(Path(cwd).resolve())
    if not (checkout / ".git").exists():
        return (f"A task is checked against the plan of the checkout the session is in, and {cwd} is in no git checkout. "
                "Go back to the lead's checkout and create the task there.")
    feature = lead.feature_of(checkout)["feature"]
    if not feature:
        return (f"A task is checked against the plan of the checkout's feature, and {project_files.named(checkout)} "
                "is not there or does not name one feature. Ask the owner.")
    plan = (named(checkout, feature) or checkout / "docs" / "features" / feature) / "impl-plan"
    shut = lead.gate(checkout, feature)
    shut = shut and f"{shut}\nAsk the owner and wait."
    if not any(plan.rglob("*.md")):
        return shut
    try:
        tasks = plan_tasks(plan)
    except (OSError, ValueError) as why:
        return f"No task of the plan may be created: the implementation plan in {plan} cannot be read: {why}. Ask the owner."
    label = LABEL.match(title)
    name = label[1].upper() if label else ""
    if not tasks.get(name):
        rule = (f"The plan's task {name} is done or dropped." if name in tasks else
                f"The plan has no task {name}." if name else
                "A task's title begins with the id of an open task of the plan (impl-k, impl-k-2, impl-k: a step), "
                f"or with lead: for a step the lead does itself, or with issue-<number> for an issue "
                f"the lead was told to watch; {title!r} does not.")
        return f"{rule} Open in {plan}: {', '.join(k for k, is_open in tasks.items() if is_open) or 'none'}. {ASK}"
    return shut


def main() -> int:
    try:
        # The coworker this file belongs to, whatever else the interpreter knows.
        sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
        given = json.loads(sys.stdin.buffer.read())
        said = refusal(given["task_subject"], given["cwd"])
    except Exception as why:  # noqa: BLE001 - without an answer from here the task would pass or fail with a traceback
        said = (f"walter-worker's check of new tasks failed, so no task can be created: {type(why).__name__}: {why}. "
                "Tell the owner, who can start the lead without the check: ww lead start --no-task-hook")
    if said:
        print(said, file=sys.stderr)
    return 2 if said else 0


if __name__ == "__main__":
    sys.exit(main())
