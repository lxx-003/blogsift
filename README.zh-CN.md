# blogsift

> 本项目主文档 [`README.md`](README.md) 已全面中文化；本文件与之保持同步，方便已有链接继续访问。

**把工程博客、X 账号与微信公众号收进本地 Markdown 知识库，再交给编程 Agent 完成价值分诊与结构化总结。**

![Python](https://img.shields.io/badge/Python-%E2%89%A53.10-3776AB?logo=python&logoColor=white)
![Dependencies](https://img.shields.io/badge/dependencies-stdlib%20only-2ea44f)
![License](https://img.shields.io/badge/License-MIT-blue)

---

`blogsift` 是一个为 **AI 编程 Agent（Claude Code、Codex、Cursor、Devin 等）** 原生设计的本地知识库采集与管理 CLI：它把**确定性的脏活**（发现文章、穿透难抓站点、提取正文、展开推文外链、建索引、生成阅读站）留在本地命令行完成，把**需要判断力的工作**（价值分诊、写总结与导读）交给 Agent。

```text
  工程博客 / 单篇 URL / X / 公众号
               │
               ▼  blogsift updates / fetch / outbound
      data/<platform>/articles/<date>-<slug>/raw.md (+ meta.json)
               │
               ▼  Agent 分诊（signal / pulse / noise）& 撰写总结
            summary.md + meta.digest (+ qa.md)
               │
               ▼  blogsift index / cover / site
     data/README.md + _index.md + dist/index.html（本地静态阅读站）
```

**在线演示**：[lxx-003.github.io/blogsift](https://lxx-003.github.io/blogsift/)，即 `blogsift site` 生成的阅读站，31 个内置平台各收 1 篇示例，附 AI 总结与封面，源文件在 [`docs/`](docs/)。示例文章版权归原作者，仅作功能展示，如有侵权请提 Issue 删除。

## 目录

- [核心特性](#核心特性)
- [安装](#安装)
- [内置预设平台](#内置预设平台)
- [完整使用指南](#完整使用指南)
  - [1. 初始化知识库](#1-初始化知识库)
  - [2. 发现与采集文章](#2-发现与采集文章)
  - [3. 接入 Agent 完成价值分诊与总结](#3-接入-agent-完成价值分诊与总结)
  - [4. 生成静态网页阅读站](#4-生成静态网页阅读站)
  - [5. 进阶：采集 X 账号与微信公众号（TikHub）](#5-进阶采集-x-账号与微信公众号tikhub)
  - [6. 进阶：为文章生成卡片封面](#6-进阶为文章生成卡片封面)
- [知识库目录结构](#知识库目录结构)
- [配置与环境变量](#配置与环境变量)
- [新增站点与排错](#新增站点与排错)
- [命令速查](#命令速查)
- [使用边界与开发测试](#使用边界与开发测试)

---

## 核心特性

- **规则即数据**：每个站点对应一份 JSON 规则，显式声明列表来源、正文容器、日期/频道提取方式与过滤策略。内置 **15 个 AI / Agent 工程博客、9 个技术公众号、6 个 X 官方账号预设**与 `inbox`（临时单篇 URL 归档）；本地规则与覆盖配置放在知识库旁即可生效。
- **诚实统计“有没有更新”**：`blogsift updates --since` 严格区分**确认新文**（`new`，来自 RSS / 列表页 / 实探发布日期）与**待核候选**（`?`，仅含 Sitemap `lastmod` 或无日期），绝不拿“最后修改时间”充当发布时间。
- **难抓站点开箱应对**：支持 RSS 优先发现、列表页内嵌日期提取（`rsc_props` / `html_window` / `md_rows`）、`reader` 通道（`r.jina.ai` → `markdown.new`）绕过 Cloudflare 与纯客户端渲染，以及 `direct` 通道（DoH + 固定 IP 直连）解决本机代理导致的 TLS 握手异常。
- **Agent 原生协作流**：CLI 负责抓取与落盘；Agent 读取 `raw.md`，先按标准判断价值档位（`signal` / `pulse` / `noise`），再撰写 `summary.md` 与两句导读 `meta.digest`。仓库自带 Skill 手册、分诊规范、中英文总结标准与范文。
- **零外部运行时依赖**：核心代码仅依赖 Python ≥ 3.10 标准库，安装轻量无冲突。

---

## 安装

要求 **Python ≥ 3.10**（使用 `direct` 通道或 `outbound` 展开短链时需系统具备 `curl`，macOS / Linux 通常已自带）。

```bash
# 方式一：使用 pipx 全局安装（推荐）
pipx install git+https://github.com/lxx-003/blogsift

# 方式二：使用 uv 全局安装
uv tool install git+https://github.com/lxx-003/blogsift

# 方式三：克隆仓库后本地安装（含 pytest 测试依赖）
git clone https://github.com/lxx-003/blogsift.git
cd blogsift
uv venv && uv pip install -e ".[dev]"
```

验证安装：

```bash
blogsift --version
```

---

## 内置预设平台

`blogsift` 开箱内置 **30 个预设数据源**（15 个 AI / Agent 工程博客 + 9 个技术公众号 + 6 个 X 官方账号）与 1 个 `inbox`（用于收集未匹配预设的临时单篇 URL），且已内置全部对应平台图标：

<details>
<summary>点击展开全部内置预设列表（15 个工程博客 + 9 个微信公众号 + 6 个 X 账号 + inbox）</summary>

#### 免费工程博客（`web`，共 15 个 + `inbox`）

| 平台 ID | 名称 | 默认启用 | 传输通道 | 主页 |
|---|---|---|---|---|
| `anthropic` | Anthropic Engineering | 是 | `plain` | <https://www.anthropic.com/engineering> |
| `claude` | Claude Resources / Articles | 是 | `plain` | <https://claude.com/resources/articles> |
| `claude_dev` | Claude Dev Blog (Claude Code team) | 是 | `plain` | <https://claude.dev/blog> |
| `crewai` | CrewAI Blog | 是 | `plain` | <https://www.crewai.com/blog> |
| `cursor` | Cursor Blog (zh-CN) | 是 | `plain` | <https://cursor.com/cn/blog> |
| `devin` | Devin Blog | 是 | `plain` | <https://devin.ai/blog> |
| `kimi` | Kimi Blog | 是 | `plain` | <https://www.kimi.ai/blog/> |
| `langchain` | LangChain / LangGraph Blog | 是 | `plain` | <https://www.langchain.com/blog> |
| `llamaindex` | LlamaIndex Blog | 是 | `reader` | <https://www.llamaindex.ai/blog> |
| `manus` | Manus Blog | 是 | `plain` | <https://manus.im/zh-cn/blog> |
| `openai` | OpenAI News | 是 | `reader` | <https://openai.com/news/> |
| `openhands` | OpenHands Blog | 是 | `plain` | <https://www.openhands.dev/blog> |
| `openrouter` | OpenRouter Blog | 是 | `plain` | <https://openrouter.ai/blog/> |
| `perplexity` | Perplexity Blog | **否** | `reader` | <https://www.perplexity.ai/hub/blog> |
| `replit` | Replit Blog | 是 | `plain` | <https://replit.com/blog> |
| `inbox` | Inbox (ad-hoc URLs) | 是 | `plain` | 临时单篇 URL 归档 |

#### 微信公众号（`tikhub_wechat`，共 9 个，需 `TIKHUB_API_KEY`）

| 平台 ID | 公众号名称 | `gh_id` | 默认启用 |
|---|---|---|---|
| `wechat_aliyun_agentcore` | 阿里云 AgentCore | `gh_f49013e01eff` | 是 |
| `wechat_bytedance_tech` | 字节跳动技术团队 | `gh_24231986c9c8` | 是 |
| `wechat_dewu_tech` | 得物技术 | `gh_13ba5621e65c` | 是 |
| `wechat_jd_tech` | 京东技术 | `gh_3299177ef5ad` | 是 |
| `wechat_kuaishou_tech` | 快手技术团队 | `gh_96fee918d420` | 是 |
| `wechat_meituan_tech` | 美团技术团队 | `gh_96d37a04e9bf` | 是 |
| `wechat_qwen_ai` | 千问AI平台 | `gh_7fc9311f04ad` | 是 |
| `wechat_tencent_tech` | 腾讯技术工程 | `gh_d14465b5ce6c` | 是 |
| `wechat_xhs_redtech` | 小红书技术REDtech | `gh_f510929429e3` | 是 |

#### X 官方账号（`tikhub_x`，共 6 个，需 `TIKHUB_API_KEY`）

| 平台 ID | 名称 | 账号 | 默认启用 |
|---|---|---|---|
| `x_anthropic` | X · Anthropic | `@AnthropicAI` | 是 |
| `x_cognition` | X · Cognition (Devin) | `@cognition` | 是 |
| `x_crewai` | X · CrewAI | `@crewAIInc` | 是 |
| `x_cursor` | X · Cursor | `@cursor_ai` | 是 |
| `x_langchain` | X · LangChain | `@LangChain` | 是 |
| `x_openai` | X · OpenAI | `@OpenAI` | 是 |

> **说明**：付费源（`tikhub_wechat` / `tikhub_x`）虽然默认启用以便随时按需调用，但 `blogsift updates` 默认会**跳过**所有付费源，仅在显式传入 `--allow-paid` 或单独运行 `blogsift fetch --platform <id>` 时才会触发调用。如需启用 `perplexity` 或关闭不需要的预设，可在 `blogsift.json` 的 `overrides` 中配置，例如 `{"perplexity": {"enabled": true}, "wechat_dewu_tech": {"enabled": false}}`。

</details>

---

## 完整使用指南

### 1. 初始化知识库

创建一个存放个人知识库的目录并初始化配置文件：

```bash
mkdir my-library && cd my-library
blogsift init .
```

该命令会生成：
- `blogsift.json`：主配置文件（设置存储路径、网络选项、总结语言与平台覆盖项）。
- `platforms/`：自定义站点规则目录（放到这里且 `id` 与内置预设相同时，会直接覆盖内置预设）。

查看当前已加载的所有平台、启用状态、数据源类型与已入库文章数：

```bash
blogsift platforms
```

> **提示**：后续命令请在包含 `blogsift.json` 的目录或其子目录下执行，或通过 `--config /path/to/blogsift.json` / 环境变量 `BLOGSIFT_CONFIG` 指定配置路径。

---

### 2. 发现与采集文章

#### 2.1 扫描全平台更新（仅预览，不写盘）

```bash
blogsift updates --since 2026-11-01
```

输出表格中重点关注两列计数：
- `new`：通过 RSS、列表页日期或实探确认发布日期 ≥ `--since` 的新文章数。
- `?`：仅从 Sitemap 拿到 `lastmod` 或完全无日期的待核候选数（**尚未**确认为新文）。

如果某个站点有很多 `?` 待核候选，可以指定平台并追加 `--probe-dates N` 实地探测前 `N` 篇的发布日期：

```bash
blogsift updates --since 2026-11-01 --platform anthropic --probe-dates 5
```

> 默认跳过 X / 微信公众号等付费源；仅当显式传入 `--allow-paid` 时才会扫描付费源。

#### 2.2 查看单个平台的候选列表

```bash
# 查看 langchain 最近候选，并隐藏本地已采集的文章
blogsift list --platform langchain --new --since 2026-11-01 --limit 10
```

#### 2.3 批量采集或单篇入库

```bash
# 按平台采集自指定日期起的文章（每次最多 10 篇；忽略上限可用 --all）
blogsift fetch --platform langchain --since 2026-11-01 --limit 10

# 采集单篇 URL：若域名匹配已有平台则归入对应平台，否则自动归入 inbox
blogsift fetch --url "https://example.com/some-engineering-post"

# 单篇入库时可记录来源渠道，方便日后追溯灵感来源
blogsift fetch --url "https://example.com/post" --from-type x --from-id karpathy
```

常用补充参数：
- `--limit N`：限制本次抓取篇数；未传 `--limit` / `--all` 时使用 `blogsift.json` 中的 `default_limit`（默认 `3`）。注意 `--limit` 按**发现顺序**截取，而非强制按时间倒序（除非该站点规则配置了 `order_by: "list_date"`），筛选新文建议配合 `--since`。
- `--force`：强制重新抓取并覆盖已存在的 `raw.md` 与基础元数据（不会删除你已写好的 `summary.md`）。

采集完成后，可查看哪些文章还没有写总结：

```bash
blogsift status -v
```

---

### 3. 接入 Agent 完成价值分诊与总结

`blogsift` 采集回来的 `raw.md` 是干净的 Markdown 正文，接下来推荐交给编程 Agent 批量完成价值分诊与结构化总结。

#### 3.1 安装 Skill 与定位 Prompt

将仓库中的 [`skills/blogsift/SKILL.md`](skills/blogsift/SKILL.md) 复制到你的 Agent 技能目录：

```bash
# Claude Code
mkdir -p .claude/skills/blogsift && cp /path/to/blogsift/skills/blogsift/SKILL.md .claude/skills/blogsift/
# Codex / 通用 .agents 目录
mkdir -p .agents/skills/blogsift && cp /path/to/blogsift/skills/blogsift/SKILL.md .agents/skills/blogsift/
# Devin
mkdir -p .devin/skills/blogsift && cp /path/to/blogsift/skills/blogsift/SKILL.md .devin/skills/blogsift/
```

也可以随时运行以下命令查看当前 `summary.language` 对应的规范文件与范文路径：

```bash
blogsift prompts
```

核心规范文件位于 [`src/blogsift/prompts/`](src/blogsift/prompts)：
- [`prompts/value-triage.md`](src/blogsift/prompts/value-triage.md)：价值分诊标准（`signal` / `pulse` / `noise`）。
- [`prompts/zh-CN/summary-spec.md`](src/blogsift/prompts/zh-CN/summary-spec.md) 与 [`prompts/zh-CN/summary-examples.md`](src/blogsift/prompts/zh-CN/summary-examples.md)：中文总结写法、H1 卡片标题与两句导读 `digest` 规范及范文。
- [`prompts/en/summary-spec.md`](src/blogsift/prompts/en/summary-spec.md)：英文总结规范（将 `blogsift.json` 中 `summary.language` 设为 `"en"` 即可切换）。

#### 3.2 Agent 标准处理闭环

Agent 在知识库目录下通常会按以下顺序工作：

1. **查看待办**：运行 `blogsift status -v` 定位缺失总结的目录。
2. **阅读原文**：读取文章目录下的 `raw.md`（如果是已展开外链的 X 推文，即 `meta.linked.status == "done"`，则读取 `linked_raw.md`）。
3. **价值分诊（Triage）**：
   - `signal`：包含可迁移的技术机制、工程取舍或实测数据，值得写完整结构化总结，默认展示在「最新精选」。
   - `pulse`：产品发布、生态合作、商业/政策动态，写短篇总结与导读。
   - `noise`：纯口号、空壳宣传、活动报名页，**不写正文总结**，只需在 `meta.json` 设置 `"summary_status": "skipped"` 与 `"value": {"tier": "noise", ...}`。
4. **撰写总结并落盘**：
   - 撰写 `summary.md`（第一行为 `# 中文卡片标题`）。
   - 更新 `meta.json` 中的 `digest`（两句导读）、`summary_status: "done"` 与 `value` 对象。
   - 如有深入追问，可将问答记录保存为同目录下的 `qa.md`，静态站会自动在「问答」Tab 中展示。
5. **可选文风体检与重建索引**：

```bash
# 可选：对中文总结进行去 AI 腔 / 卡片格式检查
blogsift lint --platform langchain -v

# 重建 data/README.md 与各平台 _index.md / _index.json（写完总结后务必执行）
blogsift index

# 验证是否全部处理完毕（返回退出码 0 表示无遗漏）
blogsift status
```

#### 3.3 给 Agent 的常用对话指令示例

在知识库目录中打开 Claude Code / Codex / Cursor / Devin，可直接发送：

> 「请按照 `blogsift` skill 检查 `2026-11-01` 之后的更新并抓取高优博客文章，然后运行 `blogsift status -v`，按分诊标准与中文总结规范逐篇完成总结和 `meta.json` 回写，最后执行 `blogsift index` 和 `blogsift status` 确认全部完成。」

---

### 4. 生成静态网页阅读站

完成采集和总结后，一键打包生成本地离线可用的阅读站点：

```bash
blogsift site
python3 -m http.server -d dist 8000
```

随后在浏览器打开 `http://localhost:8000` 即可阅读。

> **为什么需要启动本地 HTTP 服务？**
> `dist/index.html` 内联了全部文章列表、元信息、总结与问答数据，但「原文」Tab 会按需异步请求 `dist/raw/<id>.md`。浏览器安全策略禁止在 `file://` 协议下使用 `fetch` 读取本地文件，因此需要通过 `http.server` 或任意静态服务器访问。

站点功能亮点：
- **多维筛选与搜索**：支持按平台、价值档位（`signal` / `pulse` / `noise`）筛选与全文关键词检索。
- **三栏阅读器**：每篇文章提供「总结 / 原文 / 问答」三个 Tab，支持渲染封面图与平台图标。
- **周报视图**：当文章 `meta.json` 中带有 `meta.rank` 时，界面会自动激活「从夯到拉」周报视图。格式为 `{"week": "2026-W48", "tier": "夯", "reason": "一句话理由"}`，`week` 是 ISO 周，`tier` 取 `夯` / `顶级` / `人上人` / `NPC` / `拉完了`，`reason` 在卡片悬停时显示。周报只排 `signal` 文章，「拉完了」表示本周干货里相对最弱。
- **自定义图标与输出路径**：可将 `<platform_id>.png|svg` 放入目录，通过 `blogsift site --icons ./my-icons --out build/index.html` 或配置文件中的 `site.icons_dirs` / `site.out` 指定。生成的 `dist/` 目录可直接上传至 Cloudflare Pages、GitHub Pages、Vercel 等任意静态托管平台。

---

### 5. 进阶：采集 X 账号与微信公众号（TikHub）

仓库已预置 **9 个国内技术团队微信公众号**与 **6 个 AI 实验室 X 账号**，也可自行增补更多账号，均通过 [TikHub](https://tikhub.io) 接入：

1. 在知识库根目录创建 `.env` 文件并填入密钥：

```dotenv
TIKHUB_API_KEY=your_tikhub_api_key
```

2. **采集或新增微信公众号（`tikhub_wechat`）**：
   - 直接使用内置预设抓取，例如：
     ```bash
     blogsift fetch --platform wechat_tencent_tech --since 2026-11-01 --limit 5
     ```
   - 如需新增其他公众号，先用名称检索其 `gh_` 原始 ID（每次调用计费 1 次）：
     ```bash
     blogsift resolve-wechat --name "机器之心"
     ```
     然后复制 [`examples/platforms/wechat_example.json`](examples/platforms/wechat_example.json) 到 `platforms/<id>.json`，填入查到的 `gh_id`。
   - 文章列表默认缓存 6 小时（`_list_cache.json`），如需跳过缓存实时拉取可传 `--refresh`，翻页可传 `--pages 2`。
   - **费用提示**：TikHub 微信接口每次请求约 **$0.01（即使目标无正文或失败也会扣费）**，请勿在循环中高频调用。

3. **采集或新增 X 账号（`tikhub_x`）**：
   - 可直接抓取内置预设（`x_anthropic`、`x_openai`、`x_cursor`、`x_langchain`、`x_crewai`、`x_cognition`），或复制 [`examples/platforms/x_example.json`](examples/platforms/x_example.json) 到 `platforms/<id>.json` 并填入 `screen_name` 新增账号。
   - 抓完推文后，推文正文往往只是短链接引子，请串行运行 `outbound` 展开 `t.co` 并抓取外链完整正文：
     ```bash
     blogsift fetch --platform x_openai --since 2026-11-01 --limit 10
     blogsift outbound --platform x_openai
     # 仅重试外链抓取失败的推文
     blogsift outbound --platform x_openai --only-failed
     ```
   - 展开成功后，原推文保存在 `tweet.md`，外链正文同时保存在 `linked_raw.md` 与 `raw.md`，后续 Agent 会自动基于外链正文写总结。

4. **更新与诊断付费源**：
   ```bash
   blogsift updates --since 2026-11-01 --allow-paid
   blogsift doctor --platform x_openai --allow-paid
   ```

> **零成本替代方案**：如果你本地部署了 RSSHub、wewe-rss 等工具，可直接将生成的订阅地址配置为普通 `rss` 类型规则，完全免费。

---

### 6. 进阶：为文章生成卡片封面

如果你希望静态站文章卡片带有统一的 4:3 配图，可使用 `blogsift cover`（调用生图 API，会按接口计费）。

风格库直接收录 [xenho-cover](https://github.com/PPory/xenho-cover)（MIT）的原版文件，未做改写：[`src/blogsift/cover_styles/`](src/blogsift/cover_styles) 下是提示词蓝本 `cover-prompt-blueprint.md` 和 5 种风格（Anthropic Research、点阵规格书、颗粒渐变光晕、Notion 手绘信息图、Riso 双色印刷），每种一个 `META.md` + `STYLE.md`。每篇的最终提示词需要结合文章内容编译，因此由 Agent 完成，CLI 只负责抽风格和出图：

1. **抽风格**：

```bash
blogsift cover --dry-run   # 只预览每篇会抽到的风格，不写盘、不请求
blogsift cover             # 写入 meta.cover.status = "needs-prompt" 与风格，并打印 Agent 要读的文件路径
```

2. **编译提示词**：Agent 读 `summary.md`、蓝本和抽中风格的 `META.md` / `STYLE.md`，在文章目录写入 `cover_prompt.json`（`[{"id": "cover", "prompt": "..."}]`）。博客场景的固定取舍见 [`skills/blogsift/SKILL.md`](skills/blogsift/SKILL.md) 第 5 节。

**配置生图服务密钥**（写入 `.env`，出图前需要）：

```dotenv
# 方式 A：使用 grsai（默认 provider，默认模型 nano-banana-fast）
GRSAI_API_KEY=your_key
# GRSAI_BASE_URL=https://grsai.dakka.com.cn/v1/api/generate

# 方式 B：使用 OpenAI 或兼容 /images/generations 的中转服务（需在 blogsift.json 设置 cover.provider="openai"）
OPENAI_API_KEY=your_key
# OPENAI_BASE_URL=https://api.openai.com/v1
```

3. **出图并更新站点**（只处理已有 `cover_prompt.json` 的文章）：

```bash
blogsift cover --workers 8           # 并发出图
blogsift cover --retry-failed        # 重试上次失败的条目
blogsift site                        # 重新打包站点以嵌入新封面
```

想重画某一篇：改写它的 `cover_prompt.json`，再执行 `blogsift cover --slug <slug> --force`。

---

## 知识库目录结构

```text
my-library/
├── blogsift.json                     # 知识库配置
├── .env                              # 可选：密钥环境变量（自动加载，请勿提交到仓库）
├── platforms/                        # 本地自定义站点规则（同 id 优先覆盖内置预设）
├── dist/                             # blogsift site 构建产物（index.html, raw/, covers/, icons/）
└── data/                             # data_root 默认根目录
    ├── README.md                     # 知识库总览 + 最新精选（自动生成）
    └── <platform>/
        ├── _index.md / _index.json   # 按月分组的导读清单（自动生成）
        └── articles/<YYYY-MM-DD>-<slug>/
            ├── meta.json             # 标题、URL、发布日期、频道、字数、digest、value、linked…
            ├── raw.md                # 提取的正文（X 推文展开外链后为外链正文）
            ├── tweet.md              # 仅 X 账号：原始推文内容（运行 outbound 后保留）
            ├── linked_raw.md         # 仅 X 账号：外链正文备份
            ├── summary.md            # Agent 撰写的总结（首行 H1 为中文卡片标题）
            ├── qa.md                 # 可选：延伸问答（blogsift site 会在「问答」Tab 展示）
            ├── cover.png|jpg|webp    # 可选：blogsift cover 生成的 4:3 封面图
            └── cover_prompt.json     # 可选：Agent 编译的封面提示词
```

---

## 配置与环境变量

### 配置文件查找顺序

`blogsift.json` 按以下优先级加载：
1. 命令行显式参数 `--config <path>`
2. 环境变量 `$BLOGSIFT_CONFIG`
3. 从当前工作目录向上逐级查找最近的 `blogsift.json`

配置中的所有相对路径均相对于 `blogsift.json` 所在目录解析；同目录下的 `.env` 会自动加载（不会覆盖已有的系统环境变量）。完整示例见 [`examples/blogsift.json`](examples/blogsift.json)。

### `blogsift.json` 配置键说明

| 配置键 | 默认值 | 说明 |
|---|---|---|
| `data_root` | `"data"` | 知识库存储根目录 |
| `platform_dirs` | `["platforms"]` | 本地平台规则目录列表；同 `id` 优先覆盖内置预设 |
| `use_presets` | `true` | 是否加载内置 30 个预设平台与 `inbox` |
| `default_limit` | `3` | `fetch` 未显式传入 `--limit` / `--all` 时的默认抓取篇数 |
| `user_agent` | Chrome UA | 默认 HTTP 请求 User-Agent |
| `request.timeout` | `40` | HTTP 请求超时秒数（另有 `retries: 2`、`delay_ms: 1200`） |
| `request.direct_hosts` | `[]` | 走 DoH + 固定 IP 直连的域名列表（规避本机代理 TLS 握手异常） |
| `request.reader_hosts` | `["openai.com", "mp.weixin.qq.com"]` | 通过 `fetch --url` 抓取时强制走 `reader` 通道的域名 |
| `overrides` | `{}` | 按平台 `id` 进行深度合并覆盖，如 `{"perplexity": {"enabled": true}}` |
| `summary.language` | `"zh-CN"` | Agent 总结所使用的 Prompt 语言目录（`zh-CN` 或 `en`） |
| `site.out` | `"dist/index.html"` | `blogsift site` 的默认输出 HTML 路径 |
| `site.icons_dirs` | `[]` | 自定义平台图标目录列表（查找 `<platform_id>.png\|svg\|jpg\|webp\|ico`） |
| `cover.provider` | `"grsai"` | 封面生图服务提供方（`grsai` 或 `openai`） |
| `cover.model` | 按 provider 默认 | 生图模型名（`grsai` 默认 `nano-banana-fast`，也支持 `gpt-image-2.6` 等 gpt-image 系列；`openai` 默认 `gpt-image-1`） |
| `cover.ratio` / `size` / `workers` | `"4:3"` / `"2K"` / `4` | 封面长宽比、分辨率（仅 nano-banana 生效）与并发请求数 |
| `cover.quality` | `null` | 可选画质参数，原样透传给 `grsai`（如 `"high"`，取值以模型支持为准） |
| `cover.styles` / `style_blacklist` / `styles_dirs` | `"all"` / `[]` / `[]` | 允许使用的封面风格、黑名单风格，以及额外风格目录（其下每个 `<id>/META.md` + `STYLE.md` 算一种风格） |
| `cover.base_url` / `api_key_env` / `timeout` | `null` / `null` / `300` | 自定义接口地址、密钥环境变量名与超时秒数 |

### 常用环境变量

| 变量名 | 是否必填 | 用途 |
|---|---|---|
| `BLOGSIFT_CONFIG` | 否 | 指定默认 `blogsift.json` 路径 |
| `JINA_API_KEY` | 否 | 提高 `r.jina.ai` reader 通道的请求速率与配额 |
| `TIKHUB_API_KEY` | 使用付费源时必填 | 用于 `tikhub_x`、`tikhub_wechat` 及 `resolve-wechat` |
| `GRSAI_API_KEY` / `GRSAI_BASE_URL` | 生成封面时按需 | `cover.provider = "grsai"` 时的密钥与自定义接口 |
| `OPENAI_API_KEY` / `OPENAI_BASE_URL` | 生成封面时按需 | `cover.provider = "openai"` 时的密钥与自定义接口 |

---

## 新增站点与排错

编写新站点规则前，请先阅读：
- [新增站点指南](docs/adding-a-site.md)（完整字段表、四种接站手法与 `blogsift.sources` 第三方插件扩展说明）
- [常见问题排查](docs/troubleshooting.md)（TLS 异常、日期错位、403/CSR、重复证言等常见现象与解法）
- JSON Schema 校验：[`src/blogsift/schema/platform.schema.json`](src/blogsift/schema/platform.schema.json)

新增或修改规则后，**在首次 `fetch` 前务必先运行 `doctor` 做干跑校验（不写盘）**：

```bash
blogsift doctor --platform <id> --fetch 2
```

检查规则是否合法、候选数量、日期覆盖率以及正文首尾截取是否干净。欢迎向仓库提交新站点预设 PR，并在 PR 描述中附上 `doctor` 输出结果。

---

## 命令速查

全局参数：`--config <path>`、`--data <dir>`、`--version`

| 命令 | 核心参数 | 说明 |
|---|---|---|
| `init` | `[dir]` | 在目标目录生成 `blogsift.json` 与 `platforms/` |
| `platforms` | — | 列出所有已加载平台、状态、来源类型与已入库文章数 |
| `updates` | `--since D [--platform P ... --allow-paid --probe-dates N]` | 扫描已启用平台更新情况，区分 `new` 与 `?`（不写盘） |
| `list` | `--platform P [--new --since D --limit N --probe-dates N]` | 列出单个平台的候选文章（不写盘） |
| `fetch` | `--platform P [--since D --limit N --all --force]` 或 `--url U [--from-type T --from-id I]` | 采集文章并写入知识库，自动刷新对应索引 |
| `outbound` | `[--platform P --slug S --only-failed --force --limit N --report F]` | X 推文专用：展开 `t.co` 短链并抓取外链正文替代推文壳 |
| `index` | `[--platform P]` | 重建知识库总览 `data/README.md` 与平台 `_index.md` / `_index.json` |
| `status` | `[--platform P --since D -v]` | 检查待写总结与外链失败条目（存在未完成项时退出码为 `1`） |
| `doctor` | `--platform P [--fetch N --allow-paid]` | 校验平台规则并试跑发现与正文提取（不写盘） |
| `lint` | `[dirs...] [--platform P --all --min-score N --worst N --json -v]` | 可选的中文总结文风与卡片结构体检 |
| `resolve-wechat` | `--name N [--timeout S]` | 根据公众号名称检索 `gh_` ID（消耗 1 次付费调用） |
| `cover` | `[--platform P --slug S --limit N --workers N --dry-run --retry-failed --force]` | 为已总结文章抽封面风格；已有 `cover_prompt.json` 的出图（调用生图 API，计费） |
| `site` | `[--out F --icons DIR]` | 构建自包含静态浏览站点（默认 `dist/index.html`） |
| `prompts` | — | 输出当前配置的总结语言与全部 Prompt 文件路径（JSON 格式） |

---

## 使用边界与开发测试

### 使用边界

仅采集公开可访问页面：不绕过登录态、不突破付费墙、不收集个人隐私数据。采集前请留意目标站点的 `robots.txt`。默认按单平台串行请求且每次间隔 1.2–1.5 秒，请勿改为高并发抓取。采集结果仅保存在本地磁盘，请勿二次公开发布无版权授权的全文内容。TikHub 调用费用及各平台服务条款由使用者自行承担与遵守。

### 本地开发与测试

```bash
uv venv && uv pip install -e ".[dev]"
.venv/bin/pytest
```

测试套件使用 `tests/conftest.py` 中的本地 mock HTTP 与 Fake TikHub，全程离线运行，不会发起真实网络请求或任何付费 API 调用。

许可证：[MIT](LICENSE)。封面风格库来自 [xenho-cover](https://github.com/PPory/xenho-cover)（MIT，© 2026 辛禾 Xenho），许可证见 [`src/blogsift/cover_styles/LICENSE`](src/blogsift/cover_styles/LICENSE)。
