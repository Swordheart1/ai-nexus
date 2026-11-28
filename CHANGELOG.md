# Changelog

All notable changes to **AI Nexus** will be documented in this file.

## [0.3.0] - 2026-11-28 (Open-Source Release Edition)

### Added
- **全生态 AI 应用端管理中心**：
  - 内置 18+ 主流 AI 应用端市场（覆盖 IDE 编辑器、CLI 智能体、桌面办公、网页对话四大类）：Cursor、反重力 (Antigravity)、Codex、Claude Code、豆包 (Doubao)、WorkBuddy、月之暗面 (Kimi)、智谱 (GLM)、Windsurf、Trae、Cline / Roo Code、GitHub Copilot、OpenCode / Aider、DeepSeek、通义千问 (Qwen)、ChatGPT、Gemini、Perplexity。
  - 支持在 Web 仪表盘中**一键添加内置平台、完全自定义新增任意新平台、编辑、启用/停用、删除**。
  - 新增 REST API：`GET /api/platforms/catalog`、`POST /api/platforms/preset/<id>`、`PUT /api/platforms/<id>`、`GET /api/mcp-snippet`。
  - 新增 MCP 工具：`nexus_add_platform`，允许外部 AI 动态注册新平台。
- **扩展多平台 MCP 一键接入**：
  - 自动检测并支持备份后写入 **Cursor、Antigravity、Codex、Claude Code、Windsurf、Trae** 六大客户端配置。
  - 一键接入弹窗内置**通用 MCP JSON / TOML 配置片段一键复制**，兼容 WorkBuddy、Cline、Roo Code 及未来任意 MCP 客户端。
- **开放式 AI 扩展声明与文档**：
  - 新增 [`docs/EXTENDING.md`](docs/EXTENDING.md) 与 [`CLAUDE.md`](CLAUDE.md)，明确向开源用户及他们自己的 AI 说明模块化结构与零锁死扩展方式。
  - 新增跨平台启动脚本 `start.sh`（macOS / Linux）、`LICENSE`（MIT）与 `.gitignore`。

### Changed & Fixed
- **彻底去私有化与脱敏**：移除个人硬编码路径与私有项目定向逻辑（`extractor.py`、`dispatcher.py`、`config/cursor_mcp.json`、`README.md`）。
- **通用化核查台**：将「当场独立核查台」升级为适用于任意开源项目的通用检查（Git 状态与改动、Python 测试、Node 测试、工作区同步检查）。
- **跨平台修复**：修复 `extractor.py` 在 macOS/Linux 下 Cursor 目录定位；修复 `dispatcher.py` 中 Codex WindowsApps 动态探测、Claude Code 动态版本探测及事件流标签错位问题。
- **开放协作宪章**：解除 `AGENTS.md` 同步区块中对单一统筹平台的绑定，支持任意用户自由指定协作角色。

## [0.2.0] - 2026-11-25
- 新增跨进程文件锁、不可篡改审计日志 (`audit_log.jsonl`)、MCP 调用账本 (`mcp_calls.jsonl`) 与一键回滚。
- 新增底层无头 CLI 调度引擎 (`dispatcher.py`) 与实时动作流黑匣子监控大屏。
- 新增本机真实项目与文档提取器 (`extractor.py`)。

## [0.1.0] - 2026-11-23
- 初始版本：本地共享上下文、任务看板、跨平台一键交接 Prompt 引擎、Flask Web 仪表盘与基础 MCP 桥接。
