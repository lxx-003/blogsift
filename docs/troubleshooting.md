# 常见问题排查

| 现象 | 原因 | 解决方法 |
|---|---|---|
| 抓取到的文章数量远少于 Sitemap 条目数 | Sitemap 里包含多种语言副本（如 `/de`、`/ja` 等） | 在 `discover.include` 中收窄正则，只保留原始语言路径 |
| 文章详情页提取不到发布日期 | 页面缺少 JSON-LD、`og` 元数据或 `<time>` 标签 | 配置 `list_meta`（Next.js RSC 用 `rsc_props`，带日期卡片用 `html_window`） |
| 正文末尾混入“相关文章”卡片 | 推荐阅读区块嵌套在正文容器内部 | 配置 `extract.body.truncate_at`，填入推荐卡片 HTML 中的特征标记 |
| 同一段客户证言在正文中重复出现两次 | 页面轮播组件在 DOM 中渲染了双份节点 | 已内置去重：长度 ≥ 25 字符的重复行仅保留一次 |
| 单页 HTML 体积达 4–5 MB，抓取偏慢 | Next.js RSC payload 把整页数据内联在了 HTML 中 | 属正常现象；请保持串行请求，切勿改为并发 |
| 采集异常中断后 `articles/` 下残留空目录 | 先创建目录再写入文件 | 以 `meta.json` 作为写入完成标记；下次运行 `fetch` 或 `index` 会自动清理既无 `meta.json` 又无 `summary.md` 的残留目录 |
| 连首页都报 `SSL_ERROR_SYSCALL` | 本地代理的 fake-ip DNS 干扰了该域名的 TLS 握手 | 将该域名加入本地 `blogsift.json` 的 `request.direct_hosts` |
| 列表呈现 `[标题 … Oct 30, 2026](url)` 时日期错位 | 日期出现在 URL 之前，`html_window` 只向后搜索导致整列错位一篇 | 改用 `list_meta.type = "md_rows"` |
| 频繁触发 403 或 Cloudflare 验证页 | 目标站启用了机器人防护，单纯换 UA 无效 | 在平台规则中配置 `"request": {"transport": "reader"}` |
| 直接请求只返回空白 HTML 壳子 | 页面依赖客户端 JavaScript 渲染 | 同上，启用 `reader` 通道获取渲染后的 Markdown |
| `--limit N` 抓回了几周前的旧文章 | 列表页存在置顶或轮播位，并非严格按时间倒序 | 设置 `discover.order_by = "list_date"`，或改用 `--since` 按日期过滤 |
| `Sept 28, 2026` 这类日期被静默跳过 | 标准库 `%b` 只识别三字母缩写 `Sep` | `norm_date` 已做兼容归一化；接入新站点时注意抽查四字母月份缩写 |
| 正文开头总是带有 `← Back to Blog` | 返回链接位于正文容器内部的顶部 | 配置 `extract.body.skip_until` 跳过前置冗余块 |
| 用 curl 抓 X 主页只返回 `<title>` | X 页面为前端 JS 壳且有登录墙 | 改用 `source_type: tikhub_x` |
| 微信公众号文章 `content_text` 为空 | 属于纯图片/视频类推文，属正常情况 | 人工标为 `noise`；注意失败的详情接口仍会扣费，且下次运行若未入库会重试 |
| 一条长 X 公告被拆成了多条独立文章 | 一条 Thread 包含多条推文 | 架构上按单条推文分别落盘，`meta.thread_id` 会保留同一个会话 ID |
| 刚发布的新文章被 `--since` 误判回退跳过 | 文章页内嵌日期与 RSS 时区不一致产生跨天偏差 | 已修复：经列表页或 RSS 确认过日期的候选不会被回退丢弃 |
