"""`blogsift doctor`: validate a platform rule and dry-run discovery + extraction (writes nothing)."""
from __future__ import annotations

from argparse import Namespace

from .discover import Discovery
from .extract import extract_article
from .platforms import validate_platform
from .sources import registry, source_for, source_type
from .sources.base import pass_filters
from .urls import slug_of


def _preview(body: str, n: int = 3) -> tuple[list[str], list[str]]:
    lines = [l for l in body.splitlines() if l.strip()]
    return lines[:n], lines[-n:] if len(lines) > n else []


def run(app, pid: str, fetch_n: int = 1, allow_paid: bool = False) -> int:
    pf = app.registry.load(pid)
    st = source_type(pf)
    print(f"[{pid}] {pf.get('name')}  ({pf['_path']})")
    errors = validate_platform(pf, registry().keys())
    for e in errors:
        print(f"  [x] {e}")
    if errors:
        return 1
    src = source_for(pf)
    print(f"  source_type={st}  enabled={pf.get('enabled', True)}")
    if src.paid:
        if not allow_paid:
            print("  [ok] config looks valid; paid source not called (add --allow-paid for a live check)")
            return 0
        src.list(app, pf, Namespace(limit=5, since=None, new=False, pages=1, refresh=False, timeout=None))
        return 0
    print(f"  transport={app.http.transport_for(pf.get('home') or '', app.transport(pf))}")

    problems = 0
    disc = Discovery(app, pf)
    urls = disc.urls()
    print(f"  discovered {len(urls)} candidate URL(s)")
    if not urls:
        print("  [x] no candidates: check discover.sources[].pattern / include / exclude")
        return 1
    for u in urls[:5]:
        print(f"      {u}")
    lm = disc.list_meta()
    if pf.get("list_meta") or disc.rss_meta:
        dated = sum(1 for u in urls if (lm.get(slug_of(u)) or {}).get("published"))
        flag = "ok" if dated >= len(urls) * 0.5 else "warn"
        print(f"  [{flag}] list dates for {dated}/{len(urls)} candidates")
        problems += flag != "ok"

    min_chars = (pf.get("filters") or {}).get("min_chars", 0)
    for u in urls[:fetch_n]:
        print(f"  -- extract {u}")
        try:
            html = app.http.get(u, transport=app.transport(pf))
        except Exception as e:  # noqa: BLE001
            print(f"  [x] fetch failed: {e}")
            problems += 1
            continue
        meta, body = extract_article(html, pf)
        published, how = meta.get("published"), "page"
        if not published and (lm.get(slug_of(u)) or {}).get("published"):
            published, how = lm[slug_of(u)]["published"], "list"
        ok, why = pass_filters(pf, u, meta, body)
        print(f"     title:     {meta.get('title') or '(none)'}")
        print(f"     published: {published or '(none)'}" + (f"  [from {how}]" if published else ""))
        print(f"     chars:     {len(body)} (min_chars {min_chars})  filters: {why}")
        head, tail = _preview(body)
        for l in head:
            print(f"     | {l[:110]}")
        if tail:
            print("     | …")
            for l in tail:
                print(f"     | {l[:110]}")
        if not published:
            print("  [warn] no publish date: add list_meta / date_regex, or rely on --probe-dates")
            problems += 1
        if not ok:
            print(f"  [x] would be skipped ({why})")
            problems += 1
    print(f"  {'[ok] looks healthy' if not problems else f'[warn] {problems} issue(s)'}; "
          "check the head/tail lines above for nav, CTA or related-post noise")
    return 1 if problems else 0
