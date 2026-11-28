# 新增站点指南

每个平台对应一份 JSON 规则文件。将你的规则放到 `blogsift.json` 同级的 `platforms/` 目录中；如果本地规则与内置预设的 `id` 相同，本地规则会完整替换内置预设。如果只想微调某几项（例如 `{"claude": {"baseline": "2026-11-01"}}`），可以直接在 `blogsift.json` 的 `overrides` 中做深度合并。编辑器可关联 `src/blogsift/schema/platform.schema.json` 进行字段校验与补全。

## 接入流程

1. 先手工确认三件事：**列表从哪里来**（优先级：RSS > 列表页 / Sitemap / 内嵌 JSON）、**正文在哪里**（外层容器标签或特征标记）、**日期与频道从哪里来**（RSS `pubDate`、JSON-LD、列表页元数据、`<time>` 或 `og` 标签）。
2. 编写 `platforms/<id>.json`，初期选择器可以写得宽松一些。
3. 运行 `blogsift doctor --platform <id>`：查看发现到的候选数量、列表日期覆盖率，以及抽取后正文的首尾预览。重点检查是否有导航栏、面包屑、CTA 按钮或“相关文章”混入正文。
4. 运行 `blogsift fetch --platform <id> --limit 1`，检查落盘的 `raw.md`，再运行 `blogsift index` 确认索引效果。

## 规则字段说明

| 字段 | 用途 |
|---|---|
| `discover.sources` | 按数组顺序合并候选；**第一个来源的顺序决定了“前 N 篇”的排序**。通常把列表页或 RSS 放在首位，Sitemap 放最后作为全量兜底。 |
| `discover.sources[].type` | `html_links`（用正则扫描列表页，捕获组 1 为 URL 或相对路径，可配 `base` 补全前缀）、`rss`（RSS/Atom，自带日期）、`sitemap`。 |
| `discover.include` / `exclude` | 用正则过滤出真实文章链接，剔除列表页本身、多语言副本（如 `/de`、`/ja`）、分类专题页等。 |
| `discover.order_by` | 设为 `list_date` 时，先按列表页提取到的日期降序排列，再截取前 N 篇。页面存在置顶或轮播位时必须配置。 |
| `list_meta` | 从列表页批量提取日期或频道：`rsc_props`（Next.js RSC：`slug_field`、`date_field`、`channel_field`）、`html_window`（`slug_re`、`date_re`、`window`）、`md_rows`（reader Markdown：`row_re` 需包含命名分组 `(?P<slug>)` 和 `(?P<date>)`）。 |
| `sitemap_dates` | **仅**用于读取 Sitemap 的 `lastmod` 作为排除依据。`lastmod` 只代表“最后修改时间”，因此仅能用来跳过明显早于 `--since` 的旧文章；命中者仍标记为“待核”（unverified）。 |
| `baseline` | 水位线日期（`YYYY-MM-DD`）。配合 `--since` 扫描时，早于水位线的已知日期候选直接归入历史存量，无日期候选则会触发全量探针（结果缓存在 `_probe_cache.json`）。不带 `--since` 全量回溯时忽略该字段。 |
| `channels` | 将某个频道设为 `enabled: false` 可在批量发现时跳过该频道（但显式指定 `fetch --url` 仍会抓取）。 |
| `filters` | 支持 `whitelist` / `blacklist`（按 slug 过滤）、`title_include_keywords` / `title_exclude_keywords` 与 `min_chars`（最短正文字数）。 |
| `extract.body.tag` + `marker` | 正文容器定位：匹配标签类型为 `tag` 且内容包含 `marker` 的元素，并按标签配对完整截取。 |
| `extract.body.skip_until` | 丢弃正文开头的冗余块（如面包屑、`← Back to blog`），从包含指定标记的区块之后开始保留。 |
| `extract.body.truncate_at` | 在指定标记处截断尾部噪音（如“相关文章”/ CTA；直接匹配原始 HTML，因此支持 `data-testid="blog-card"` 等属性特征）。 |
| `extract.date_regex` | 额外补充日期正则；默认已内置尝试 JSON-LD、`article:published_time` 与 `<time datetime>`。 |
| `request.transport` | `plain`（默认直连）、`reader`（`r.jina.ai` → `markdown.new`）或 `direct`（DoH + 固定 IP 直连）。 |
| `request.delay_ms` | 针对该站点的请求间隔（毫秒）。 |

## 四种常见接站手法（按推荐顺序）

### 1. 优先找 RSS：同时免费拿到排序与发布日期

```bash
for p in feed.xml rss.xml blog/rss.xml index.xml atom.xml; do
  curl -sS -o /dev/null -w "%{http_code} $p\n" "https://<site>/$p"
done
```

只要 feed 条目里带有 `pubDate` 或 `updated`，就把 `{"type": "rss"}` 放在 `discover.sources` 第一位，后续只需解决正文容器抽取即可。由于 RSS 通常只保留最近 N 篇文章，可在其后追加 `sitemap` 用于历史回溯。参考预设：`claude_dev`、`langchain`、`openrouter`。

### 2. 日期只出现在列表页卡片上：`html_window`

当文章详情页本身没有 JSON-LD、`og` 日期或 `<time>` 标签时，可以从列表卡片抓取日期：`slug_re` 匹配文章链接，`date_re` 在其后 `window` 个字符窗口内查找日期。建议把 `window` 设得略大于单张卡片的 HTML 长度；顶部导航栏里重复出现的链接因为附近没有日期，会自动被忽略。参考预设：`kimi`。

### 3. 本地代理破坏 TLS 握手：`direct`

典型症状：出现 `SSL_ERROR_SYSCALL` / `UNEXPECTED_EOF_WHILE_READING`，用 `openssl s_client` 能连上但拿不到对端证书，或解析出的 IP 落在 `198.18.0.0/15`（fake-ip 网段）。如果服务端或直连环境测试正常，说明站点本身没问题，只是本机网络链路被代理干扰。此时请把该域名添加到**你自己的** `blogsift.json` 的 `request.direct_hosts` 中（这属于本地网络环境特征，不应写死在共享的站点规则里）。`blogsift` 会通过 DNS-over-HTTPS 解析真实 IP 并直连，同时保留正确的 SNI 与 `Host` 头。

### 4. 遭遇 403 / Cloudflare / 纯客户端渲染：`reader`

在站点规则中设置 `"request": {"transport": "reader"}`。请求会依次经由 `r.jina.ai/<url>` 与 `markdown.new/<url>`，返回服务端渲染后的 Markdown：

- **正文**：`Title:` 行对应文章标题，`Markdown Content:` 之后的部分作为正文（`skip_until` 与 `truncate_at` 依然生效）。
- **列表**：`html_links.pattern` 需要匹配 Markdown 链接格式，例如 `\]\((https://site/blog/[a-z0-9-]+)\)`。
- **日期**：使用 `list_meta.type = "md_rows"`，用一条包含命名捕获组的正则同时提取 `slug` 与 `date`。

当列表中的日期位于 `](url)` **之前**时（如 OpenAI 博客），`html_window` 因为只向后查找会导致日期错位一篇，此时必须使用 `md_rows`。免费 reader 通道约有 20 RPM 的限流，配置 `JINA_API_KEY` 可提升配额。注意：reader 失败时有时也会返回 HTTP 200 并附带警告文本，`blogsift` 会把缺少 `Markdown Content:` 的响应视为失败并自动切换下一个通道。参考预设：`openai`、`llamaindex`、`perplexity`。

> **自检要点**：运行 `blogsift doctor --platform <id>` 时，`[list_meta] N entries` 的数量应接近候选文章总数，且抓回文章的 `published_estimated` 应为 `false`。若不匹配，先检查 `row_re`（确认日期在链接前还是链接后），再排查网络问题。

## 付费数据源

- **X 账号**（`tikhub_x`）：配置 `x.screen_name`，以及可选的 `skip_pinned` / `skip_retweets` / `skip_replies` / `min_chars`。每次 `list` / `fetch` / `updates` 消耗 1 次时间线 API 调用。模板见 [`examples/platforms/x_example.json`](../examples/platforms/x_example.json)。
- **微信公众号**（`tikhub_wechat`）：配置 `wechat.gh_id`（必须以 `gh_` 开头，`v2_…@finder` 视频号 ID 不可用）。可通过 `blogsift resolve-wechat --name "<公众号名称>"` 搜索获取。每次调用计费 $0.01（失败同样计费），建议 `timeout` ≥ 30 秒。列表结果默认缓存 6 小时（传入 `--refresh` 可强制刷新）。模板见 [`examples/platforms/wechat_example.json`](../examples/platforms/wechat_example.json)。

以上两种数据源均需在环境变量或 `blogsift.json` 同级 `.env` 中配置 `TIKHUB_API_KEY`。

## 编写数据源插件

自定义数据源需继承 `blogsift.sources.base.Source`，并实现 `list`、`scan`、`fetch`（以及可选的 `fetch_url`）方法，随后通过 Python 包的 `blogsift.sources` entry-point 分组注册：

```toml
[project.entry-points."blogsift.sources"]
my_source = "my_pkg.source:MySource"
```

注册完成后，平台规则中即可设置 `"source_type": "my_source"`。
