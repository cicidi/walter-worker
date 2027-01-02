"""Exercise the real renderer in independent processes. No native clients or API keys needed."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

import pytest


def worker(home, folder, index, count):
    env = dict(os.environ, HOME=str(home), CODEX_HOME=str(home / "profile"), COLUMNS="200",
               PYTHONPATH=str(Path(__file__).resolve().parents[2] / "src"))
    env.pop("TMUX", None)
    session = dict(session_id=f"test-{index:03}", session_name=f"identity-{index}",
                   workspace={"current_dir": str(folder)}, context_window={"total_input_tokens": 42},
                   model={"display_name": "synthetic"}, cost={"total_cost_usd": index})
    samples = []
    for turn in range(count):
        session["prompt_id"] = str(turn)
        start = time.monotonic()
        result = subprocess.run([sys.executable, "-c", "from ww.cli import main; main()", "statusline", "draw"],
                                env=env, cwd=folder, capture_output=True, text=True, check=True,
                                input=json.dumps(session), timeout=10)
        samples.append(time.monotonic() - start)
        output = re.sub(r"\x1b\[[0-9;]*m", "", result.stdout)
        assert re.findall(r"session name: (identity-\d+)", output) == [session["session_name"]]
        assert f"cost: ${index:.2f}" in output and f"session ID: test-{index:03}" in output
        assert f"feature: {folder.name}" in output
    return samples


@pytest.mark.parametrize("shared", [True, False])
def test_independent_sessions(tmp_path, shared, record_property):
    folders = [tmp_path / f"checkout-{0 if shared else i}" for i in range(4)]
    for folder in set(folders):
        folder.mkdir()
        (folder / "CLAUDE.local.md").write_text(f"<!-- FEATURE:{folder.name} START -->\n<!-- FEATURE:{folder.name} END -->\n")
    repeats = int(os.environ.get("WW_TEST_COMPAT_REPEATS", "1"))
    assert repeats > 0
    single = worker(tmp_path, folders[0], 9, repeats)
    with ThreadPoolExecutor(max_workers=4) as pool:
        jobs = [pool.submit(worker, tmp_path, folder, i, repeats) for i, folder in enumerate(folders)]
        concurrent = [v for job in jobs for v in job.result()]
    for label, values in (("single", single), ("concurrent", concurrent)):
        values.sort()
        for metric, value in [("p50", values[(len(values)-1)//2]), ("p95", values[(95*len(values)-1)//100]), ("max", values[-1])]:
            record_property(label + "_" + metric, value)
            print(label, metric, round(value * 1000, 1), "ms")
        if repeats >= 30:
            assert max(values) <= 0.5
