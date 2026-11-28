from __future__ import annotations

import re
import urllib.parse

X_STATUS_RE = re.compile(r"(?:https?://)?(?:www\.)?(?:x\.com|twitter\.com)/([^/]+)/status/(\d+)", re.I)


def normalize_url(url: str | None) -> str:
    u = (url or "").strip()
    if not u:
        return ""
    if not re.match(r"^https?://", u, re.I):
        u = "https://" + u
    return u.rstrip("/")


def slug_of(url: str) -> str:
    return url.rstrip("/").rsplit("/", 1)[-1]


def host_of(url: str) -> str:
    try:
        return (urllib.parse.urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""


def bare_host(url: str) -> str:
    h = host_of(url)
    return h[4:] if h.startswith("www.") else h


def host_matches(host: str, hosts) -> bool:
    return any(host == h or host.endswith("." + h) for h in hosts)


def sitemap_key(url: str) -> str:
    """lastmod lookup key: drop www. and trailing slash (sitemaps and list pages disagree)."""
    u = normalize_url(url)
    if host_of(u).startswith("www."):
        u = u.replace("://www.", "://", 1)
    return u


def parse_x_status(url: str | None) -> tuple[str | None, str | None]:
    m = X_STATUS_RE.search(url or "")
    return (m.group(1), m.group(2)) if m else (None, None)
