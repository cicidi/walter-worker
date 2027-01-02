"""Check normalized observations from a private four-client run. Missing observations block release."""
import json
from pathlib import Path
import sys

HOSTS = ("claude-code", "codex", "opencode", "cursor-agent")
# Keys are observations of the same synthetic workload, after normalizing native names and IDs.
# Preserve ordered event IDs in lists so missing, duplicated and misrouted events are detectable.
REQUIRED = {
    "install": "fresh reinstall upgrade trust_changed broken_config uninstall retained_data",
    "context": "rules local_override worktree_a worktree_b switch resume handoff",
    "hooks": "start prompt pre post allow reject expired duplicate out_of_order interrupt resume stop end",
    "footer": "workspace usage repository session styles narrow wide offline stale",
    "analytics": "messages calls duration errors edits input output cache cost retry midnight",
    "web": "working waiting idle complete ended empty slow disconnected reconnect navigate_away answer",
    "terminal": "working waiting idle complete ended resize switch answer approval",
    "history": "search resume summary memory handoff assign review denied",
    "skills": "public imported opt_in discovery startup dependencies execute mcp retry offline",
    "concurrency": "shared_checkout worktrees separate_repos slow_client crashed_client lock replay recovery",
}


def check(run):
    problems = []
    expected = run.get("expected", {})
    hosts = run.get("observations", {})
    for host in HOSTS:
        result = hosts.get(host, {})
        if not result.get("version") or not run.get("revision") or result.get("revision") != run["revision"]:
            problems.append(f"BLOCKED {host} version or revision")
        for group, cases in REQUIRED.items():
            for case in cases.split():
                key = f"{group}.{case}"
                actual = result.get(key)
                if key not in expected or not isinstance(actual, dict) or not actual.get("source") or "value" not in actual:
                    problems.append(f"BLOCKED {host} {key}")
                elif json.dumps(actual["value"], sort_keys=True, allow_nan=False) != json.dumps(expected[key], sort_keys=True, allow_nan=False):
                    problems.append(f"FAIL {host} {key}")
    return problems


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python tests/compatibility/native.py private-run.json")
    problems = check(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
    for problem in problems:
        print(problem)
    sys.exit(bool(problems))
