"""Take keys, tokens and passwords out of a text (SDD PIPE-H-L).

The rules are fixed patterns. They find the usual forms and can miss others.
"""
from __future__ import annotations

import re

GONE = "[已删除]"

_WHOLE = re.compile("|".join((
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)",
    r"\bsk-[A-Za-z0-9_-]{16,}",                     # OpenAI, Anthropic, DeepSeek
    r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|glpat-[\w-]{16,})",
    r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b",               # AWS
    r"\bAIza[\w-]{30,}",                            # Google
    r"\bxox[abeoprs]-[\w-]{10,}",                   # Slack
    r"\b[rs]k_(?:live|test)_[A-Za-z0-9]{10,}",      # Stripe
    r"\bhf_[A-Za-z0-9]{20,}",
    r"\beyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]*",           # JWT
)), re.S)
# A name that says secret, then its value. The name may be part of a longer one
# (DB_PASSWORD, x-api-key) and may be quoted. The name is tried only from where
# a run of letters begins: tried from every place in it, a long run with no
# name in it (a hash, base64) took time that grew with the square of its length.
_NAMED = re.compile(
    r"(?i)((?:(?<![\w-])[\w-]*(?:password|passwd|secret|token|api[_-]?key|access[_-]?key|credential)[\w-]*"
    r"|密码|口令|密钥)[\"']?\s*(?:[:=：]|\bis\b|是)\s*)"
    r"(\"[^\"\n]{4,}\"|'[^'\n]{4,}'|[^\s\"',;，。；]{4,})")
_AUTH = re.compile(r"(?i)(\b(?:bearer|basic)\s+)[A-Za-z0-9._~+/=-]{12,}")
_URL = re.compile(r"(://[^\s:/@]+:)[^\s@/]+(@)")


def redact(text: str) -> str:
    text = _WHOLE.sub(GONE, text)
    text = _AUTH.sub(rf"\g<1>{GONE}", text)
    text = _URL.sub(rf"\g<1>{GONE}\g<2>", text)
    return _NAMED.sub(rf"\g<1>{GONE}", text)
