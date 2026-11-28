"""X outbound links: expand t.co, follow the primary external article, and store it as the body.

X posts are mostly pointers; the learnable content lives behind the link. Runs strictly serially.
"""
from __future__ import annotations

import html as html_lib
import re
import subprocess
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

from .dates import now_str, today
from .http import READERS
from .store import read_json, write_json
from .urls import host_of, normalize_url

TCO_RE = re.compile(r"https://t\.co/[A-Za-z0-9]+")
SKIP_HOST_MARKERS = ("x.com", "twitter.com", "t.co")
LANDING_MARKERS = ("download", "careers", "luma.com", "youtube.com", "youtu.be")
FETCH_PATH_MARKERS = ("/blog", "/index/", "/news", "/engineering", "docs.", "frontier",
                      "security", "/research", "/post/", "/posts/")
MAX_BODY, MIN_BODY, DELAY = 80_000, 400, 1.1
CURL_UNREACHABLE = (5, 6, 7, 28, 35)  # proxy/DNS/connect/timeout/TLS: the other methods would hang the same way


def expand_tco(tco: str) -> tuple[str | None, str | None]:
    """Expand t.co with curl's default UA (a Chrome UA often gets 200 with no Location), then urllib."""
    last = None
    for args in (["curl", "-sSIL", "-o", "/dev/null", "-w", "%{url_effective}", "--max-time", "25",
                  "--max-redirs", "10", tco],
                 ["curl", "-sL", "-o", "/dev/null", "-w", "%{url_effective}", "--max-time", "25",
                  "--max-redirs", "10", tco]):
        try:
            proc = subprocess.run(args, capture_output=True, text=True, timeout=35)
            final = (proc.stdout or "").strip()
            if final.startswith("http") and "t.co/" not in final:
                return final, None
            if proc.returncode in CURL_UNREACHABLE:
                return None, f"t.co unreachable (curl exit {proc.returncode})"
            last = f"still:{final or proc.returncode}"
        except Exception as e:  # noqa: BLE001
            last = f"{type(e).__name__}: {e}"
    try:
        req = urllib.request.Request(tco, method="GET", headers={"User-Agent": "curl/8.0"})
        with urllib.request.urlopen(req, timeout=25) as resp:
            final = resp.geturl()
            if final and "t.co/" not in final:
                return final, None
            last = f"urllib_still:{final}"
    except Exception as e:  # noqa: BLE001
        last = f"{type(e).__name__}: {e}"
    return None, last or "expand_failed"


def is_x_like(url: str) -> bool:
    return any(m in host_of(url) for m in SKIP_HOST_MARKERS)


def expand_all(tcos: list[str], pause: float = 0.2, known: dict | None = None) -> dict:
    """known: tco -> expanded URL already resolved (TikHub entities or an earlier run); only the rest hit t.co."""
    urls, known = [], known or {}
    for tco in tcos:
        if known.get(tco):
            final = known[tco]
            urls.append({"tco": tco, "url": final, "host": host_of(final), "error": None})
            continue
        final, err = expand_tco(tco)
        urls.append({"tco": tco, "url": final, "host": host_of(final) if final else None, "error": err})
        time.sleep(pause)
    primary = next((u["url"] for u in urls if u.get("url") and not is_x_like(u["url"])), None)
    return {"urls": urls, "primary": primary, "expanded_at": today()}


def tcos_in(*texts: str) -> list[str]:
    seen, out = set(), []
    for text in texts:
        for m in TCO_RE.findall(text or ""):
            if m not in seen:
                seen.add(m)
                out.append(m)
    return out


def is_landing(url: str) -> bool:
    blob = f"{host_of(url)}{urlparse(url).path.lower()}"
    return any(m in blob or m in url.lower() for m in LANDING_MARKERS)


def should_fetch_body(tier: str, primary: str | None) -> tuple[bool, str]:
    tier = (tier or "").lower()
    if not primary:
        return False, "no_primary"
    if tier == "noise":
        return False, "noise"
    if is_landing(primary):
        return False, "landing_page"
    if tier == "signal":
        return True, "signal"
    blob = f"{host_of(primary)}{urlparse(primary).path.lower()}"
    for m in FETCH_PATH_MARKERS:
        if m in blob or m in primary.lower():
            return True, f"path:{m}"
    return False, "pulse_no_path_match"


def html_to_rough_md(raw: bytes) -> tuple[str, str]:
    text = raw.decode("utf-8", errors="replace")
    tm = re.search(r"<title[^>]*>(.*?)</title>", text, re.I | re.S)
    title = html_lib.unescape(re.sub(r"\s+", " ", tm.group(1)).strip()) if tm else ""
    body = text
    for pat in (r"(?is)<script[^>]*>.*?</script>", r"(?is)<style[^>]*>.*?</style>",
                r"(?is)<noscript[^>]*>.*?</noscript>", r"(?is)<!--.*?-->"):
        body = re.sub(pat, " ", body)
    body = re.sub(r"(?is)<br\s*/?>", "\n", body)
    body = re.sub(r"(?is)</p>|</h[1-6]>", "\n\n", body)
    body = re.sub(r"(?is)</li>", "\n", body)
    body = html_lib.unescape(re.sub(r"(?is)<[^>]+>", " ", body))
    body = re.sub(r"[ \t]+\n", "\n", body)
    body = re.sub(r"\n{3,}", "\n\n", body)
    return title, re.sub(r"[ \t]{2,}", " ", body).strip()


def parse_reader(text: str) -> tuple[str, str]:
    tm = re.search(r"^Title:\s*(.*)$", text, re.M)
    cm = re.search(r"Markdown Content:\s*\n(.*)\Z", text, re.S)
    content = cm.group(1).strip() if cm else "\n".join(text.splitlines()[3:]).strip()
    return (tm.group(1).strip() if tm else ""), content


def fetch_linked(app, url: str) -> tuple[str, str, str, str | None]:
    """Direct first (unless the host is a reader host); then r.jina.ai -> markdown.new. Never a bare t.co."""
    if app.http.transport_for(url) != "reader":
        raw, err = app.http.get_bytes(url)
        if raw and not err:
            if raw[:1] == b"<" or b"<html" in raw[:200].lower() or b"<!doctype" in raw[:200].lower():
                title, body = html_to_rough_md(raw)
            else:
                title, body = "", raw.decode("utf-8", errors="replace").strip()
            if len(body) >= MIN_BODY:
                return title or urlparse(url).path.rsplit("/", 1)[-1] or url, body, "direct", None
    errors = []
    for via, prefix in READERS:
        raw, err = app.http.get_bytes(prefix + url, timeout=90)
        if err or not raw:
            errors.append(f"{via}: {err or 'empty response'}")
            continue
        title, body = parse_reader(raw.decode("utf-8", errors="replace"))
        if len(body) < MIN_BODY:
            errors.append(f"{via}: short body {len(body)}")
            continue
        return title or url, body, via, None
    return "", "", READERS[-1][0], "; ".join(errors) or "all readers failed"


def find_dedupe(app, primary: str) -> str | None:
    """If the linked URL is already an article in the library (non-X), point to it instead."""
    target = normalize_url(primary)
    for pid in app.store.platform_ids():
        for d, m in app.store.iter_metas(pid):
            if m.get("source") == "x":
                continue
            u = normalize_url(m.get("url") or "")
            if u and (u == target or target.endswith(u) or u.endswith(target)):
                return f"{pid}/articles/{d.name}"
    return None


def write_linked(d: Path, meta: dict, url: str, title: str, body: str, via: str) -> None:
    body, fetched = body[:MAX_BODY], now_str()
    raw, tweet = d / "raw.md", d / "tweet.md"
    if not tweet.exists() and raw.exists():
        raw.rename(tweet)  # keep the post itself; raw.md becomes the linked article
    content = (f"# {title}\n\n- Linked: {url}\n- From post: {meta.get('url', '')}\n"
               f"- Fetched: {fetched} (via {via})\n\n---\n\n{body}\n")
    (d / "linked_raw.md").write_text(content, encoding="utf-8")
    raw.write_text(content, encoding="utf-8")
    meta["linked"] = {"url": url, "title": title, "chars": len(body), "via": via,
                      "fetched_at": fetched, "status": "done"}
    meta.setdefault("files", {}).update({"tweet": "tweet.md", "linked_raw": "linked_raw.md", "raw": "raw.md"})
    meta["chars"] = len(body)


def candidates(app, platform: str | None, slug: str | None, only_failed: bool) -> list[Path]:
    out = []
    for pid in ([platform] if platform else app.store.platform_ids()):
        for d, m in app.store.iter_metas(pid):
            if m.get("source") != "x":
                continue
            if slug and slug not in d.name:
                continue
            if only_failed and (m.get("linked") or {}).get("status") != "failed":
                continue
            out.append(d)
    return out


def process(app, d: Path, force: bool) -> tuple[str, str]:
    """Returns (status, reason) with status in ok | failed | skipped."""
    if (d / "linked_raw.md").exists() and not force:
        return "skipped", "already_has_linked_raw"
    mp = d / "meta.json"
    meta = read_json(mp, {})
    tier = ((meta.get("value") or {}).get("tier") or "").strip()
    texts = [(d / n).read_text(encoding="utf-8", errors="replace") for n in ("raw.md", "tweet.md") if (d / n).exists()]
    texts += [str(meta.get("description") or "")]
    prev = [u for u in (meta.get("outbound") or {}).get("urls") or [] if isinstance(u, dict)]
    texts += [u.get("tco", "") for u in prev]
    tcos = tcos_in(*texts)
    known = {u["tco"]: u["url"] for u in prev if u.get("tco") and u.get("url")}
    meta["outbound"] = (expand_all(tcos, pause=0.25, known=known) if tcos
                        else {"urls": [], "primary": None, "expanded_at": today()})
    write_json(mp, meta)
    primary = meta["outbound"]["primary"]
    if not tcos:
        return "skipped", "no_tco"
    dedupe = find_dedupe(app, primary) if primary else None
    if dedupe:
        meta["linked"] = {"url": primary, "status": "deduped", "dedupe_to": dedupe, "fetched_at": now_str()}
        write_json(mp, meta)
        return "skipped", f"dedupe:{dedupe}"
    go, reason = should_fetch_body(tier, primary)
    if not go:
        return "skipped", reason
    title, body, via, err = fetch_linked(app, primary)
    if err or len(body) < MIN_BODY:
        meta["linked"] = {"url": primary, "title": title or None, "chars": len(body or ""), "via": via,
                          "fetched_at": now_str(), "status": "failed", "error": err or f"short body {len(body)}"}
        write_json(mp, meta)
        return "failed", meta["linked"]["error"]
    write_linked(d, meta, primary, title, body, via)
    write_json(mp, meta)
    return "ok", f"via {via}, {len(body)} chars ({reason})"


def run(app, *, platform: str | None, slug: str | None, only_failed: bool, force: bool,
        limit: int | None, report: str | None) -> dict:
    items = candidates(app, platform, slug, only_failed)[: limit or None]
    force = force or only_failed
    result: dict[str, list] = {"ok": [], "failed": [], "skipped": []}
    print(f"{len(items)} X post(s) to process")
    for i, d in enumerate(items, 1):
        rel = f"{d.parent.parent.name}/{d.name}"
        try:
            status, reason = process(app, d, force)
        except Exception as e:  # noqa: BLE001
            status, reason = "failed", f"exception {type(e).__name__}: {e}"
        result[status].append({"dir": rel, "reason": reason})
        print(f"[{i}/{len(items)}] {status:<7} {rel}  {reason}")
        if report:
            write_json(Path(report), result)
        if i < len(items):
            time.sleep(DELAY)
    print(f"done: ok={len(result['ok'])} failed={len(result['failed'])} skipped={len(result['skipped'])}")
    return result
