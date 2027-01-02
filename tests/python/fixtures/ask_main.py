"""`ww` as a program of its own, with the constants changed that a test names in WW_ASK_TEST."""
import importlib
import json
import os
from pathlib import Path

for dotted, value in json.loads(os.environ.pop("WW_ASK_TEST")).items():
    module, _, name = dotted.rpartition(".")
    setattr(importlib.import_module(module), name, Path(value) if name.endswith("_TMP") else value)
os.environ.pop("PYTHONPATH", None)

from ww.start import main  # noqa: E402

main()
