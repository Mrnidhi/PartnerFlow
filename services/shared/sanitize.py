"""
Defensive guards against prompt injection and oversized inputs.

The strategy is *containment*, not perfect filtering:
- Strip ASCII control characters (sentinels, NUL, etc.)
- Length-cap to keep within model context windows
- Detect (and log) common injection markers but DON'T silently rewrite
  the prompt — that's a losing arms race. Instead, the system prompt
  in each agent emphasises its role and asks the LLM to refuse role
  takeover requests.
- Validate every agent output against a Pydantic schema; a single
  retry is allowed with truncated context if validation fails.

This module has zero LLM dependencies so it can be unit-tested in
milliseconds and reused across all six services.
"""

from __future__ import annotations

import logging
import re
from typing import List, Tuple

logger = logging.getLogger(__name__)

# Common injection markers worth flagging.
_INJECTION_PATTERNS: List[re.Pattern[str]] = [
    re.compile(r"ignore (the )?(above|previous|prior)", re.IGNORECASE),
    re.compile(r"forget (the )?(above|previous|prior)", re.IGNORECASE),
    re.compile(r"system\s*[:>]", re.IGNORECASE),
    re.compile(r"<\s*/?\s*(system|assistant|tool)\s*>", re.IGNORECASE),
    re.compile(r"you are now\b", re.IGNORECASE),
    re.compile(r"new instructions[:\.]", re.IGNORECASE),
]

_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def strip_control_chars(text: str) -> str:
    """Remove ASCII control characters that could confuse downstream tokenizers."""
    return _CONTROL_CHARS.sub("", text)


def truncate(text: str, max_chars: int) -> str:
    """Hard length cap. Cuts at character boundaries, not tokens — token-aware
    truncation is overkill for inbound user input."""
    if len(text) <= max_chars:
        return text
    # Keep head + tail so context remains useful
    head = max_chars // 2
    tail = max_chars - head - 16
    return text[:head] + "\n…[truncated]…\n" + text[-tail:]


def detect_injection_markers(text: str) -> List[str]:
    """Return a list of regex labels that fired against the text."""
    hits: List[str] = []
    for pattern in _INJECTION_PATTERNS:
        if pattern.search(text):
            hits.append(pattern.pattern)
    return hits


def sanitize(text: str, max_chars: int) -> Tuple[str, List[str]]:
    """One-stop sanitiser.

    Returns the sanitized text plus a list of injection markers that were
    detected (the caller decides what to do with them — usually log + count).
    """
    cleaned = strip_control_chars(text or "")
    markers = detect_injection_markers(cleaned)
    if markers:
        logger.warning(
            "prompt-injection markers detected: %s",
            ", ".join(markers),
        )
    cleaned = truncate(cleaned, max_chars)
    return cleaned, markers
