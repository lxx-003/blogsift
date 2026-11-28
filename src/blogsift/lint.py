"""Optional style check for Chinese summaries (summary.md + meta.digest). Not a completion gate.

Flags AI-flavoured Chinese patterns: contrast clichés (不是X而是Y), dashes, bold overuse,
stock phrases (本质上/赋能/闭环...), over-long paragraphs, and card-level H1/digest issues.
Rule names (neg, dash, bold, ...) are stable keys; the patterns themselves target zh-CN text.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

# contrast clichés: 不是X，是Y / 不是X而是Y / 不靠X，靠Y / 不在X，在Y / 不叫X，叫Y / X，而不是Y / 而非
NEG = re.compile(
    r"不是[^。！？\n]{1,30}?[，,；]?\s*(?:而|才|就)?是"
    r"|不靠[^。！？\n]{1,30}?[，,]\s*(?:而是)?靠"
    r"|不在[^。！？\n]{1,30}?[，,]\s*(?:而)?在"
    r"|不叫[^。！？\n]{1,20}?[，,]\s*叫"
    r"|而不是|而非"
)
DASH = re.compile(r"——|—(?!—)")
BOLD = re.compile(r"\*\*[^*\n]+?\*\*")
BOLD_COLON_BULLET = re.compile(r"^\s*[-*]\s+\*\*[^*\n]{1,30}\*\*\s*[：:]", re.M)
JUDGE_TAG = re.compile(r"[（(]判断[）)]|^\s*[-*]\s*判断[：:]", re.M)
CLICHE = re.compile(
    r"真正的?|本质上?|最锋利|值得抄|最值得|最该|落点|关键在于|换句话说|说白了|值得注意的是"
    r"|总的来说|本文介绍|不仅[^。]{1,20}更|赋能|闭环|底层逻辑|护城河|一针见血|一语道破"
    r"|这才是|才是关键|划重点|不难看出|毋庸置疑"
)
# punchline couplets at paragraph end (NEG/CLICHE cover the other closers)
COUPLET = re.compile(r"[^。\n]{2,12}的是[^，。\n]{1,12}，[^。\n]{0,4}的是[^，。\n]{1,12}。")

# a bold lead sentence in numbered items does not count as bold overuse
# v4 skeleton (30 秒速读 / bold conclusion lines) is a note only; older skeletons (一句话 / 元信息表 / 展开 / 关键数字) are penalized
NUM_H2 = re.compile(r"^##\s+\d{1,2}[.、]")
CONCL = re.compile(r"^\*\*[^*\n]+\*\*\s*$")
LEAD_BOLD = re.compile(r"^(\s*\d+[.)]\s+)\*\*[^*\n]+?\*\*")
LEGACY = re.compile(r"^>\s*\*\*一句话\*\*|^\|\s*项\s*\|\s*值\s*\||^##\s+(?:展开|关键数字)\s*$", re.M)
V4_SKELETON = re.compile(r"^##\s+30\s*秒速读\s*$|^##\s+编者注\s*$", re.M)
PLAIN_SKIP = re.compile(r"^\s*(?:[-*+]\s|\d+[.)]\s|#|>|\||```)")
LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s")

# per-summary limits
LIMITS = {"neg": 1, "dash": 2, "bold": 3, "bold_bullet": 0, "judge_tag": 0, "cliche": 1, "couplet": 0,
          "long_para": 0, "long_item": 0, "legacy": 0}
WEIGHTS = {"neg": 8, "dash": 3, "bold": 2, "bold_bullet": 3, "judge_tag": 4, "cliche": 5, "couplet": 6,
           "long_para": 4, "long_item": 3, "legacy": 6}


def conclusion_lines(md: str) -> set[int]:
    """Line numbers of v4 conclusion lines (first non-empty bold line after a numbered H2)."""
    lines = md.splitlines()
    hit = set()
    for i, l in enumerate(lines):
        if not NUM_H2.match(l):
            continue
        j = i + 1
        while j < len(lines) and not lines[j].strip():
            j += 1
        if j < len(lines) and CONCL.match(lines[j].strip()):
            hit.add(j)
    return hit


def long_paras(md: str, skip: set[int]) -> int:
    n = 0
    for i, l in enumerate(md.splitlines()):
        if i in skip or not l.strip() or PLAIN_SKIP.match(l):
            continue
        if wlen(l) > 150:
            n += 1
    return n


def long_items(md: str) -> int:
    return sum(1 for l in md.splitlines() if LIST_ITEM.match(l) and wlen(l) > 200)


def h1_of(md: str) -> str:
    m = re.search(r"^#\s+(.+?)\s*$", md, re.M)
    return m.group(1) if m else ""


def body_of(md: str) -> str:
    """Body without table rows, so table punctuation is not counted."""
    return "\n".join(l for l in md.splitlines() if not l.lstrip().startswith("|"))


def count(md: str) -> dict:
    concl = conclusion_lines(md)
    lines = md.splitlines()
    b = body_of("\n".join(LEAD_BOLD.sub(r"\1", l) for i, l in enumerate(lines) if i not in concl))
    return {
        "neg": len(NEG.findall(b)),
        "dash": len(DASH.findall(b)),
        "bold": len(BOLD.findall(b)),
        "long_para": long_paras(md, concl),
        "long_item": long_items(md),
        "legacy": len(LEGACY.findall(md)),
        "bold_bullet": len(BOLD_COLON_BULLET.findall(b)),
        "judge_tag": len(JUDGE_TAG.findall(b)),
        "cliche": len(CLICHE.findall(b)),
        "couplet": len(COUPLET.findall(b)),
    }


def lint_card(h1: str, digest: str) -> list[str]:
    """Card level: H1 + digest are what readers actually scan, so rules are stricter."""
    issues = []
    if NEG.search(h1):
        issues.append("h1:contrast")
    if CLICHE.search(h1):
        issues.append("h1:cliche")
    if wlen(h1) > 36:
        issues.append(f"h1:too-long({wlen(h1)})")
    if h1.count("：") + h1.count(":") > 1:
        issues.append("h1:multi-colon")
    if not digest:
        issues.append("digest:missing")
        return issues
    if NEG.search(digest):
        issues.append("digest:contrast")
    if CLICHE.search(digest):
        issues.append("digest:cliche")
    if DASH.search(digest):
        issues.append("digest:dash")
    n = wlen(digest)
    if not 45 <= n <= 130:
        issues.append(f"digest:length({n})")
    return issues


def score(c: dict, card: list[str]) -> int:
    s = 100
    for k, lim in LIMITS.items():
        over = max(0, c[k] - lim)
        s -= over * WEIGHTS[k]
    s -= 8 * len(card)
    return max(0, s)


def wlen(s: str) -> int:
    """Length as read by humans: one per CJK char, one per latin/number word ("GPT-5.6 Cyber" = 2)."""
    return len(re.findall(r"[\u4e00-\u9fff]", s)) + len(re.findall(r"[A-Za-z0-9][A-Za-z0-9.\-_/$%,]*", s))


def zh_chars(md: str) -> int:
    """Body length (tables excluded)."""
    return wlen(body_of(md))


def lint_text(md: str, digest: str, path: str = "") -> dict:
    c = count(md)
    card = lint_card(h1_of(md), digest)
    over = [f"{k}={c[k]}>{LIMITS[k]}" for k in LIMITS if c[k] > LIMITS[k]]
    n = zh_chars(md)
    notes = ["legacy v4 skeleton (速读/编者注/结论行)"] if V4_SKELETON.search(md) or conclusion_lines(md) else []
    return {"path": path, "h1": h1_of(md), "digest": digest, "chars": n, "counts": c,
            "card": card, "over": over, "notes": notes, "score": score(c, card)}


def lint_dir(d: Path) -> dict | None:
    sp = d / "summary.md"
    if not sp.exists():
        return None
    md = sp.read_text(encoding="utf-8")
    digest = ""
    if (d / "digest.txt").exists():
        digest = (d / "digest.txt").read_text(encoding="utf-8").strip()
    elif (d / "meta.json").exists():
        try:
            digest = (json.loads((d / "meta.json").read_text(encoding="utf-8")).get("digest") or "").strip()
        except json.JSONDecodeError:
            pass
    return lint_text(md, digest, str(d))



def run(dirs: list[Path], *, verbose=False, worst=0, min_score=80, as_json=False) -> int:
    rs = [r for r in (lint_dir(d) for d in dirs) if r]
    if not rs:
        print("no summary.md to check")
        return 2
    if as_json:
        print(json.dumps(rs, ensure_ascii=False, indent=1))
        return 0 if all(r["score"] >= min_score for r in rs) else 1
    show = sorted(rs, key=lambda r: r["score"])[:worst] if worst else (rs if verbose or len(rs) <= 12 else [])
    for r in show:
        print(f"[{r['score']:>3}] {r['path']}")
        print(f"      H1: {r['h1']}")
        if r["over"] or r["card"]:
            print(f"      over limit: {', '.join(r['over'] + r['card'])}")
        if r["notes"]:
            print(f"      notes: {', '.join(r['notes'])}")
    n = len(rs)
    ok = sum(r["score"] >= min_score for r in rs)
    print(f"\n{n} summaries · mean score {sum(r['score'] for r in rs) / n:.1f} · passing (>={min_score}) {ok}/{n}")
    for k in LIMITS:
        hit = sum(r["counts"][k] > LIMITS[k] for r in rs)
        print(f"  {k:<11} over-limit {hit:>3}/{n}  total {sum(r['counts'][k] for r in rs)}")
    return 0 if ok == n else 1
