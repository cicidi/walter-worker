"""The known data of the browser tests, for the dashboard in the terminal."""
import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location("browser_board", Path(__file__).parents[1] / "browser" / "conftest.py")
_browser = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_browser)
board = _browser.board
