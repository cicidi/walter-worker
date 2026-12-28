"""Take keys, tokens and passwords out of a text (SDD PIPE-H-L).

The rules are fixed patterns. They find the usual forms and can miss others.
"""
from __future__ import annotations

import re

GONE = "[已删除]"

_WHOLE = re.compile("|".join((
    r"-----BEGIN [A-Z ]*PRIVATE KEY(?: BLOCK)?-----.*?(?:-----END [A-Z ]*PRIVATE KEY(?: BLOCK)?-----|\Z)",
    r"\bsk-[A-Za-z0-9_-]{16,}",                     # OpenAI, Anthropic, DeepSeek
    r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|glpat-[\w-]{16,})",
    r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b",               # AWS
    r"\b(?:AIza[\w-]{30,}|GOCSPX-[\w-]{20,}|ya29\.[\w-]{20,})",  # Google
    r"\b(?:xox[abeoprs]|xapp)-[\w-]{10,}|\bhooks\.slack\.com/services/[\w/]{20,}",  # Slack
    r"\b[rs]k_(?:live|test)_[A-Za-z0-9]{10,}",      # Stripe
    r"\b(?:hf|npm)_[A-Za-z0-9]{20,}",
    r"\bSG\.[\w-]{16,}\.[\w-]{16,}",               # SendGrid
    r"\b\d{8,10}:[A-Za-z0-9_-]{35}\b",             # Telegram
    r"\beyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]*",           # JWT
)), re.S)
_WORD = r"password|passwd|passphrase|secret|token|api[_-]?key|access[_-]?key|private[_-]?key|credential"
# A name that says secret, then its value. The name may be part of a longer one
# (DB_PASSWORD, x-api-key) and may be quoted. The name is tried only from where
# a run of letters begins: tried from every place in it, a long run with no
# name in it (a hash, base64) took time that grew with the square of its length.
# For the same reason a look ahead finds the word, and the run is then taken once.
_IN = r"(?:[^\W是为為]|-)"  # 是 ends a name: Chinese has no space there
_NAME = rf"(?:(?<![^\W是为為])(?<!-)(?={_IN}*(?:{_WORD})){_IN}+|(?<![\w-])pwd(?=\s?[:=]\s?[^\s/~.])|密[码碼钥鑰]|口令)"
# In quotes, which a stored tool call holds with a backslash before them; else up to a space or a quote.
_VALUE = (r"(\"(?:\\.|[^\"\\\n]){4,}\"|'(?:\\.|[^'\\\n]){4,}'"
          r"|(?P<q>\\+[\"'])(?:(?!\\*[\"'])[^\n]){4,}(?P=q)"
          r"|(?:[^\s\"'\\，。；]|\\(?![\"'\\])){4,})")
_NAMED = re.compile(
    rf"(?i)({_NAME}(?:\\*[\"'])?\s*(?:=>|[:=：]|\bis\b|是|为|為)\s*(?:\*\*\s*)?"
    rf"|(?<![\w-])--(?=[\w-]*(?:{_WORD}))[\w-]+\s+"    # --password <value>
    r"|密[码碼钥鑰]\s+(?=[!-~]*\d))" + _VALUE)
# A count of tokens and the name of a variable are no secrets.
_COUNT = re.compile(r"[\"'\\]*\d[\d.,]*\W*")
_VARIABLE = re.compile(r"[\"'\\]*\$(?:[A-Z_][A-Z0-9_]*|\{[A-Z_][A-Z0-9_]*\})\W*")
_TAG = re.compile(rf"(?i)(<(?=[\w.:-]*(?:{_WORD}))[\w.:-]+>)[^<>\n]{{4,}}")
_AUTH = re.compile(r"(?i)(\b(?:bearer|basic)\s+)[A-Za-z0-9._~+/=-]{12,}"
                   r"|(\bauthorization[\"'\\]*\s*[:=]\s*[\"'\\]*(?:bearer|basic|token)\s+)[^\s\"'\\]+"
                   r"|(\b(?:set-)?cookie:\s*)[^\n\"'\\]+")
_URL = re.compile(r"(://[^\s:/@]*:)[^\s/]+(@)")
_CURL = re.compile(r"(\bcurl\s(?:[^\n]{0,200}?\s)?(?:-u|--user)[\s=]+[\"'\\]*[^\s:\"']+:)[^\s\"'\\]+")


def _named(found: re.Match) -> str:
    value = found[0][len(found[1]):]
    plain = _VARIABLE.fullmatch(value) or "tokens" in found[1].lower() and _COUNT.fullmatch(value)
    return found[0] if plain else found[1] + GONE


def redact(text: str) -> str:
    text = _WHOLE.sub(GONE, text)
    text = _AUTH.sub(lambda m: (m[1] or m[2] or m[3]) + GONE, text)
    text = _URL.sub(rf"\g<1>{GONE}\g<2>", text)
    text = _CURL.sub(rf"\g<1>{GONE}", text)
    text = _TAG.sub(_named, text)
    return _NAMED.sub(_named, text)
