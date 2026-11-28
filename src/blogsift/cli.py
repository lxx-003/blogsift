"""blogsift command line."""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import sys
from pathlib import Path

from . import __version__, doctor, index, lint, outbound, status
from .app import App
from .config import CONFIG_NAME
from .dates import require_day
from .errors import BlogsiftError, UsageError
from .sources import source_for, source_type
from .sources.base import make_from_info
from .sources.wechat import DEFAULT_TIMEOUT, resolve_account
from .store import read_json, write_json
from .urls import normalize_url

PROMPTS_DIR = Path(__file__).parent / "prompts"

INIT_CONFIG = {
    "data_root": "data",
    "platform_dirs": ["platforms"],
    "use_presets": True,
    "request": {"direct_hosts": [], "reader_hosts": ["openai.com", "mp.weixin.qq.com"]},
    "overrides": {},
    "summary": {"language": "zh-CN"},
}


def reindex(app, pf=None) -> None:
    if pf:
        index.build_index(app, pf)
    index.build_root_index(app)


def warn_disabled(pf) -> None:
    if not pf.get("enabled", True):
        print(f"[warn] platform {pf['id']} has enabled=false (skipped by updates/index); running because named",
              file=sys.stderr)


# ---------------------------------------------------------------- commands
def cmd_init(app, a):
    root = Path(a.dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    cfg = root / CONFIG_NAME
    if cfg.exists():
        print(f"[skip] {cfg} already exists")
    else:
        write_json(cfg, INIT_CONFIG)
        print(f"[ok] wrote {cfg}")
    (root / "platforms").mkdir(exist_ok=True)
    print(f"[ok] {root / 'platforms'}  (your own platform rules; same id overrides a preset)")
    print("next: blogsift platforms && blogsift updates --since YYYY-MM-DD")


def cmd_platforms(app, a):
    for pf in app.registry.all():
        flag = "on " if pf.get("enabled", True) else "off"
        n = sum(1 for _ in app.store.iter_metas(pf["id"]))
        where = "preset" if "/presets/" in pf["_path"] else "local"
        print(f"[{flag}] {pf['id']:<24} {pf['name'][:34]:<34} {n:>4} stored  "
              f"[{source_type(pf)}/{where}]  {pf.get('home') or '-'}")


def cmd_list(app, a):
    pf = app.registry.load(a.platform)
    warn_disabled(pf)
    source_for(pf).list(app, pf, a)


def cmd_updates(app, a):
    since = a.since
    pfs = ([app.registry.load(p) for p in a.platform] if a.platform
           else [pf for pf in app.registry.all() if pf.get("enabled", True) and pf["id"] != "inbox"])
    results, skipped_paid, failed = [], [], 0
    for pf in pfs:
        src = source_for(pf)
        if src.paid and not a.allow_paid:
            skipped_paid.append(pf["id"])
            continue
        print(f"── {pf['id']} ──", file=sys.stderr)
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                r = src.scan(app, pf, since, a)
            results.append((pf["id"], r.new, r.unverified, r.latest, r.note))
        except Exception as e:  # noqa: BLE001
            failed += 1
            results.append((pf["id"], None, None, "", f"failed: {e}"))
        sys.stderr.write(buf.getvalue())
    print(f"# updates --since {since}")
    print(f"{'platform':<26} {'new':>4} {'?':>4}  {'latest':<10}  note")
    for pid, n, unv, latest, note in results:
        print(f"{pid:<26} {('?' if n is None else n):>4} {('?' if unv is None else unv):>4}  "
              f"{latest or '-':<10}  {note}")
    if skipped_paid:
        print(f"\npaid sources skipped ({len(skipped_paid)}; add --allow-paid): " + ", ".join(skipped_paid))
    if app._tikhub is not None:
        for tag in sorted(app.tikhub().calls):
            print(app.tikhub().cost_line(tag))
    print("new = dated (list/RSS/probe) >= since; ? = lastmod-only or undated candidates, not confirmed new.")
    return 1 if failed else 0


def cmd_fetch(app, a):
    if a.url:
        if a.platform:
            raise UsageError("use either --url or --platform, not both")
        return fetch_url(app, a)
    if not a.platform:
        raise UsageError("fetch needs --platform <id> or --url <url>")
    pf = app.registry.load(a.platform)
    warn_disabled(pf)
    app.store.cleanup_incomplete(pf["id"])
    source_for(pf).fetch(app, pf, a)
    reindex(app, pf)


def fetch_url(app, a):
    url = normalize_url(a.url)
    if not url:
        raise UsageError("--url is empty")
    from_info = make_from_info(a.from_type, a.from_id)
    hit = app.store.existing_urls_all(app.store.platform_ids()).get(url)
    if hit and not a.force:
        pid, d = hit
        print(f"[already] {pid}  {d}")
        if from_info:
            meta = read_json(d / "meta.json", {})
            meta["from"] = from_info
            write_json(d / "meta.json", meta)
            print(f"[from] patched type={from_info['type']}")
            reindex(app, app.registry.load(pid) if pid in app.registry.paths else None)
        return
    pf = app.registry.for_url(url)
    app.store.cleanup_incomplete(pf["id"])
    print(f"[fetch --url] {url} -> platform={pf['id']} ({source_type(pf)})")
    rec = source_for(pf).fetch_url(app, pf, url, a, from_info)
    reindex(app, pf)
    print(f"[ok] platform={pf['id']} slug={rec.get('slug')} published={rec.get('published')}")


def cmd_outbound(app, a):
    outbound.run(app, platform=a.platform, slug=a.slug, only_failed=a.only_failed, force=a.force,
                 limit=a.limit, report=a.report)


def cmd_index(app, a):
    pfs = [app.registry.load(a.platform)] if a.platform else app.registry.all()
    for pf in pfs:
        app.store.cleanup_incomplete(pf["id"])
    if a.platform:
        print(f"[{a.platform}] indexed {len(index.build_index(app, pfs[0]))} article(s)")
    else:
        n = index.build_root_index(app)
        print(f"[all] indexed {n} article(s) -> {app.store.root / 'README.md'}")


def cmd_status(app, a):
    res = status.collect(app, a.platform, a.since)
    for k, rows in res.items():
        print(f"{k}\t{len(rows)}")
    if a.verbose:
        for k, rows in res.items():
            if rows:
                print(f"\n# {k}")
                for r in rows:
                    print(f"  {app.store.root / r.split('/')[0] / 'articles' / r.split('/', 1)[1]}")
    return 0 if not any(res.values()) else 1


def cmd_doctor(app, a):
    return doctor.run(app, a.platform, fetch_n=a.fetch, allow_paid=a.allow_paid)


def cmd_lint(app, a):
    dirs = [Path(d) for d in a.dirs]
    if a.platform or a.all:
        pat = f"{a.platform}/articles/*" if a.platform else "*/articles/*"
        dirs += sorted(p for p in app.store.root.glob(pat) if p.is_dir())
    return lint.run(dirs, verbose=a.verbose, worst=a.worst, min_score=a.min_score, as_json=a.json)


def cmd_resolve_wechat(app, a):
    resolve_account(app, a.name, timeout=a.timeout or DEFAULT_TIMEOUT)


def cmd_cover(app, a):
    from . import cover
    res = cover.run(app, platform=a.platform, slug=a.slug, force=a.force, retry_failed=a.retry_failed,
                    dry_run=a.dry_run, limit=a.limit, workers=a.workers)
    if not a.dry_run and res["ok"]:
        reindex(app)
    return 1 if res["failed"] else 0


def cmd_site(app, a):
    from .site.build import build
    cfg = app.settings.data.get("site") or {}
    out = Path(a.out) if a.out else app.settings.resolve(cfg.get("out") or "dist/index.html")
    icon_dirs = [app.settings.resolve(d) for d in ([a.icons] if a.icons else cfg.get("icons_dirs") or [])]
    build(app, out, icon_dirs)
    print("  serve it over http to read raw bodies, e.g. python3 -m http.server -d " + str(out.parent))


def cmd_prompts(app, a):
    from . import cover
    lang = app.settings.data.get("summary", {}).get("language", "zh-CN")
    styles = cover.load_styles(app.settings, {**cover.DEFAULTS, **(app.settings.data.get("cover") or {})})
    info = {"summary_language": lang,
            "files": sorted(str(p) for p in PROMPTS_DIR.rglob("*.md")),
            "cover_blueprint": str(cover.BLUEPRINT),
            "cover_styles": {k: [str(v["meta"]), str(v["style"])] for k, v in sorted(styles.items())}}
    print(json.dumps(info, ensure_ascii=False, indent=2))


# ---------------------------------------------------------------- parser
def day(v: str) -> str:
    try:
        return require_day(v)
    except UsageError as e:
        raise argparse.ArgumentTypeError(str(e)) from e


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="blogsift", description="Sift blogs, X and WeChat into a local knowledge base.")
    p.add_argument("--version", action="version", version=f"blogsift {__version__}")
    p.add_argument("--config", help=f"path to {CONFIG_NAME} (default: $BLOGSIFT_CONFIG or nearest in cwd/parents)")
    p.add_argument("--data", help="override data_root")
    sub = p.add_subparsers(dest="cmd", required=True)

    def add(name, fn, help_):
        sp = sub.add_parser(name, help=help_, description=help_)
        sp.set_defaults(func=fn)
        return sp

    def paid_opts(sp):
        sp.add_argument("--pages", type=int, default=1, help="WeChat list pages (tikhub_wechat)")
        sp.add_argument("--refresh", action="store_true", help="ignore the WeChat list cache (billed)")
        sp.add_argument("--timeout", type=int, default=None, help="TikHub timeout seconds (WeChat default 90)")

    sp = add("init", cmd_init, f"create {CONFIG_NAME} and platforms/ in a directory")
    sp.add_argument("dir", nargs="?", default=".")

    add("platforms", cmd_platforms, "list configured platforms and stored counts")

    sp = add("list", cmd_list, "show candidates for one platform (writes nothing)")
    sp.add_argument("--platform", required=True)
    sp.add_argument("--limit", type=int, default=None)
    sp.add_argument("--since", type=day, default=None, metavar="YYYY-MM-DD")
    sp.add_argument("--new", action="store_true", help="hide already-stored candidates")
    sp.add_argument("--probe-dates", type=int, default=0, metavar="N", help="probe publish dates of N undated candidates")
    paid_opts(sp)

    sp = add("updates", cmd_updates, "scan all enabled platforms for new articles (writes nothing)")
    sp.add_argument("--since", type=day, required=True, metavar="YYYY-MM-DD")
    sp.add_argument("--platform", action="append", default=None, help="only these platforms (repeatable)")
    sp.add_argument("--allow-paid", action="store_true", help="include paid TikHub sources (X / WeChat)")
    sp.add_argument("--probe-dates", type=int, default=0, metavar="N")
    paid_opts(sp)

    sp = add("fetch", cmd_fetch, "fetch articles of a platform, or one --url, into the library")
    sp.add_argument("--platform", default=None)
    sp.add_argument("--url", default=None, help="single URL: known site -> its platform, else inbox")
    sp.add_argument("--from-type", default=None, help="write meta.from.type (which channel brought it in)")
    sp.add_argument("--from-id", default=None, help="write meta.from.id")
    sp.add_argument("--limit", type=int, default=None)
    sp.add_argument("--since", type=day, default=None, metavar="YYYY-MM-DD")
    sp.add_argument("--all", action="store_true", help="ignore --limit")
    sp.add_argument("--probe-dates", type=int, default=0, metavar="N")
    sp.add_argument("--force", action="store_true", help="refetch already-stored articles")
    paid_opts(sp)

    sp = add("outbound", cmd_outbound, "expand X t.co links and fetch linked articles as the body")
    sp.add_argument("--platform", default=None, help="only this platform (default: every stored X post)")
    sp.add_argument("--slug", default=None, help="only article dirs containing this (e.g. tweet id)")
    sp.add_argument("--only-failed", action="store_true", help="retry meta.linked.status=failed")
    sp.add_argument("--force", action="store_true", help="refetch even if linked_raw.md exists")
    sp.add_argument("--limit", type=int, default=None)
    sp.add_argument("--report", default=None, help="write a JSON report here")

    sp = add("index", cmd_index, "rebuild _index.md / _index.json and the library README.md")
    sp.add_argument("--platform", default=None)

    sp = add("status", cmd_status, "pending summaries and failed outbound links (exit 1 if any)")
    sp.add_argument("--platform", default=None)
    sp.add_argument("--since", type=day, default=None, metavar="YYYY-MM-DD", help="by fetched_at (or published)")
    sp.add_argument("-v", "--verbose", action="store_true")

    sp = add("doctor", cmd_doctor, "validate a platform rule and dry-run discovery/extraction")
    sp.add_argument("--platform", required=True)
    sp.add_argument("--fetch", type=int, default=1, metavar="N", help="extract the first N candidates (default 1)")
    sp.add_argument("--allow-paid", action="store_true")

    sp = add("lint", cmd_lint, "optional style check for Chinese summaries")
    sp.add_argument("dirs", nargs="*")
    sp.add_argument("--platform")
    sp.add_argument("--all", action="store_true")
    sp.add_argument("-v", "--verbose", action="store_true")
    sp.add_argument("--worst", type=int, default=0)
    sp.add_argument("--min-score", type=int, default=80)
    sp.add_argument("--json", action="store_true")

    sp = add("resolve-wechat", cmd_resolve_wechat, "WeChat account name -> gh_ id candidates (1 paid call)")
    sp.add_argument("--name", required=True)
    sp.add_argument("--timeout", type=int, default=None)

    sp = add("cover", cmd_cover, "assign cover styles; render covers whose cover_prompt.json exists (image API, billed)")
    sp.add_argument("--platform", default=None)
    sp.add_argument("--slug", default=None, help="only article dirs containing this")
    sp.add_argument("--limit", type=int, default=None)
    sp.add_argument("--workers", type=int, default=None, help="parallel requests (default cover.workers = 4)")
    sp.add_argument("--dry-run", action="store_true", help="show style and prompt state per article; write and call nothing")
    sp.add_argument("--retry-failed", action="store_true", help="include cover.status=failed")
    sp.add_argument("--force", action="store_true", help="regenerate even when a cover exists")

    sp = add("site", cmd_site, "build a self-contained static site (dist/index.html) from the library")
    sp.add_argument("--out", default=None, help="output html path (default: site.out or dist/index.html)")
    sp.add_argument("--icons", default=None, help="extra icons dir: <platform_id>.png|svg overrides bundled icons")

    add("prompts", cmd_prompts, "print paths of the summary / triage prompt files (for agents)")
    return p


def main(argv=None) -> int:
    a = build_parser().parse_args(argv)
    try:
        app = App.create(a.config, a.data)
        return int(a.func(app, a) or 0)
    except BlogsiftError as e:
        print(f"[x] {e}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
