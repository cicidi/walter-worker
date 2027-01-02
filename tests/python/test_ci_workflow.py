from pathlib import Path

import yaml


def test_ci_concurrency_cancels_only_superseded_runs_for_the_same_pull_request():
    workflow = Path(__file__).resolve().parents[2] / ".github/workflows/ci.yml"
    concurrency = yaml.safe_load(workflow.read_text(encoding="utf-8")).get("concurrency")

    # PR runs share their PR number. Every push run has its own run ID.
    assert concurrency == {
        "group": "ci-${{ github.event_name }}-${{ github.event.pull_request.number || github.run_id }}",
        "cancel-in-progress": "${{ github.event_name == 'pull_request' }}",
    }
