"""TST-AF: the feature list of the specification, its copy in the README, and the pictures belong together."""
from __future__ import annotations

import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LIST = ROOT / "docs/features/walter-worker/prd/walter-worker-prd-feature-list.md"
HOW = "See PRD-Y in docs/features/walter-worker/prd/walter-worker-prd-feature-list.md."


def features(path: Path) -> dict[str, tuple[str, str]]:
    """Each feature of the file's list: what it does, and the name of its picture."""
    found = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        picture = re.search(r"pic/features/([\w-]+)\.png", line)
        if line.startswith("| **") and picture:
            name, what = (cell.strip() for cell in line.split("|")[1:3])
            found[name.strip("*")] = (what, picture[1])
    return found


def test_the_readme_shows_the_list_of_the_specification():
    assert features(LIST), "the list is empty"
    assert list(features(ROOT / "README.md").items()) == list(features(LIST).items()), HOW


def test_every_area_has_a_feature_in_the_list():
    areas = {p.parents[1] for p in ROOT.glob("docs/features/**/prd/*.md") if p.parents[1].name not in ("walter-worker", "ui")}
    linked = {(LIST.parent / link).resolve() for link in re.findall(r"\]\(([^)#]+\.md)", LIST.read_text(encoding="utf-8"))}
    missing = sorted(a.name for a in areas if not any(a in link.parents for link in linked))
    assert not missing, f"no feature of these areas is in the list: {missing}. {HOW}"


def test_every_feature_has_a_picture_that_can_be_drawn_again():
    named = [picture for _, picture in features(LIST).values()]
    assert sorted(named) == sorted(p.stem for p in (ROOT / "pic/features").iterdir()), HOW
    spec = importlib.util.spec_from_file_location("feature_pictures", ROOT / "scripts/feature_pictures.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    assert sorted(named) == sorted(script.ALL), HOW
