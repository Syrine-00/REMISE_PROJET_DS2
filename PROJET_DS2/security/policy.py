"""
security/policy.py
==================
Single source of truth for security allow-lists and PII redaction.

All modules (schemas, executor, GUI) import from here so policy
changes propagate everywhere automatically.
"""

import re
import copy
from typing import Any, Dict, List

# ── Allow-lists ────────────────────────────────────────────────────────────────
ALLOWED_PATHS: List[str] = [
    r"^data_synthetic/.*\.csv$",
]

ALLOWED_HOSTS: List[str] = [
    "open-meteo.com",
    "api.example.tunisia",
]

# ── Path / host validators ─────────────────────────────────────────────────────
def is_path_allowed(path: str) -> bool:
    """Return True iff *path* matches one of the ALLOWED_PATHS patterns."""
    return any(re.match(pattern, path) for pattern in ALLOWED_PATHS)


def is_host_allowed(url: str) -> bool:
    """Return True iff the host part of *url* is in ALLOWED_HOSTS."""
    import urllib.parse
    parsed = urllib.parse.urlparse(url)
    return parsed.netloc in ALLOWED_HOSTS


# ── PII redaction ──────────────────────────────────────────────────────────────
# Fields whose values should be masked in logs / GUI output.
_PII_FIELD_PATTERNS: List[str] = [
    r"(?i)(password|passwd|secret|token|api[_-]?key|credential|auth)",
]

_REDACTED = "***REDACTED***"


def redact_pii(data: Any, depth: int = 0) -> Any:
    """
    Recursively walk *data* (dict / list / scalar) and replace values
    whose key matches a PII pattern with ***REDACTED***.

    Returns a deep copy — the original is never mutated.
    """
    if depth > 10:           # guard against extremely deep structures
        return data
    if isinstance(data, dict):
        out: Dict[str, Any] = {}
        for k, v in data.items():
            if any(re.search(pat, str(k)) for pat in _PII_FIELD_PATTERNS):
                out[k] = _REDACTED
            else:
                out[k] = redact_pii(v, depth + 1)
        return out
    if isinstance(data, list):
        return [redact_pii(item, depth + 1) for item in data]
    return data
