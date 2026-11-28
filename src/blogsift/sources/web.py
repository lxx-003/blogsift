"""source_type "web" (default): RSS / HTML list pages / sitemaps + HTML or reader-markdown bodies."""
from __future__ import annotations

import shutil
import sys
import time

from ..dates import now_str, today
from ..discover import Discovery, channel_from_row, channel_of, log
from ..errors import BlogsiftError
from ..extract import extract_article
from ..store import read_json, write_json
from ..urls import slug_of
from .base import ScanResult, Source, opt, pass_filters


def write_article(app, pf: dict, url: str, html: str, row: dict | None = None,
                  from_info: dict | None = None, explicit: bool = False) -> dict | None:
    meta, body = extract_article(html, pf)
    estimated = False
    if not meta.get("published") and row and row.get("published"):
        meta["published"] = row["published"]
    if not meta.get("published"):
        meta["published"], estimated = today(), True
    ok, why = pass_filters(pf, url, meta, body)
    if not ok:
        print(f"  [skip] {slug_of(url)}  ({why})")
        return None
    ch = channel_of(pf, meta, row)
    channels = {c["id"]: c for c in pf.get("channels", [])}
    ch_name = channels.get(ch, {}).get("name", ch)
    if ch in channels and not channels[ch].get("enabled", True):
        # channel switches only gate batch discovery; an explicit --url always goes through
        if not explicit:
            print(f"  [skip] {slug_of(url)}  (channel '{ch_name}' disabled)")
            return None
        print(f"  [note] channel '{ch_name}' is disabled; explicit --url ingests anyway")

    d = app.store.new_article_dir(pf["id"], meta["published"], slug_of(url))
    record = {
        "platform": pf["id"], "channel": ch, "channel_name": ch_name,
        "url": url, "slug": slug_of(url), "title": meta["title"],
        "published": meta["published"], "published_estimated": estimated,
        "author": meta["author"], "description": meta["description"], "keywords": meta["keywords"],
        "digest": "", "chars": len(body), "lang": pf.get("locale", ""),
        "fetched_at": now_str(),
        "files": {"raw": "raw.md", "meta": "meta.json", "summary": "summary.md"},
        "summary_status": "pending",
    }
    if from_info:
        record["from"] = from_info
    header = (f"# {meta['title']}\n\n- Source: {url}\n"
              f"- Published: {meta['published'] or 'unknown'}{' (estimated: fetch date)' if estimated else ''}\n"
              f"- Author: {meta['author'] or 'unknown'}\n- Platform: {pf['name']} | {ch_name}\n\n---\n\n")
    (d / "raw.md").write_text(header + body + "\n", encoding="utf-8")
    write_json(d / "meta.json", record)
    print(f"  [ok]   {record['published']}  {ch_name[:12]:<12} {len(body):>6} chars  {meta['title'][:52]}")
    return record


def rollback_if_stale(app, pf: dict, url: str, since: str) -> bool:
    """--since safety net: sites without list dates are judged after fetching; drop stale ones."""
    d = app.store.existing_urls(pf["id"]).get(url)
    rec = read_json(d / "meta.json", {}) if d else None
    if not rec:
        return False
    published = rec.get("published") or ""
    if rec.get("published_estimated"):
        print(f"  [since] date is estimated ({published or 'empty'}); not rolled back", file=sys.stderr)
        return False
    if published and published < since:
        shutil.rmtree(d, ignore_errors=True)
        return True
    return False


class WebSource(Source):
    type = "web"
    paid = False

    def list(self, app, pf, opts):
        since, only_new = opt(opts, "since"), opt(opts, "new", False)
        disc = Discovery(app, pf)
        urls = disc.urls()
        done = app.store.existing_urls(pf["id"]) if only_new else {}
        cand = [u for u in urls if u not in done]
        need_meta = bool(since) or (pf.get("discover") or {}).get("order_by") == "list_date"
        list_meta = disc.list_meta() if need_meta else {}
        res = disc.resolve(cand, since=since, list_meta=list_meta, probe_dates=opt(opts, "probe_dates", 0))
        undated = [] if since and pf.get("list_meta") else res.undated
        rows = res.confirmed + res.suspect + [("", u) for u in undated]
        if need_meta:
            rows.sort(key=lambda r: r[0] or "0000-00-00", reverse=True)
        tail = "; ".join(res.describe(since, pf.get("baseline")))
        log(f"[{pf['id']}] discovered {len(urls)}, showing {len(rows)} (confirmed {len(res.confirmed)}, "
            f"lastmod-only {len(res.suspect)}, undated {len(undated)})" + (f"; {tail}" if tail else ""))
        suspect = set(res.suspect)
        for i, (d, u) in enumerate(rows[: opt(opts, "limit") or len(rows)], 1):
            print(f"{i:>3}. {d or '  ???     '}  {u}{'  [lastmod: unverified]' if (d, u) in suspect else ''}")

    def scan(self, app, pf, since, opts):
        disc = Discovery(app, pf)
        urls = disc.urls()
        done = app.store.existing_urls(pf["id"])
        res = disc.resolve([u for u in urls if u not in done], since=since, list_meta=disc.list_meta(),
                           probe_dates=opt(opts, "probe_dates", 0))
        undated = [] if pf.get("list_meta") else res.undated
        st, bits = res.stats, []
        if st["baseline"]:
            bits.append(f"backlog {st['baseline']}")
        if st["probed"]:
            bits.append(f"probed {st['probed']}" + (f" (cached {st['probed_cached']})" if st["probed_cached"] else ""))
        if st["lastmod_old"]:
            bits.append(f"lastmod-old {st['lastmod_old']}")
        return ScanResult(len(res.confirmed), len(res.suspect) + len(undated),
                          max((d for d, _ in res.confirmed), default=""), "; ".join(bits))

    def fetch(self, app, pf, opts):
        since, force, fetch_all = opt(opts, "since"), opt(opts, "force", False), opt(opts, "all", False)
        done = app.store.existing_urls(pf["id"])
        disc = Discovery(app, pf)
        urls = disc.urls()
        todo = [u for u in urls if force or u not in done]
        f = pf.get("filters") or {}
        if f.get("whitelist"):
            todo = [u for u in todo if slug_of(u).lower() in [x.lower() for x in f["whitelist"]]]
        todo = [u for u in todo if slug_of(u).lower() not in [x.lower() for x in f.get("blacklist", [])]]
        print(f"[{pf['id']}] {len(todo)} candidates (have {len(done)}, discovered {len(urls)})")
        list_meta = disc.list_meta()

        confirmed: set[str] = set()
        if since or pf.get("baseline"):
            res = disc.resolve(todo, since=since, list_meta=list_meta, probe_dates=opt(opts, "probe_dates", 0))
            undated = [] if since and pf.get("list_meta") else res.undated
            res.confirmed.sort(key=lambda r: r[0], reverse=True)
            confirmed = {u for _, u in res.confirmed}
            # lastmod-only and undated candidates are kept and rolled back after fetch if stale
            todo = [u for _, u in res.confirmed] + [u for _, u in res.suspect] + undated
            unverified = len(res.suspect) + len(undated)
            bits = res.describe(since, pf.get("baseline"))
            if unverified:
                bits.append(f"{unverified} undated candidates kept (rolled back after fetch if stale)")
            if bits:
                print(f"  [since {since or '-'}] " + "; ".join(bits))
            if fetch_all and unverified >= 20:
                raise BlogsiftError(f"{unverified} candidates still have no confirmed date under --since {since}; "
                                    "refusing --all (would fetch then roll back). Use --limit N or --probe-dates.")

        if ((pf.get("discover") or {}).get("order_by") == "list_date" or since) and list_meta:
            todo.sort(key=lambda u: list_meta.get(slug_of(u), {}).get("published") or "0000-00-00", reverse=True)
        if not fetch_all:
            todo = todo[: opt(opts, "limit", app.default_limit)]

        channels = {c["id"]: c for c in pf.get("channels", [])}
        if list_meta:  # skip disabled channels before downloading the page
            kept = []
            for u in todo:
                cid = channel_from_row(pf, list_meta.get(slug_of(u)))
                if cid and not channels[cid].get("enabled", True):
                    continue
                kept.append(u)
            if len(kept) != len(todo):
                print(f"  [pre-filter] skipped {len(todo) - len(kept)} in disabled channels (not downloaded)")
            todo = kept

        delay = app.delay(pf)
        ok = rolled = 0
        for i, u in enumerate(todo, 1):
            print(f"({i}/{len(todo)}) {u}")
            try:
                html = app.http.get(u, transport=app.transport(pf))
                if write_article(app, pf, u, html, row=list_meta.get(slug_of(u))):
                    # roll back only new, unconfirmed candidates: a list/RSS date already passed
                    # --since (page dates can differ by a time zone); --force refetches must stay
                    if since and u not in done and u not in confirmed and rollback_if_stale(app, pf, u, since):
                        rolled += 1
                        print(f"  [since] actually published before {since}; rolled back")
                    else:
                        ok += 1
            except Exception as e:  # noqa: BLE001
                print(f"  [err] {e}")
            if i < len(todo):
                time.sleep(delay)
        print(f"[{pf['id']}] done: {ok} new" + (f", {rolled} rolled back" if rolled else ""))
        return ok

    def fetch_url(self, app, pf, url, opts, from_info):
        html = app.http.get(url, transport=app.transport(pf))
        min_chars = (pf.get("filters") or {}).get("min_chars", 0)
        if pf["id"] == "inbox" and app.http.transport_for(url) != "reader":
            try:
                _, body = extract_article(html, pf)
            except Exception:  # noqa: BLE001
                body = ""
            if len(body) < min_chars:  # unknown site came back thin: retry through the reader chain
                try:
                    html2 = app.http.get_via_reader(url)
                    if len(extract_article(html2, pf)[1]) > len(body):
                        html = html2
                except Exception as e:  # noqa: BLE001
                    print(f"  [warn] reader retry failed: {e}", file=sys.stderr)
        rec = write_article(app, pf, url, html, from_info=from_info, explicit=True)
        if not rec:
            raise BlogsiftError("not written (filtered out or body too short)")
        return rec
