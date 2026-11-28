"""source_type "tikhub_x": X accounts via TikHub (X pages are a JS shell behind a login wall).

Each tweet is stored as one article (slug = tweet_id). Every timeline call is billed.
"""
from __future__ import annotations

import re
from datetime import datetime

from ..dates import norm_date, now_str, today
from ..discover import log
from ..errors import BlogsiftError
from ..outbound import expand_all, tcos_in
from ..store import read_json, write_json
from .base import ScanResult, Source, opt, pass_filters

TIMELINE = "/api/v1/twitter/web/fetch_user_post_tweet"
DETAIL = "/api/v1/twitter/web/fetch_tweet_detail"


def x_date(s: str | None) -> str:
    """X timestamps look like `Fri Oct 30 07:46:39 +0000 2026` (year last), which RFC parsers reject."""
    try:
        return datetime.strptime(s or "", "%a %b %d %H:%M:%S %z %Y").strftime("%Y-%m-%d")
    except ValueError:
        return norm_date(s)


def x_title(text: str | None) -> str:
    line = re.sub(r"https?://\S+", "", text or "").strip().split("\n")[0]
    line = re.sub(r"\s+", " ", line).strip()
    if not line:
        return "(no text)"
    return line[:60] + "…" if len(line) > 60 else line


def entity_urls(tweet: dict) -> dict:
    """t.co -> expanded URL from TikHub's entities (urls + media). Long tweets often omit their link entities."""
    ent = tweet.get("entities")
    if not isinstance(ent, dict):
        ent = (tweet.get("legacy") or {}).get("entities")
    ent = ent if isinstance(ent, dict) else {}
    out = {}
    for key in ("urls", "media"):
        for u in ent.get(key) or []:
            if isinstance(u, dict) and u.get("url") and u.get("expanded_url"):
                out[u["url"]] = u["expanded_url"]
    return out


def status_url(screen_name: str, tid) -> str:
    return f"https://x.com/{screen_name}/status/{tid}"


def screen_name(pf: dict) -> str:
    return (pf.get("x") or {}).get("screen_name") or ""


def timeline(app, pf: dict) -> tuple[dict, list[dict]]:
    """Latest tweets of the account (newest first), filtered by the platform's x.* switches."""
    x = pf.get("x") or {}
    data = app.tikhub().get(TIMELINE, {"screen_name": x["screen_name"]}, tag="x")
    raw = []
    if data.get("pinned") and not x.get("skip_pinned", True):
        raw.append(data["pinned"])
    raw += data.get("timeline") or []
    out, seen = [], set()
    for t in raw:
        tid = str(t.get("tweet_id") or "")
        if not tid or tid in seen:
            continue
        seen.add(tid)
        text = t.get("text") or ""
        if x.get("skip_retweets", True) and text.startswith("RT @"):
            continue
        if x.get("skip_replies", True) and text.lstrip().startswith("@"):
            continue
        if len(text) < x.get("min_chars", 0):
            continue
        out.append(t)
    return data.get("user") or {}, out


def normalize_detail(data, tweet_id: str, sn: str) -> tuple[dict, dict]:
    """Massage fetch_tweet_detail output into the timeline tweet shape write_tweet expects."""
    data = data if isinstance(data, dict) else {}
    tweet = data.get("tweet") or data.get("data") or data
    if isinstance(tweet, dict) and isinstance(tweet.get("tweet"), dict):
        tweet = tweet["tweet"]
    tweet = dict(tweet) if isinstance(tweet, dict) else {}
    legacy = tweet.get("legacy") if isinstance(tweet.get("legacy"), dict) else {}
    tweet.setdefault("tweet_id", tweet_id)
    tweet["text"] = tweet.get("text") or tweet.get("full_text") or legacy.get("full_text") or ""
    tweet["created_at"] = tweet.get("created_at") or legacy.get("created_at") or data.get("created_at") or ""
    if not tweet.get("conversation_id"):
        cid = legacy.get("conversation_id_str") or data.get("conversation_id") or data.get("conversation_id_str")
        if cid:
            tweet["conversation_id"] = cid
    author = tweet.get("author") if isinstance(tweet.get("author"), dict) else {}
    user = data.get("user") if isinstance(data.get("user"), dict) else author
    user = user or {"name": sn, "screen_name": sn}
    if not tweet.get("author"):
        tweet["author"] = {"name": user.get("name") or sn, "followers_count": user.get("followers_count")}
    return tweet, user


def write_tweet(app, pf: dict, tweet: dict, user: dict, from_info: dict | None = None) -> dict | None:
    tid, sn = str(tweet["tweet_id"]), screen_name(pf)
    url, text = status_url(sn, tid), tweet.get("text") or ""
    published = x_date(tweet.get("created_at"))
    estimated = not published
    published = published or today()
    ok, why = pass_filters(pf, url, {"title": x_title(text)}, text)
    if not ok:
        print(f"  [skip] {tid}  ({why})")
        return None
    author = (tweet.get("author") or {}).get("name") or user.get("name") or sn
    followers = (tweet.get("author") or {}).get("followers_count")
    ch = (pf.get("channels") or [{}])[0]
    ch_id, ch_name = ch.get("id", "tweets"), ch.get("name", "Tweets")

    d = app.store.new_article_dir(pf["id"], published, tid)
    header = (f"# {x_title(text)}\n\n- Source: {url}\n"
              f"- Published: {published}{' (estimated: fetch date)' if estimated else ''}\n"
              f"- Author: {author} (@{sn}){f' · {followers} followers' if followers else ''}\n"
              f"- Platform: {pf['name']} | {ch_name}\n"
              f"- Engagement: likes {tweet.get('favorites', '-')} · retweets {tweet.get('retweets', '-')}"
              f" · replies {tweet.get('replies', '-')} · views {tweet.get('views', '-')}\n\n---\n\n")
    body = text
    media = [m for m in (tweet.get("media") or []) if isinstance(m, dict)]
    links = [u for u in (m.get("media_url_https") or m.get("url") or m.get("media_url") for m in media) if u]
    if links:
        body += "\n\nAttachments:\n" + "\n".join(f"- {u}" for u in links)
    (d / "raw.md").write_text(header + body + "\n", encoding="utf-8")
    tcos = tcos_in(text)
    prev = (read_json(d / "meta.json", {}).get("outbound") or {}).get("urls") or []
    known = {u["tco"]: u["url"] for u in prev if isinstance(u, dict) and u.get("tco") and u.get("url")}
    outbound = (expand_all(tcos, pause=0.15, known={**known, **entity_urls(tweet)}) if tcos
                else {"urls": [], "primary": None, "expanded_at": today()})
    record = {
        "platform": pf["id"], "channel": ch_id, "channel_name": ch_name,
        "url": url, "slug": tid, "title": x_title(text),
        "published": published, "published_estimated": estimated,
        "author": author, "description": re.sub(r"\s+", " ", text)[:200], "keywords": "",
        "digest": "", "chars": len(text), "lang": tweet.get("lang") or pf.get("locale") or "",
        "source": "x", "tweet_id": tid,
        "thread_id": str(tweet.get("conversation_id")
                         or (tweet.get("legacy") or {}).get("conversation_id_str") or tid),
        "metrics": {k: tweet.get(k) for k in ("favorites", "retweets", "replies", "views")},
        "fetched_at": now_str(),
        "files": {"raw": "raw.md", "meta": "meta.json", "summary": "summary.md"},
        "summary_status": "pending",
        "outbound": outbound,
    }
    if from_info:
        record["from"] = from_info
    write_json(d / "meta.json", record)
    print(f"  [ok]   {published}  {len(text):>5} chars  {x_title(text)[:48]}")
    if outbound.get("primary"):
        print(f"         outbound primary={outbound['primary'][:72]}")
    return record


class XSource(Source):
    type = "tikhub_x"
    paid = True

    def _fresh(self, app, pf, tweets, since):
        done = app.store.existing_urls(pf["id"])
        sn = screen_name(pf)
        out = []
        for t in tweets:
            if status_url(sn, t["tweet_id"]) in done:
                continue
            d = x_date(t.get("created_at"))
            if since and d and d < since:
                continue
            out.append((d, t))
        return out

    def list(self, app, pf, opts):
        since = opt(opts, "since")
        _user, tweets = timeline(app, pf)
        if opt(opts, "new", False):
            rows = self._fresh(app, pf, tweets, since)
        else:
            rows = [(x_date(t.get("created_at")), t) for t in tweets]
            rows = [(d, t) for d, t in rows if not (since and d and d < since)]
        log(f"[{pf['id']}] @{screen_name(pf)}: {len(tweets)} tweets, showing {len(rows)}")
        for i, (d, t) in enumerate(rows[: opt(opts, "limit") or len(rows)], 1):
            print(f"{i:>3}. {d or '  ???     '}  {t['tweet_id']}  {x_title(t.get('text'))}")
        log(app.tikhub().cost_line("x"))

    def scan(self, app, pf, since, opts):
        _user, tweets = timeline(app, pf)
        rows = self._fresh(app, pf, tweets, since)
        return ScanResult(len(rows), 0, max((d for d, _ in rows), default=""), "1 request")

    def fetch(self, app, pf, opts):
        since, force = opt(opts, "since"), opt(opts, "force", False)
        user, tweets = timeline(app, pf)
        done = app.store.existing_urls(pf["id"])
        sn = screen_name(pf)
        todo = [t for t in tweets if force or status_url(sn, t["tweet_id"]) not in done]
        if since:
            kept = [t for t in todo if not x_date(t.get("created_at")) or x_date(t.get("created_at")) >= since]
            if len(kept) != len(todo):
                print(f"  [since {since}] dropped {len(todo) - len(kept)} older tweets")
            todo = kept
        if not opt(opts, "all", False):
            todo = todo[: opt(opts, "limit", app.default_limit)]
        print(f"[{pf['id']}] {len(todo)} candidates (have {len(done)}, timeline {len(tweets)})")
        ok = 0
        for i, t in enumerate(todo, 1):
            print(f"({i}/{len(todo)}) {t['tweet_id']}")
            try:
                ok += bool(write_tweet(app, pf, t, user))
            except Exception as e:  # noqa: BLE001
                print(f"  [err] {e}")
        print(f"[{pf['id']}] done: {ok} new")
        log(app.tikhub().cost_line("x"))
        return ok

    def fetch_url(self, app, pf, url, opts, from_info):
        from ..urls import parse_x_status
        sn, tid = parse_x_status(url)
        raw = app.tikhub().get(DETAIL, {"tweet_id": tid}, tag="x")
        tweet, user = normalize_detail(raw, tid, sn)
        if not (tweet.get("text") or "").strip():
            raise BlogsiftError(f"TikHub returned no tweet text: tweet_id={tid}")
        pf = {**pf, "x": {**(pf.get("x") or {}), "screen_name": sn}}
        rec = write_tweet(app, pf, tweet, user, from_info=from_info)
        if not rec:
            raise BlogsiftError("tweet not written (filtered out)")
        return rec
