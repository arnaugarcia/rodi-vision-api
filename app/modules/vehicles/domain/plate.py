from __future__ import annotations

import re

_PLATE_RE = re.compile(
    r"(?<![A-Z0-9])(\d{4})\s*[- ]?\s*([A-Z]{3})(?![A-Z0-9])",
    re.IGNORECASE,
)
_OLD_PLATE_RE = re.compile(
    r"(?<![A-Z0-9])([A-Z]{1,2})\s*[- ]?\s*(\d{4})\s*[- ]?\s*([A-Z]{1,2})(?![A-Z0-9])",
    re.IGNORECASE,
)


def normalize_plate(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "", (value or "").strip()).upper()


def extract_plate_from_text(text: str) -> str | None:
    if not text:
        return None
    upper = text.upper()
    match = _PLATE_RE.search(upper)
    if match:
        return f"{match.group(1)}{match.group(2)}"
    match = _OLD_PLATE_RE.search(upper)
    if match:
        return f"{match.group(1)}{match.group(2)}{match.group(3)}"
    loose = re.search(r"(\d{4}[A-Z]{3})", re.sub(r"[^A-Z0-9]", "", upper))
    return loose.group(1) if loose else None
