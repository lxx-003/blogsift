"""Web discovery: candidate URLs, list-page dates/channels, sitemap lastmod, and date resolution."""
from __future__ import annotations

import re
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from html import unescape

from .dates import norm_date, now_str
from .extract import probe_date
from .urls import sitemap_key, slug_of

PROBE_CACHE = "_probe_cache.json"


def log(msg: str) -> None:
    print(msg, file=sys.stderr)


@dataclass
class Resolution:
    confirmed: list = field(default_factory=list)   # [(date, url)] date >= since (list/RSS/probe)
    suspect: list = field(default_factory=list)     # [(lastmod, url)] only lastmod >= since: unverified
    undated: list = field(default_factory=list)     # [url]
    stats: dict = field(default_factory=lambda: {
        "stale": 0, "lastmod_old": 0, "baseline": 0,
        "probed_old": 0, "probed_new": 0, "probed": 0, "probed_cached": 0})

    @property
    def unverified(self) -> int:
        return len(self.suspect) + len(self.undated)

    def describe(self, since: str | None, baseline: str | None) -> list[str]:
        st, bits = self.stats, []
        if st["stale"]:
            bits.append(f"{st['stale']} older than {since}")
        if st["baseline"]:
            bits.append(f"{st['baseline']} before baseline {baseline} (backlog)")
        if st["lastmod_old"]:
            bits.append(f"{st['lastmod_old']} excluded by sitemap lastmod")
        if st["probed_old"]:
            bits.append(f"{st['probed_old']} excluded by probed date")
        if st["probed_new"]:
            bits.append(f"{st['probed_new']} confirmed by probed date")
        if st["probed"]:
            net = st["probed"] - st["probed_cached"]
            bits.append(f"probed {st['probed']} (cache {st['probed_cached']}, requests {net})")
        return bits


class Discovery:
    def __init__(self, app, pf: dict):
        self.app, self.pf = app, pf
        self.transport = app.transport(pf)
        self.rss_meta: dict[str, dict] = {}
        self.sitemap_meta: dict[str, str] = {}

    def get(self, url: str) -> str:
        return self.app.http.get(url, transport=self.transport)

    # ------------------------------------------------------------ sources
    def _html_links(self, src: dict) -> list[str]:
        html = self.get(src["url"])
        base = src.get("base", "")
        seen, out = set(), []
        for m in re.finditer(src["pattern"], html):
            u = m.group(1)
            if u.startswith("/"):
                u = base + u
            if u not in seen:
                seen.add(u)
                out.append(u)
        return out

    def _sitemap_blocks(self, xml: str):
        for block in re.findall(r"(?s)<url>.*?</url>", xml):
            lm = re.search(r"<loc>\s*([^<\s]+)\s*</loc>", block)
            if not lm:
                continue
            dm = re.search(r"<lastmod>\s*([^<\s]+)\s*</lastmod>", block)
            yield unescape(lm.group(1)), norm_date(dm.group(1)) if dm else ""

    def _sitemap(self, src: dict) -> list[str]:
        xml = self.get(src["url"])
        out, seen = [], set()
        for loc, day in self._sitemap_blocks(xml):
            if day:
                self.sitemap_meta.setdefault(sitemap_key(loc), day)
            if loc not in seen:
                seen.add(loc)
                out.append(loc)
        if not out:  # non-standard sitemap: keep at least the links
            for loc in re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", xml):
                loc = unescape(loc)
                if loc not in seen:
                    seen.add(loc)
                    out.append(loc)
        return out

    def _rss(self, src: dict) -> list[str]:
        """RSS/Atom: newest first and dated — the cheapest discovery source."""
        xml = self.get(src["url"])
        blocks = re.findall(r"(?is)<item\b.*?</item>", xml) or re.findall(r"(?is)<entry\b.*?</entry>", xml)
        out, seen = [], set()
        for b in blocks:
            m = re.search(r"(?is)<link>\s*(?:<!\[CDATA\[)?\s*([^<\s]+)", b) or \
                re.search(r'(?is)<link[^>]*href="([^"]+)"', b)
            if not m:
                continue
            url = unescape(m.group(1).strip())
            if url in seen:
                continue
            seen.add(url)
            out.append(url)
            d = re.search(r"(?is)<(?:pubDate|published|updated|dc:date)>([^<]+)<", b)
            day = norm_date(d.group(1)) if d else ""
            if day:
                self.rss_meta[url] = {"published": day}
        return out

    def urls(self) -> list[str]:
        """Merge sources in order; the first source's order defines "first N"."""
        disc = self.pf["discover"]
        include = re.compile(disc["include"]) if disc.get("include") else None
        excludes = [re.compile(p) for p in disc.get("exclude", [])]
        merged, seen = [], set()
        handlers = {"html_links": self._html_links, "rss": self._rss, "sitemap": self._sitemap}
        for src in disc.get("sources") or []:
            try:
                urls = handlers.get(src["type"], self._sitemap)(src)
            except Exception as e:  # noqa: BLE001
                log(f"  [warn] source failed {src.get('url')}: {e}")
                continue
            added = 0
            for u in urls:
                if (include and not include.search(u)) or any(x.search(u) for x in excludes) or u in seen:
                    continue
                seen.add(u)
                merged.append(u)
                added += 1
            log(f"  [discover] {src['type']:<10} +{added:<4} {src.get('url')}")
        return merged

    # ------------------------------------------------------------ dates / channels
    def list_meta(self) -> dict[str, dict]:
        """{slug: {"published", "kind"}} from list pages (rsc_props / html_window / md_rows) + RSS dates."""
        out: dict[str, dict] = {}
        lm = self.pf.get("list_meta") or {}
        kind = lm.get("type")
        html = ""
        if kind in ("rsc_props", "html_window", "md_rows"):
            try:
                html = self.get(lm["url"])
            except Exception as e:  # noqa: BLE001
                log(f"  [warn] list_meta fetch failed: {e}")
        if html and kind == "rsc_props":
            txt = html.replace('\\"', '"')  # RSC payload is escaped JSON
            for m in re.finditer(r'"%s":"([^"]+)"' % lm["slug_field"], txt):
                slug = m.group(1)
                if slug in out:
                    continue
                win = txt[m.start(): m.start() + 2500]
                row = {}
                dm = re.search(r'"%s":\{[^}]*?"seconds":"\$n(\d+)"' % lm["date_field"], win)
                if dm:
                    row["published"] = datetime.fromtimestamp(int(dm.group(1)), timezone.utc).strftime("%Y-%m-%d")
                if lm.get("channel_field"):
                    km = re.search(r'"%s":"([A-Za-z_]+)"' % lm["channel_field"], win)
                    if km:
                        row["kind"] = km.group(1)
                if row:
                    out[slug] = row
        elif html and kind == "html_window":
            txt = html.replace('\\"', '"')
            size = lm.get("window", 2600)
            for m in re.finditer(lm["slug_re"], txt):
                slug = m.group(1)
                if slug in out:
                    continue
                dm = re.search(lm["date_re"], txt[m.start(): m.start() + size])
                day = norm_date(dm.group(1)) if dm else ""
                if day:
                    out[slug] = {"published": day}
        elif html and kind == "md_rows":
            # one regex bites slug + date; a forward window would shift by one when the date precedes the link
            for m in re.finditer(lm["row_re"], html):
                slug, day = m.group("slug"), norm_date(m.group("date"))
                if slug and day and slug not in out:
                    out[slug] = {"published": day}
        for url, row in self.rss_meta.items():
            cur = out.setdefault(slug_of(url), {})
            for k, v in row.items():
                cur.setdefault(k, v)
        if out:
            log(f"  [list_meta] {len(out)} entries with date/channel")
        return out

    def load_sitemap_dates(self) -> None:
        """`sitemap_dates`: lastmod only, as evidence to exclude old candidates (not a publish date)."""
        url = self.pf.get("sitemap_dates")
        if not url:
            return
        try:
            xml = self.get(url)
        except Exception as e:  # noqa: BLE001
            log(f"  [warn] sitemap_dates fetch failed {url}: {e}")
            return
        n = 0
        for loc, day in self._sitemap_blocks(xml):
            if day:
                self.sitemap_meta.setdefault(sitemap_key(loc), day)
                n += 1
        log(f"  [sitemap_dates] {n} lastmod hints")

    def probe(self, url: str) -> str | None:
        html = self.app.http.head_html(url)
        return None if html is None else probe_date(html)

    def resolve(self, cand: list[str], *, since: str | None = None, list_meta: dict | None = None,
                probe_dates: int = 0) -> Resolution:
        """Date priority: list_meta/RSS > probe (cached) > sitemap lastmod (exclude-only).

        `baseline` only applies when scanning updates (with --since): known-dated candidates
        before it are backlog, and undated candidates are probed in full, because probing only
        the first N cannot prove "nothing new" when candidate order is not chronological.
        """
        list_meta = list_meta or {}
        res = Resolution()
        st = res.stats
        baseline = self.pf.get("baseline") or ""
        eff = max(since, baseline) if since else ""
        if eff:
            self.load_sitemap_dates()
        if eff and baseline and not probe_dates:
            probe_dates = len(cand)
        pid = self.pf["id"]
        cache = self.app.store.load_cache(pid, PROBE_CACHE) if probe_dates else {}
        dirty = False
        left = probe_dates
        delay = self.app.delay(self.pf)
        for u in cand:
            d = (list_meta.get(slug_of(u)) or {}).get("published") or ""
            src = "list" if d else ""
            if not d and left > 0:
                entry = cache.get(u)
                if entry is None:
                    day = self.probe(u)
                    if day is not None:  # network failures are not cached
                        cache[u] = {"published": day, "probed_at": now_str()}
                        dirty = True
                    time.sleep(delay)
                else:
                    day = entry.get("published") or ""
                    st["probed_cached"] += 1
                st["probed"] += 1
                left -= 1
                if day:
                    d, src = day, "probe"
            lm = self.sitemap_meta.get(sitemap_key(u), "")
            if d and eff and d < eff:
                if baseline and d < baseline:
                    st["baseline"] += 1
                elif src == "probe":
                    st["probed_old"] += 1
                else:
                    st["stale"] += 1
                continue
            if d:
                if src == "probe":
                    st["probed_new"] += 1
                res.confirmed.append((d, u))
            elif lm and eff and lm < eff:
                st["lastmod_old"] += 1
            elif lm and eff:
                res.suspect.append((lm, u))
            else:
                res.undated.append(u)
        if dirty:
            self.app.store.save_cache(pid, PROBE_CACHE, cache)
        return res


def channel_from_row(pf: dict, row: dict | None) -> str | None:
    """Channel from list-page metadata only (pre-filter before downloading); None when unknown."""
    if not row or not row.get("kind"):
        return None
    kind = str(row["kind"]).lower()
    for c in pf.get("channels", []):
        if c["id"].lower() == kind:
            return c["id"]
    return None


def channel_of(pf: dict, meta: dict, row: dict | None = None) -> str:
    """Channel: list-page kind > JSON-LD articleSection > fallback."""
    ids = [c["id"] for c in pf.get("channels", [])]
    cands = []
    if row and row.get("kind"):
        cands.append(row["kind"])
    sec = (meta.get("ld_json") or {}).get("articleSection")
    if sec:
        cands.append(re.sub(r"[^a-z0-9]+", "-", str(sec).lower()).strip("-"))
    for cand in cands:
        for cid in ids:
            if cid.lower() == cand.lower() or cid.lower() in cand.lower():
                return cid
    return (pf.get("channel_from") or {}).get("fallback", "blog")
