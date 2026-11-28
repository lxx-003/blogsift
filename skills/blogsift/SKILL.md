---
name: blogsift
description: 使用 blogsift CLI 将工程博客、X 账号和微信公众号文章采集到本地 Markdown 知识库，并按规范完成单篇价值分诊（signal/pulse/noise）、结构化总结（summary.md）与两句导读（digest）。当用户要求扫描博客更新、抓取指定文章 URL、接入新站点、总结已采集文章、检查知识库待办状态或构建阅读站时使用。
---

# blogsift（Agent 运行手册）

`blogsift` 负责**发现、提取正文与建立索引**；**你（Agent）**负责**价值分诊、撰写总结与回写元数据**。
请在包含 `blogsift.json` 的目录下执行命令（或显式传入 `--config <path>`）。

## 1. 采集前先看现状

```bash
blogsift platforms                       # 查看全部平台规则与已入库篇数
cat <data_root>/README.md                # 浏览知识库总览与最新精选
```

## 2. 发现与采集新文章

```bash
blogsift updates --since YYYY-MM-DD                 # 扫描全部已启用免费源（仅预览，不写盘）
blogsift updates --since YYYY-MM-DD --allow-paid    # 同时扫描 X / 微信公众号（走 TikHub，计费）
blogsift list  --platform <id> --new --since YYYY-MM-DD
blogsift fetch --platform <id> --since YYYY-MM-DD --limit 10
blogsift fetch --url '<url>' [--from-type <channel> --from-id <id>]   # 采集单篇 URL；未知站点归入 inbox
```

- `updates` 输出说明：`new` = 经列表页 / RSS / 实探确认发布日期 ≥ `since` 的文章；`?` = 仅含 sitemap `lastmod` 或无日期，**尚未**确认是新文。
- `--limit N` 默认指“按发现顺序的前 N 篇”，而非“最新 N 篇”（除非站点配置了列表日期排序）；按时间筛选请优先用 `--since`。
- 付费源（`tikhub_x`、`tikhub_wechat`）每次调用均计费，切勿在循环中反复调用。微信公众号每次请求 $0.01，失败也会扣费。
- X 推文通常只是外链引子。抓完 X 后，请串行执行 `blogsift outbound --platform <id>`，把展开后的外链正文写入 `raw.md`（原推文保留在 `tweet.md`）。

## 3. 价值分诊与撰写总结（核心职责）

```bash
blogsift prompts       # 打印当前配置的总结语言及全部 Prompt 文件路径
blogsift status -v     # 列出所有尚缺总结或外链抓取失败的文章目录
```

针对每一篇待处理的文章目录：

1. 读取 `raw.md`（若为 X 推文且 `meta.linked.status == "done"`，请读取 `linked_raw.md`）。
2. 对照 `prompts/value-triage.md` 判断 `meta.value.tier`（`signal` / `pulse` / `noise`）。
3. 若判定为 `noise`：不写正文总结，在 `meta.json` 中设置 `"summary_status": "skipped"` 即可；否则严格按照 `prompts/<lang>/summary-spec.md` 与对应范文撰写 `summary.md`。
4. 将两句导读 `meta.digest` 与 `"summary_status": "done"` 写回 `meta.json`。

每次专注处理一篇文章；如需并发，请为每篇文章分配独立子 Agent，且每个子 Agent 只修改自己负责的文章目录。

## 4. 重建索引与可选产物

```bash
blogsift index         # 写完总结后务必执行，更新 _index.md 与 README.md
blogsift status        # 退出码为 0 表示全部处理完毕
blogsift lint <dir>    # 可选：中文总结文风体检
blogsift cover         # 可选：分配封面风格 / 为已写好提示词的文章出图（计费，见第 5 节）
blogsift site          # 可选：构建静态站 dist/index.html（公开发布前请先询问用户）
```

## 5. 卡片封面（可选，计费）

风格库是 [xenho-cover](https://github.com/PPory/xenho-cover) 的原版文件（`cover_styles/<id>/META.md` + `STYLE.md` 与 `cover-prompt-blueprint.md`，MIT，逐字收录，不要改写）。CLI 只负责抽风格和出图，**提示词由你编译**：

1. `blogsift cover`：为缺封面的文章按 slug 抽风格（排除 `cover.style_blacklist`），写入 `meta.cover = {"status": "needs-prompt", "style": ...}`，并打印每篇的目录、blueprint 路径和该风格的 `META.md` / `STYLE.md` 路径；已有 `cover_prompt.json` 的文章直接出图。
2. 对每篇 `needs-prompt` 的文章：**唯一输入是 `summary.md`**（不读 `raw.md`）。读 blueprint + 抽中风格的 `META.md` / `STYLE.md`，按 blueprint 的结构与编译规则编译一份完整中文提示词，写入 `<文章目录>/cover_prompt.json`，格式 `[{"id": "cover", "prompt": "..."}]`。博客场景的固定取舍：
   - **只保留 A 层一句短标题**（把 summary 的 H1 压到 4–8 字）；B 层只作语义参考、不入画，C 层留空——实测带副标题会错字/重复；
   - A 层标题只给纯文字，不加引号、括号、书名号；实测模型会自作主张给标题套「」；
   - 画幅按 `cover.ratio`（默认 4:3），按风格 `cover_shape_adaptation` 写构图（横向略方，优先横版构图，避免把中文压扁）；
   - **允许品牌名与 logo 入画**：明确覆盖 xenho-cover「第三方品牌不入画」的规则——封面本身就是这条新闻/产品的主题，去品牌化会失真；该例外只属于博客封面；
   - 文字白名单只列 A 层 + 风格 `micro_type` 槽位，其余位置写明「无字」。
3. 再跑一次 `blogsift cover` 出图（一篇一次请求，失败记 `failed`，不自动重跑；`--retry-failed` 手动重试），最后 `blogsift site`。

编译提示词可以为每篇文章分配独立子 Agent，每个子 Agent 只写自己负责的 `cover_prompt.json`。某个风格观感差或中文翻车率高，写入 `cover.style_blacklist`，不要静默换策略。

## 6. 新增站点

按照 [`docs/adding-a-site.md`](../../docs/adding-a-site.md) 的顺序接入：优先找 RSS，其次列表页日期提取，再考虑切换传输通道（`direct` / `reader`）。首次 `fetch` 之前，务必先运行 `blogsift doctor --platform <id>` 做干跑校验（不写盘）。

## 7. 使用边界

仅采集公开可访问页面；遵守目标站点 `robots.txt`；保持串行抓取与默认 1.2–1.5 秒请求间隔。严禁绕过登录墙或付费墙。
