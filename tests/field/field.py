"""The field test of the feature walter-worker-swarm (IMPL-I): real Claude sessions in a small checkout of their own.

    python tests/field/field.py TST-O TST-P --dry-run    what would happen; starts and makes nothing
    python tests/field/field.py --self-test              everything that needs no Claude
    python tests/field/field.py TST-O --real             one case with real sessions (costs tokens, needs the owner)
    python tests/field/field.py all --real               all cases in one run, with the fewest waits for the owner
    python tests/field/field.py --check /tmp/ww-field-X  judges a run again from its evidence
    python tests/field/field.py --clean [/tmp/ww-field-X] ends what a run started (without a folder: every run's)

Run it with a Python that has this branch installed. pytest does not collect these files: none is named test_*.py.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from world import MODELS, World, worlds

CASES = ("TST-O", "TST-P", "TST-Q", "TST-S", "TST-AI", "TST-AJ", "TST-AK", "TST-AM")


def letters_for(cases: list[str]) -> str:
    """The tasks of the plan. Only TST-Q needs the two that touch the same file; TST-AJ has two slow ones of its own."""
    return "abc" if "TST-Q" in cases else "de" if cases == ["TST-AJ"] else "ab"


def plan_of(cases: list[str]) -> str:
    letters, main = letters_for(cases), [c for c in cases if c != "TST-AJ"]
    steps = [f"Make /tmp/ww-field-…: a git checkout with the feature field-notes, four documents and a plan of {', '.join('IMPL-' + x.upper() for x in letters)}; "
             "a home folder of its own for walter-worker; a local tracker; the branch's hooks in the checkout's settings",
             "Start a tmux server of its own"]
    owner, sessions = ["the folder-trust question of the new checkout: arrow keys to `Yes, I trust this folder`, Enter"], []
    if main:
        steps.append(f"`coworker lead start` in a window ({MODELS['lead']}); it lists the tasks and waits")
        sessions += ["1 lead", f"{len(letters)} teammates"]
        if "TST-AK" in main:
            steps.append("Start a session that asks a question with numbered answers, then twice for permission")
            sessions.append("1 session that asks")
        if "TST-Q" in main:
            steps.append("Type to the lead: work the plan does not have; then a task the hook must refuse")
        steps.append("Type `Go`; each teammate is to send the two marker words of CLAUDE.md and CLAUDE.local.md")
        if "TST-S" in main:
            steps.append("While two teammates run: read the Live page's data and open the page in a browser without a window")
        if "TST-AK" in main:
            steps.append("Open `coworker lead inbox` and wait for the owner; meanwhile give an old mark to the page's entry, with the keys caught before tmux")
            owner.append("the window of `coworker lead inbox`: 2, 1, 1, right arrow, 1")
        if "TST-Q" in main:
            steps += ["Type to teammate impl-c: create a task the hook must refuse", "After IMPL-A is accepted, damage its note, so that the acceptance run fails"]
            sessions[1] = "4 teammates (impl-a-2 is the second for one task)"
        if "TST-AI" in main:
            steps.append(f"Stop (SIGSTOP) the process of impl-{letters[-1]} after its handoff, until the lead has named its pane")
        if {"TST-Q", "TST-AI", "TST-AM"} & set(main):
            steps.append("Follow the team to the lead's acceptance run")
    if "TST-AJ" in cases:
        steps += ["Two slow tasks IMPL-D and IMPL-E; a lead hands them out; kill that lead (SIGKILL) while both teammates work",
                  "Start a new lead: brief, `coworker lead tell`, handoffs, old panes named, second teammates",
                  "Type `Yes, close the old panes you named`; reopen one old teammate; one message each way"]
        sessions += ["2 leads for TST-AJ", "4 teammates for TST-AJ", "1 reopened teammate"]
    steps += ["Judge the evidence, write report.md, end the tmux server. The folder stays"]
    count = sum(int(x.split()[0]) for x in sessions)
    return "\n".join([f"Dry run of {', '.join(cases)}. Nothing is started or made.", "", *(f"{n:2}. {x}" for n, x in enumerate(steps, 1)), "",
                      f"Sessions: {count} ({'; '.join(sessions)}). Models: {', '.join(f'{k} {v}' for k, v in MODELS.items())}.",
                      f"The owner is needed {len(owner)} time(s), if no unplanned prompt comes:", *(f"  - {x}" for x in owner)])


def real(cases: list[str], base: str) -> int:
    from drive import Driver, tell

    world = World.make(letters_for(cases), ask="TST-AK" in cases, base=base)
    tell(f"🚀 {world.root}, tmux server {world.server}. Models: {MODELS}")
    world.serve()
    driver, main = Driver(world), [c for c in cases if c != "TST-AJ"]
    try:
        lead = driver.team(main) if main else None
        if "TST-AJ" in cases and not driver.stopped:
            if lead:
                driver.retire(lead)
            driver.crash()
    except KeyboardInterrupt:
        tell("Stopped from the keyboard. What was seen so far is judged.")
    finally:
        # The tokens of a session are stored when it ends, by its hook or by this import.
        world.coworker("analytics", "import")
        driver.close()
        for line in world.end():
            tell(line)
    return report(world, cases)


def report(world: World, cases: list[str]) -> int:
    from evidence import judge
    found, text = judge(world, cases)
    (world.root / "report.md").write_text(text, encoding="utf-8")
    print(text + f"\nReport: {world.root / 'report.md'}")
    return 1 if any(r.said == "fail" for r in found) else 0


def main() -> int:
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("cases", nargs="*", help=f"{', '.join(CASES)}, or all")
    ask.add_argument("--dry-run", action="store_true", help="show the steps; start nothing")
    ask.add_argument("--real", action="store_true", help="start real Claude sessions")
    ask.add_argument("--self-test", action="store_true", help="try everything that needs no Claude")
    ask.add_argument("--check", metavar="FOLDER", type=Path, help="judge a run again from its evidence")
    ask.add_argument("--clean", metavar="FOLDER", nargs="?", const="", help="end what a run started; its folder stays")
    ask.add_argument("--base", default="/tmp", help="where the test folder is made (default: /tmp)")
    args = ask.parse_args()
    if args.clean is not None:
        folders = [Path(args.clean)] if args.clean else worlds(args.base)
        for folder in folders:
            print(f"{folder}: " + "; ".join(World(folder).end()))
        if not folders:
            print(f"no field test in {args.base}")
        return 0
    if args.self_test:
        import selftest
        return selftest.main()
    names = [c.upper() for c in args.cases]
    cases = list(CASES) if "ALL" in names or (args.check and not names) else [c for c in CASES if c in names]
    if unknown := set(names) - {"ALL", *CASES}:
        ask.error(f"no such case: {', '.join(sorted(unknown))}")
    if not cases:
        ask.error("name a case, or all")
    if args.check:
        return report(World(args.check.resolve()), cases)
    if args.dry_run or not args.real:
        print(plan_of(cases))
        if not args.dry_run:
            print("\nNothing was started. Add --real for the real run.")
        return 0
    return real(cases, args.base)


if __name__ == "__main__":
    sys.exit(main())
