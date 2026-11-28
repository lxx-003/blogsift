"""End-of-run checks: articles still needing a summary, and X outbound links that failed."""
from __future__ import annotations


def collect(app, platform: str | None = None, since: str | None = None) -> dict[str, list[str]]:
    pids = [platform] if platform else [pf["id"] for pf in app.registry.all() if pf.get("enabled", True)]
    out: dict[str, list[str]] = {"pending_summary": [], "linked_failed": []}
    for pid in pids:
        for d, m in app.store.iter_metas(pid):
            day = (m.get("fetched_at") or "")[:10] or (m.get("published") or "")[:10]
            if since and day and day < since:
                continue
            rel = f"{pid}/{d.name}"
            tier = ((m.get("value") or {}).get("tier") or "").strip()
            st = (m.get("summary_status") or "").strip()
            has_summary = (d / "summary.md").is_file()
            if not has_summary and tier != "noise" and st != "skipped":
                out["pending_summary"].append(rel)
            if (m.get("linked") or {}).get("status") == "failed":
                out["linked_failed"].append(rel)
    return out
