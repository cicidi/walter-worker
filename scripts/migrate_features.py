#!/usr/bin/env python3
"""Move ~/.ww/initiatives/ to ~/.ww/features/.

The initiative->feature rename changed the directory name only: no YAML key
ever mentioned "initiative", so file contents move verbatim. Raw filesystem
moves are used rather than a FeatureConfig load/save round-trip, because the
model does not define every key in the wild (for example `llm_effort`) and a
round-trip would silently drop the ones it does not know.

Dry-run by default; pass --apply to perform the move.

Usage:  python3 scripts/migrate_features.py [--apply]

Deprecated, remove after 0.2.0 together with LEGACY_FEATURES_DIR in
src/coworker/config.py.
"""
import argparse
import importlib.util
import shutil
import sys
from pathlib import Path

# This script runs without the package, so it takes the one place for our folder's name by its path.
_spec = importlib.util.spec_from_file_location("places", Path(__file__).resolve().parents[1] / "src/coworker/places.py")
places = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(places)

GLOBAL_DIR = places.folder()
LEGACY = GLOBAL_DIR / "initiatives"
TARGET = GLOBAL_DIR / "features"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--apply",
        action="store_true",
        help="perform the move (default is a dry run)",
    )
    args = ap.parse_args()

    if not LEGACY.exists():
        print(f"nothing to do: {LEGACY} does not exist")
        return 0

    if TARGET.exists():
        print(f"refusing to move: {TARGET} already exists.")
        print("Resolve manually so the two trees are not silently merged.")
        return 1

    entries = sorted(LEGACY.iterdir())
    verb = "MOVING" if args.apply else "WOULD MOVE"
    print(f"{verb} {LEGACY} -> {TARGET}\n")
    for p in entries:
        kind = "dir" if p.is_dir() else "file"
        print(f"  [{kind}] {p.name}")

    if not args.apply:
        print(f"\n{len(entries)} entries. Re-run with --apply to perform the move.")
        return 0

    shutil.move(str(LEGACY), str(TARGET))
    print(f"\nmoved {len(entries)} entries to {TARGET}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
