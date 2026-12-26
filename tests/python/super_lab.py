"""Where a checkout of the-super-lab is, for the tests that read its skills."""
import os
from pathlib import Path


def super_lab_dir() -> Path:
    """$THE_SUPER_LAB_DIR, else the usual folder, else the one `coworker feature start` makes."""
    if named := os.environ.get("THE_SUPER_LAB_DIR"):
        return Path(named)
    usual = Path.home() / "project" / "the-super-lab"
    beside = Path.home() / "project" / "the-super-lab-worktrees" / "the-super-lab"
    return beside if beside.is_dir() and not usual.is_dir() else usual
