"""Platform rules: user dirs (first wins) + built-in presets, with per-id overrides from blogsift.json."""
from __future__ import annotations

import json
import re
from pathlib import Path

from .config import deep_merge
from .errors import BlogsiftError
from .urls import bare_host, parse_x_status

PRESET_DIR = Path(__file__).parent / "presets" / "platforms"
LIST_META_TYPES = ("rsc_props", "html_window", "md_rows")
DISCOVER_TYPES = ("html_links", "rss", "sitemap")


class Registry:
    def __init__(self, settings):
        self.settings = settings
        self.dirs = list(settings.platform_dirs)
        if settings.data.get("use_presets", True):
            self.dirs.append(PRESET_DIR)
        self._paths: dict[str, Path] | None = None

    @property
    def paths(self) -> dict[str, Path]:
        if self._paths is None:
            self._paths = {}
            for d in self.dirs:
                if d.is_dir():
                    for f in sorted(d.glob("*.json")):
                        self._paths.setdefault(f.stem, f)
        return self._paths

    def ids(self) -> list[str]:
        return sorted(self.paths)

    def load(self, pid: str) -> dict:
        path = self.paths.get(pid)
        if not path:
            raise BlogsiftError(f"no platform '{pid}' (searched: {', '.join(str(d) for d in self.dirs)})")
        try:
            pf = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            raise BlogsiftError(f"invalid JSON in {path}: {e}") from e
        pf = deep_merge(pf, self.settings.overrides_for(pid))
        pf.setdefault("id", pid)
        pf["_path"] = str(path)
        return pf

    def all(self) -> list[dict]:
        return [self.load(pid) for pid in self.ids()]

    def inbox(self) -> dict:
        return self.load("inbox")

    def for_url(self, url: str) -> dict:
        """Known site -> its platform; X status -> matching tikhub_x platform (or inbox); else inbox."""
        sn, tid = parse_x_status(url)
        if tid:
            for pf in self.all():
                x = pf.get("x") or {}
                if pf.get("source_type") == "tikhub_x" and (x.get("screen_name") or "").lower() == sn.lower():
                    return pf
            return x_inbox_platform(self.inbox(), sn)
        host = bare_host(url)
        ranked = []
        for pf in self.all():
            if pf.get("source_type") in ("tikhub_x", "tikhub_wechat") or pf["id"] == "inbox":
                continue
            include = (pf.get("discover") or {}).get("include") or ""
            try:
                if include and re.search(include, url):
                    ranked.append((3, pf))
                    continue
            except re.error:
                pass
            h2 = bare_host(pf.get("home") or "")
            if h2 and (host == h2 or host.endswith("." + h2)):
                ranked.append((1, pf))
        if ranked:
            ranked.sort(key=lambda x: -x[0])
            return ranked[0][1]
        return self.inbox()


def x_inbox_platform(inbox: dict, screen_name: str) -> dict:
    """Unknown X account: land it in inbox but reuse the tikhub_x writer."""
    sn = screen_name.lstrip("@")
    pf = dict(inbox)
    pf.update({
        "name": f"X · @{sn}",
        "source_type": "tikhub_x",
        "x": {"screen_name": sn, "skip_pinned": True, "skip_retweets": True, "skip_replies": True, "min_chars": 0},
        "channels": [{"id": "tweets", "name": "Tweets", "enabled": True}],
        "filters": {**(inbox.get("filters") or {}), "min_chars": 0},
    })
    return pf


def _check_re(errors: list[str], where: str, pat) -> None:
    if not pat:
        return
    try:
        re.compile(pat)
    except re.error as e:
        errors.append(f"{where}: invalid regex ({e})")


def validate_platform(pf: dict, source_types) -> list[str]:
    """Cheap structural checks (the JSON Schema in schema/ is for editors; stdlib has no validator)."""
    errors: list[str] = []
    for k in ("id", "name"):
        if not pf.get(k):
            errors.append(f"missing '{k}'")
    st = pf.get("source_type") or "web"
    if st not in source_types:
        errors.append(f"unknown source_type '{st}' (known: {', '.join(sorted(source_types))})")
    if st == "tikhub_x" and not (pf.get("x") or {}).get("screen_name"):
        errors.append("tikhub_x needs x.screen_name")
    if st == "tikhub_wechat" and not str((pf.get("wechat") or {}).get("gh_id") or "").startswith("gh_"):
        errors.append("tikhub_wechat needs wechat.gh_id starting with gh_")
    if st in ("web", "html"):
        disc = pf.get("discover") or {}
        if "sources" not in disc:
            errors.append("missing discover.sources")
        for i, src in enumerate(disc.get("sources") or []):
            if src.get("type") not in DISCOVER_TYPES:
                errors.append(f"discover.sources[{i}].type must be one of {DISCOVER_TYPES}")
            if not src.get("url"):
                errors.append(f"discover.sources[{i}] missing url")
            if src.get("type") == "html_links":
                if not src.get("pattern"):
                    errors.append(f"discover.sources[{i}] html_links needs pattern")
                _check_re(errors, f"discover.sources[{i}].pattern", src.get("pattern"))
        _check_re(errors, "discover.include", disc.get("include"))
        for i, p in enumerate(disc.get("exclude") or []):
            _check_re(errors, f"discover.exclude[{i}]", p)
        lm = pf.get("list_meta")
        if lm:
            if lm.get("type") not in LIST_META_TYPES:
                errors.append(f"list_meta.type must be one of {LIST_META_TYPES}")
            for k in ("slug_re", "date_re", "row_re"):
                _check_re(errors, f"list_meta.{k}", lm.get(k))
            if lm.get("type") == "md_rows" and lm.get("row_re") and "(?P<slug>" not in lm["row_re"]:
                errors.append("list_meta.row_re needs named groups (?P<slug>...) and (?P<date>...)")
        if not (pf.get("extract") or {}).get("body"):
            errors.append("missing extract.body")
        transport = (pf.get("request") or {}).get("transport")
        if transport and transport not in ("plain", "reader", "direct"):
            errors.append("request.transport must be plain | reader | direct")
    return errors
