# Summary spec (en · short prompt)

Write `summary.md` for one article. Card fields (H1 + digest) and value tiers follow the second half. Tier rubric: [`../value-triage.md`](../value-triage.md). Few-shot examples currently exist in zh-CN only ([`../zh-CN/summary-examples.md`](../zh-CN/summary-examples.md)); the structure carries over.

## 1. Body prompt

Read the article and write a structured summary in the configured language (`summary.language`):

1. Open with 2–4 sentences: problem + approach + result/conclusion.
2. Then follow the logic: problem and root cause → solution/architecture → key mechanisms and trade-offs → evidence → takeaways.
3. Keep key terms, numbers, comparisons and the author's explicit judgments. Add nothing the source does not say.
4. Use `##` section headings and bullets; tables when they help.
5. Cover the whole argument; compress repetition and marketing.

Do not force a numbered "bold sentence + explanation" list.

## 2. Length (soft)

| Source | Target |
|---|---|
| < ~1,500 words, or `pulse` | short: core points + 2–3 sections |
| 1,500–10,000 | ~400–700 words |
| > 10,000 | ~700–1,000 words |

## 3. Card: H1 + digest

- **H1** (first line of `summary.md`): subject + what it did / found / claims. One idea, at most one colon, no meta-commentary ("the real secret…").
- **digest** (`meta.digest`, not in `summary.md`): exactly 2 sentences. 1) a concrete mechanism or number, not repeating the H1; 2) the boundary: preconditions, cost, data source (self-reported?), scope.
- The same key number or conclusion appears in only one of H1 / digest.

## 4. Write back

```json
"digest": "...", "summary_status": "done",
"value": {"tier": "signal", "reason": "...", "audience": "...", "tagged_at": "YYYY-MM-DD"}
```

Then run `blogsift index`.

## 5. Special cases

| Case | Handling |
|---|---|
| `noise` | no full summary; optional one-line digest |
| `pulse` | same prompt, short |
| X post with `meta.linked.status = done` | summarize `linked_raw.md` only |
| Press release / partnership | less vision and testimonials, more mechanism and limits |
