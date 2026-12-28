"""The older name of the package `ww` (walter-worker DSGN-L).

Hooks of an earlier plugin version, services and the entry of the memory server run `python -m coworker.<module>`.
`coworker` and each `coworker.<module>` are the module of `ww` itself: one object under both names, loaded once.
No other file belongs in this folder, and nothing of ours imports it.
"""
import sys
from importlib import import_module
from importlib.machinery import ModuleSpec
from importlib.util import find_spec

import ww


def _of_ww(name: str) -> str:
    return "ww" + name[len("coworker"):]


class _OldName:
    """Finds and loads `coworker.<module>`."""

    @staticmethod
    def find_spec(name, path=None, target=None):
        real = find_spec(_of_ww(name)) if name.startswith("coworker.") else None
        if real is None:
            return None
        spec = ModuleSpec(name, _OldName, origin=real.origin)
        spec.submodule_search_locations = real.submodule_search_locations
        spec.has_location = real.has_location  # `python -m` takes __file__ from here
        return spec

    @staticmethod
    def create_module(spec):
        return None

    @staticmethod
    def exec_module(module):
        # The import system takes what is in sys.modules after this. So the real module never gets the spec of the
        # older name, and keeps its own __spec__ and __loader__.
        sys.modules[module.__name__] = import_module(_of_ww(module.__name__))

    @staticmethod
    def get_code(name):
        """What `python -m coworker.<module>` runs."""
        real = _of_ww(name)
        return find_spec(real).loader.get_code(real)


# Before the finder of files, which would load the file of the module a second time under the older name.
sys.meta_path.insert(0, _OldName)
sys.modules[__name__] = ww
