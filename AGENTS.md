# AGENTS.md

面向仓库开发者的说明文档（终端用户 / Agent 的使用手册见 `skills/blogsift/SKILL.md`）。

- **环境配置与测试**：使用 `uv venv && uv pip install -e ".[dev]"` 初始化环境；运行 `.venv/bin/pytest` 执行测试（测试全程离线，基于 `tests/conftest.py` 中的 Fake HTTP 与 Fake TikHub；严禁在测试中调用任何付费 API）。
- **零外部依赖**：核心代码仅允许使用 Python 标准库，不要添加第三方运行时依赖。
- **代码与文档语言规范**：CLI 输出提示与代码注释使用英文；中文总结 Prompt 位于 `prompts/zh-CN/`；项目说明文档使用中文。
- **平台预设规范**：内置预设位于 `src/blogsift/presets/platforms/`；每份预设都必须通过 `validate_platform` 校验（由 `test_all_presets_valid` 覆盖）。新增或修改预设后，请运行 `blogsift doctor --platform <id>` 进行实测验证。
- **本地试跑目录**：临时试验运行请放在 `sandbox/` 目录（已被 `.gitignore` 忽略）并使用独立的 `blogsift.json`。
