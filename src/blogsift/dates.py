from __future__ import annotations

import re
from datetime import datetime
from email.utils import parsedate_to_datetime

from .errors import UsageError

DATE_FORMATS = ("%Y-%m-%d", "%B %d, %Y", "%b %d, %Y", "%d %B %Y", "%d %b %Y", "%Y/%m/%d")
ISO_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")


def norm_date(s: str | None) -> str:
    """Normalize assorted date spellings to YYYY-MM-DD; return "" when unrecognized."""
    s = re.sub(r"\s+", " ", (s or "")).strip()
    if not s:
        return ""
    s = re.sub(r"\bSept\b", "Sep", s)  # "Sept 28, 2026": %b only accepts "Sep"
    m = re.match(r"(\d{4}-\d{2}-\d{2})", s)
    if m:
        return m.group(1)
    try:
        return parsedate_to_datetime(s).strftime("%Y-%m-%d")
    except Exception:  # noqa: BLE001
        pass
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except Exception:  # noqa: BLE001
            continue
    return ""


def today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def require_day(value: str | None, flag: str = "--since") -> str | None:
    """Dates are compared as strings, so anything but YYYY-MM-DD would silently misjudge."""
    if value is None:
        return None
    if not ISO_DAY.fullmatch(value):
        raise UsageError(f"{flag} must be YYYY-MM-DD, got {value!r}")
    return value
