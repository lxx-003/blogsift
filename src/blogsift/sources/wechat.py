"""source_type "tikhub_wechat": WeChat official accounts (mp.weixin) via TikHub.

$0.01 per request, billed even on failure; keep it serial with timeout >= 30s.
Dedupe key: __biz + mid + idx (parsed from the article URL). List cached 6h in _list_cache.json.
"""
from __future__ import annotations

import re
import time
from datetime import datetime, timedelta, timezone
from urllib import parse

from ..discover import log
from ..errors import BlogsiftError
from ..store import read_json, write_json
from .base import ScanResult, Source, opt

P_SEARCH = "/api/v1/wechat_search/v2/fetch_search"
P_ARTICLES = "/api/v1/wechat_mp/v2/fetch_account_articles"
P_DETAIL = "/api/v1/wechat_mp/v2/fetch_article_detail_h5"
DEFAULT_TIMEOUT = 90
LIST_CACHE = "_list_cache.json"
LIST_CACHE_TTL = 6 * 3600
TZ = timezone(timedelta(hours=8))  # WeChat timestamps are rendered in China time


def now_str() -> str:
    return datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S")


def ts_to_date(ts) -> str:
    try:
        return datetime.fromtimestamp(int(ts), TZ).strftime("%Y-%m-%d")
    except (TypeError, ValueError, OSError):
        return "1970-01-01"


def parse_url_key(url: str | None):
    if not url:
        return None
    try:
        q = parse.parse_qs(parse.urlparse(url).query)
    except ValueError:
        return None
    mid = (q.get("mid") or [""])[0]
    if not mid:
        return None
    return (q.get("__biz") or [""])[0], mid, (q.get("idx") or [""])[0] or "1"


def dedupe_key(biz, mid, idx) -> str:
    return f"{biz}|{mid}|{idx}"


def article_key(a: dict) -> str:
    parsed = parse_url_key(a.get("url") or "")
    return dedupe_key(*parsed) if parsed else f"?|{a.get('app_msg_id')}|{a.get('idx') or 1}"


def slugify(title: str, mid, idx) -> str:
    title = (title or "").strip()
    words = re.findall(r"[A-Za-z0-9]+", title)
    cjk = re.findall(r"[\u4e00-\u9fff]", title)
    if len(cjk) <= 2 and len("-".join(words)) >= 6:
        return "-".join(w.lower() for w in words[:6])[:60].strip("-")
    seg = re.split(r"[，,。；;：:！!？?、｜|/\\]+", title)[0] if title else ""
    seg = re.sub(r"\s+", "-", seg)
    seg = re.sub(r'[\\:*?"<>|]+', "", seg).strip("-")
    seg = re.sub(r"-{2,}", "-", seg)
    if len(seg) > 24:
        cut, nxt = seg[:24], seg[24]
        if cut[-1].isalnum() and nxt.isalnum():
            cut = re.sub(r"[A-Za-z0-9]+$", "", cut)
        seg = cut.strip("-")
    return seg or "-".join(w.lower() for w in words[:6]) or f"{mid}-{idx}"


def canonical_url(url: str) -> str:
    """The detail endpoint only accepts __biz/mid/idx/sn; chksm/scene etc. cause HTTP 400.
    Do not urlencode: "==" in __biz encoded as %3D%3D is rejected too."""
    q = parse.parse_qs(parse.urlparse(url).query)
    if not (q.get("__biz") and q.get("mid")):
        return url
    keep = [(k, q[k][0]) for k in ("__biz", "mid", "idx", "sn") if q.get(k)]
    return "https://mp.weixin.qq.com/s?" + "&".join(f"{k}={v}" for k, v in keep)


def gh_id_of(pf: dict) -> str:
    gh = str((pf.get("wechat") or {}).get("gh_id") or "").strip()
    if not gh.startswith("gh_"):
        raise BlogsiftError(f"[{pf.get('id')}] wechat.gh_id must start with gh_, got {gh!r}")
    return gh


class WechatSource(Source):
    type = "tikhub_wechat"
    paid = True

    # ------------------------------------------------------------ api
    @staticmethod
    def _timeout(pf, opts) -> int:
        return opt(opts, "timeout") or (pf.get("request") or {}).get("timeout_s") or DEFAULT_TIMEOUT

    def _article_list(self, app, gh_id, pages, timeout):
        articles, offset, seen = [], None, set()
        for _ in range(max(1, pages)):
            body = {"username": gh_id, "raw": False}
            if offset:
                body["offset"] = offset
            payload = app.tikhub().post(P_ARTICLES, body, tag="wechat", timeout=timeout)
            if "_error" in payload:
                return articles, payload["_error"]
            data = payload.get("data") or {}
            batch = data.get("articles") or []
            for a in batch:
                key = f"{a.get('app_msg_id', '')}|{a.get('idx', '')}|{a.get('create_time', '')}"
                if key not in seen:
                    seen.add(key)
                    articles.append(a)
            offset = data.get("next_offset")
            if data.get("is_end") in (1, True) or not offset or not batch:
                break
            time.sleep(0.4)
        return articles, None

    def articles(self, app, pf, opts):
        pid = pf["id"]
        if not opt(opts, "refresh", False):
            cached = read_json(app.store.cache_path(pid, LIST_CACHE))
            if cached and time.time() - cached.get("_cached_at", 0) <= LIST_CACHE_TTL:
                mins = int((time.time() - cached["_cached_at"]) / 60)
                log(f"[list] {pf['name']}: using local cache ({mins} min old; --refresh to bypass)")
                return cached["articles"], None
        articles, err = self._article_list(app, gh_id_of(pf), opt(opts, "pages", 1), self._timeout(pf, opts))
        if err:
            return articles, err
        app.store.save_cache(pid, LIST_CACHE, {"_cached_at": time.time(), "articles": articles})
        log(f"[list] {pf['name']}: {len(articles)} articles (cached)")
        return articles, None

    def local_keys(self, app, pf) -> dict:
        return {dedupe_key(m.get("biz", ""), m.get("mid", ""), m.get("idx", "")): m
                for _d, m in app.store.iter_metas(pf["id"])}

    def _rows(self, app, pf, opts, since, only_new):
        articles, err = self.articles(app, pf, opts)
        if err:
            raise BlogsiftError(f"[{pf['id']}] list failed: {err}")
        rows = sorted(articles, key=lambda a: a.get("create_time") or 0, reverse=True)
        if since:
            rows = [a for a in rows if ts_to_date(a.get("create_time")) >= since]
        hidden = 0
        if only_new:  # same dedupe key as fetch so list and fetch agree
            local = self.local_keys(app, pf)
            kept = [a for a in rows if article_key(a) not in local]
            hidden, rows = len(rows) - len(kept), kept
        return articles, rows, hidden

    # ------------------------------------------------------------ Source API
    def list(self, app, pf, opts):
        try:
            articles, rows, hidden = self._rows(app, pf, opts, opt(opts, "since"), opt(opts, "new", False))
        finally:
            log(app.tikhub().cost_line("wechat"))
        show = rows[: opt(opts, "limit")] if opt(opts, "limit") else rows
        log(f"[{pf['id']}] {pf['name']} ({gh_id_of(pf)}): {len(articles)} found, showing {len(show)}"
            + (f" (--new hid {hidden} already stored)" if opt(opts, "new", False) else ""))
        for i, a in enumerate(show, 1):
            print(f"{i:>3}. {ts_to_date(a.get('create_time'))}  idx={a.get('idx')}  {a.get('title')}")
            print(f"      {a.get('url')}")

    def scan(self, app, pf, since, opts):
        before = app.tikhub().calls["wechat"]
        _a, rows, _h = self._rows(app, pf, opts, since, True)
        calls = app.tikhub().calls["wechat"] - before
        latest = max((ts_to_date(a.get("create_time")) for a in rows), default="")
        return ScanResult(len(rows), 0, latest, f"{calls} request(s) ≈ ${calls * 0.01:.2f}")

    def fetch(self, app, pf, opts):
        since, force = opt(opts, "since"), opt(opts, "force", False)
        timeout = self._timeout(pf, opts)
        try:
            _a, rows, _h = self._rows(app, pf, opts, since, False)
        except BlogsiftError as e:
            print(f"[fetch] {e}")
            log(app.tikhub().cost_line("wechat"))
            return 0
        targets = rows if opt(opts, "all", False) else rows[: opt(opts, "limit", app.default_limit)]
        local = self.local_keys(app, pf)
        new = already = fail = 0
        print(f"[{pf['id']}] {len(targets)} candidates (have {len(local)})")
        for i, art in enumerate(targets, 1):
            url, title = art.get("url") or "", (art.get("title") or "").strip()
            key = article_key(art)
            print(f"({i}/{len(targets)}) {title[:48]}")
            if key in local and not force:
                print("  [already] stored; detail request skipped")
                already += 1
                continue
            payload = app.tikhub().post(P_DETAIL, {"url": canonical_url(url), "raw": False},
                                        tag="wechat", timeout=timeout)
            time.sleep(app.delay(pf))
            content = ((payload.get("data") or {}).get("content") or {}) if "_error" not in payload else {}
            if not content:
                print(f"  [error] {payload.get('_error') or 'response has no data.content'}")
                fail += 1
                continue
            body = (content.get("content_text") or "").strip()
            if not body:
                print("  [error] content_text is empty (likely an image/video post)")
                fail += 1
                continue
            parsed = parse_url_key(url)
            biz, mid, idx = parsed or ((parse.parse_qs(parse.urlparse(url).query).get("__biz") or [""])[0],
                                       str(content.get("mid") or ""), str(content.get("idx") or 1))
            dkey = dedupe_key(biz, mid, idx)
            if dkey in local and not force:
                print("  [already] dedupe hit after detail")
                already += 1
                continue
            ts = content.get("create_timestamp")
            published = ts_to_date(ts) if ts else ts_to_date(art.get("create_time"))
            d = self._unique_dir(app, pf, published, content.get("title") or title, mid, idx, dkey)
            ch = (pf.get("channels") or [{}])[0]
            meta = {
                "platform": pf["id"], "channel": ch.get("id", "mp"), "channel_name": ch.get("name", "WeChat"),
                "account": pf["name"], "gh_id": gh_id_of(pf),
                "url": url, "biz": biz, "mid": mid, "idx": int(idx) if str(idx).isdigit() else idx,
                "title": (content.get("title") or title).strip(), "author": content.get("author") or "",
                "published": published, "chars": len(body),
                "content_type": content.get("_content_type") or "unknown",
                "digest_from_wechat": content.get("desc") or art.get("digest") or "",
                "wechat_cover": content.get("cdn_url") or art.get("cover") or "",
                "source": "wechat", "fetched_at": now_str(), "summary_status": "pending", "digest": "",
                "files": {"raw": "raw.md", "meta": "meta.json", "summary": "summary.md"},
            }
            d.mkdir(parents=True, exist_ok=True)
            (d / "raw.md").write_text(body + "\n", encoding="utf-8")
            write_json(d / "meta.json", meta)
            print(f"  [ok]   {published}  {len(body):>5} chars  {meta['title'][:48]}")
            local[dkey] = meta
            new += 1
        print(f"[{pf['id']}] done: {new} new / {already} existing / {fail} failed")
        log(app.tikhub().cost_line("wechat"))
        return new

    @staticmethod
    def _unique_dir(app, pf, published, title, mid, idx, key):
        base = f"{published}-{slugify(title, mid, idx)}"
        root = app.store.articles(pf["id"])
        cand, n = base, 2
        while (root / cand).exists():
            m = read_json(root / cand / "meta.json")
            if m and dedupe_key(m.get("biz", ""), m.get("mid", ""), m.get("idx", "")) == key:
                return root / cand
            cand, n = f"{base}-{n}", n + 1
        return root / cand


def resolve_account(app, name: str, timeout: int = DEFAULT_TIMEOUT) -> None:
    """Account name -> gh_ id candidates. Prints only; never writes config."""
    payload = app.tikhub().post(P_SEARCH, {"keyword": name, "business_type": "account", "raw": False},
                                tag="wechat", timeout=timeout)
    try:
        if "_error" in payload:
            raise BlogsiftError(f"[resolve-wechat] failed: {payload['_error']}")
        items = (payload.get("data") or {}).get("items") or []
        if not items:
            print(f"[resolve-wechat] nothing found for {name!r}")
            return
        print(f"[resolve-wechat] {len(items)} candidate(s) for {name!r} ([*] = exact name and gh_ account):")
        for it in items:
            info = it.get("jumpInfo") or it.get("jump_info") or {}
            nick = info.get("nickName") or info.get("nick_name") or ""
            user = info.get("userName") or info.get("user_name") or ""
            kind = ("channels(video)" if "@finder" in user or user.startswith("v2_")
                    else (it.get("accTypeName") or it.get("acc_type_name") or "official account"))
            flag = "[*]" if nick == name and user.startswith("gh_") else "[ ]"
            print(f"  {flag} {nick:<24} {user:<28} {kind}")
        print("\nCreate platforms/wechat_<id>.json with source_type=tikhub_wechat and wechat.gh_id=gh_... "
              "(see examples/platforms/wechat_example.json).")
    finally:
        print(app.tikhub().cost_line("wechat"))
