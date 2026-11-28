"""On-disk layout: <data_root>/<platform>/articles/<YYYY-MM-DD>-<slug>/{meta.json,raw.md,summary.md}."""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

from .dates import today
from .urls import normalize_url


def read_json(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def write_json(path: Path, obj, indent: int = 2) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=indent) + "\n", encoding="utf-8")


class Store:
    def __init__(self, root: Path):
        self.root = Path(root)

    def pdir(self, pid: str) -> Path:
        return self.root / pid

    def articles(self, pid: str) -> Path:
        return self.pdir(pid) / "articles"

    def platform_ids(self) -> list[str]:
        if not self.root.is_dir():
            return []
        return sorted(p.name for p in self.root.iterdir() if (p / "articles").is_dir())

    def new_article_dir(self, pid: str, published: str | None, slug: str) -> Path:
        d = self.articles(pid) / f"{published or today()}-{slug}"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def iter_metas(self, pid: str):
        root = self.articles(pid)
        if not root.is_dir():
            return
        for d in sorted(root.iterdir()):
            meta = read_json(d / "meta.json") if d.is_dir() else None
            if isinstance(meta, dict):
                yield d, meta

    def existing_urls(self, pid: str) -> dict[str, Path]:
        return {m["url"]: d for d, m in self.iter_metas(pid) if m.get("url")}

    def existing_urls_all(self, pids) -> dict[str, tuple[str, Path]]:
        out: dict[str, tuple[str, Path]] = {}
        for pid in pids:
            for u, d in self.existing_urls(pid).items():
                out[u] = (pid, d)
                out.setdefault(normalize_url(u), (pid, d))
        return out

    def collect_records(self, pid: str) -> list[dict]:
        out = []
        for d, rec in self.iter_metas(pid):
            rec["_dir"] = d.name
            rec["_has_summary"] = (d / "summary.md").exists()
            rec["summary_status"] = "done" if rec["_has_summary"] else rec.get("summary_status") or "pending"
            out.append(rec)
        out.sort(key=lambda r: (r.get("published") or "", r["_dir"]), reverse=True)
        return out

    def cleanup_incomplete(self, pid: str) -> int:
        """Remove dirs left by an interrupted fetch (no meta.json). Never touch dirs with summary.md."""
        root = self.articles(pid)
        if not root.is_dir():
            return 0
        removed = 0
        for d in sorted(root.iterdir()):
            if not d.is_dir() or (d / "meta.json").exists() or (d / "summary.md").exists():
                continue
            try:
                shutil.rmtree(d)
                removed += 1
                print(f"  [cleanup] removed incomplete dir {d.name}")
            except OSError as e:
                print(f"  [warn] cleanup failed {d.name}: {e}", file=sys.stderr)
        return removed

    def cache_path(self, pid: str, name: str) -> Path:
        return self.pdir(pid) / name

    def load_cache(self, pid: str, name: str) -> dict:
        return read_json(self.cache_path(pid, name), {}) or {}

    def save_cache(self, pid: str, name: str, obj) -> None:
        write_json(self.cache_path(pid, name), obj, indent=1)
