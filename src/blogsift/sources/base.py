from __future__ import annotations

from dataclasses import dataclass

from ..dates import now_str
from ..urls import slug_of


@dataclass
class ScanResult:
    new: int
    unverified: int = 0
    latest: str = ""
    note: str = ""


class Source:
    """A source type (`source_type` in platform JSON). Third-party sources can register
    through the `blogsift.sources` entry-point group with a subclass of this."""

    type = ""
    paid = False

    def list(self, app, pf: dict, opts) -> None:
        raise NotImplementedError

    def scan(self, app, pf: dict, since: str, opts) -> ScanResult:
        raise NotImplementedError

    def fetch(self, app, pf: dict, opts) -> int:
        raise NotImplementedError

    def fetch_url(self, app, pf: dict, url: str, opts, from_info: dict | None) -> dict:
        raise NotImplementedError(f"source '{self.type}' does not support fetch --url")


def opt(opts, name: str, default=None):
    v = getattr(opts, name, None)
    return default if v is None else v


def pass_filters(pf: dict, url: str, meta: dict, body: str) -> tuple[bool, str]:
    f = pf.get("filters") or {}
    slug = slug_of(url).lower()
    title = (meta.get("title") or "").lower()
    if slug in [x.lower() for x in f.get("blacklist", [])]:
        return False, "blacklist"
    if f.get("whitelist") and slug not in [x.lower() for x in f["whitelist"]]:
        return False, "not-in-whitelist"
    for kw in f.get("title_exclude_keywords", []):
        if kw.lower() in title:
            return False, f"title-exclude:{kw}"
    if f.get("title_include_keywords") and not any(kw.lower() in title for kw in f["title_include_keywords"]):
        return False, "title-include-miss"
    if len(body) < f.get("min_chars", 0):
        return False, f"too-short:{len(body)}"
    return True, "ok"


def make_from_info(from_type: str | None, from_id: str | None) -> dict | None:
    """`meta.from`: which channel brought the article in (sits beside `meta.source`, never replaces it)."""
    if not from_type:
        return None
    info = {"type": from_type, "scanned_at": now_str()}
    if from_id:
        info["id"] = from_id
    return info
