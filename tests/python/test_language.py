"""output.language: one setting for the language of what the model writes, and no prompt that names one (core-cli TST-BA)."""
from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

import ww
from ww import language, settings

SOURCE = Path(ww.__file__).parent
FIXED = re.compile(r"\bin (?:Simplified )?Chinese\b|\bin English\b|用中文|用英文")
#: A skill's name is English in every language, because it is typed as a command; and how long a text is depends on it.
#: The report of `ww task run` is no text for the user: it goes into an issue, and those are in English (walter-worker-swarm ARD-BJ).
NAMES = ("a short name in English", "100 to 200 characters in Chinese",
         "End with a short report in English, whatever language the task or your settings use: ")


def _strings(path: Path):
    """The strings of a file, without the docstrings and the help of a setting."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    docs = {id(n.body[0].value) for n in ast.walk(tree)
            if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            and n.body and isinstance(n.body[0], ast.Expr)}
    return [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs]


def test_no_prompt_names_a_fixed_language():
    found = []
    for path in SOURCE.rglob("*.py"):
        for text in _strings(path):
            for name in NAMES:
                text = text.replace(name, "")
            found += [(path.name, m[0]) for m in FIXED.finditer(text)]
    assert found == []


def test_the_prompt_takes_the_setting_or_the_language_of_the_user():
    assert language.for_prompt() == "the language most of the user's messages are written in"
    settings.set_user("output.language", "Japanese")
    assert language.for_prompt() == "Japanese"


@pytest.mark.parametrize("chosen, text, chinese", [
    ("", "", False),
    ("", "Fix the cart, please", False),
    ("", "把 README.md 里的 skill 名字改掉", True),
    ("English", "把名字改掉", False),
    ("Simplified Chinese", "Fix the cart", True),
    ("中文", "Fix the cart", True),
    ("zh-CN", "Fix the cart", True),
    ("Japanese", "把名字改掉", False),
])
def test_text_that_no_model_writes(chosen, text, chinese):
    if chosen:
        settings.set_user("output.language", chosen)
    assert language.chinese(text) is chinese


def test_a_project_cannot_set_it():
    """It is put into prompts, and a cloned repository must not write there."""
    assert next(key for key in settings.KEYS if key.name == "output.language").user_only
