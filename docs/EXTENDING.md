# 🧩 AI Nexus 开放扩展指南（写给开发者，也写给你的 AI）

> **开放声明 (Openness Manifesto)**
> **AI Nexus 绝不锁死任何单一 AI 平台、模型厂商、IDE 或工作流。**
> AI 生态每天都在进化（今天是 Cursor / Codex / Claude Code / Antigravity / 豆包 / WorkBuddy，明天会有更多新工具）。
> 如果你正在用你自己的 AI（Cursor、Claude Code、Codex、Windsurf、Trae、Cline、Antigravity 等）阅读本仓库，**请直接把本文件交给你的 AI，让它按照下面的约定为你自由扩展！**

---

## 1. 模块地图（AI 快速定位索引）

| 文件路径 | 职责 | 常见扩展点 |
|---|---|---|
| `nexus/store.py` | 线程安全 + 跨进程文件锁的本地 JSON 存储引擎 | 新增内置平台预设 (`PLATFORM_CATALOG`)、扩展项目/任务字段 |
| `nexus/server.py` | Flask REST API 与静态页托管 | 新增 HTTP 接口、导出格式或自定义 Webhook |
| `nexus/mcp_bridge.py` | 标准 MCP (Model Context Protocol) stdio 服务端 | 新增 `@mcp.tool()` 供任意 MCP 客户端调用 |
| `nexus/sync.py` | 工作区同步 (`AGENTS.md` / `.cursor/rules` / `.nexus/`) 与 MCP 一键安装器 | 新增客户端 MCP 路径 (`_targets`)、定制协作规则模板 (`_managed_block`) |
| `nexus/dispatcher.py` | 底层无头 CLI 调度与实时流监控 + 通用核查台 | 接入新的 CLI Runner、扩展 `run_spot_check()` 核查项 |
| `nexus/extractor.py` | 本机项目文档 (`.md`/`.docx`) 与 AI 历史提取 | 新增其他 IDE / 桌面端历史导入器 |
| `nexus/logger.py` | 追加式审计日志 (`audit_log.jsonl`) 与 MCP 账本 (`mcp_calls.jsonl`) | 接入外部日志汇总或统计指标 |
| `static/index.html` | 单文件 Vue 3 + Tailwind CSS 暗黑仪表盘（零构建依赖） | 直接编辑即可热生效，无需 npm build |

---

## 2. 零代码扩展（推荐：直接用界面 / API / MCP）

### 方式 A：在 Web 仪表盘里添加任意新 AI 应用端
1. 点击左侧边栏 **「🧩 管理 / 添加 AI 应用端」**
2. 既可以从 **「🛍️ 内置 AI 应用市场」** 一键启用（豆包、WorkBuddy、Claude Code、Windsurf、Trae、DeepSeek、通义千问等 18+ 预设），也可以切到 **「➕ 自定义新应用端」** 录入任意新工具（如本地 Ollama、OpenWebUI、内部私有 Agent）。

### 方式 B：让你的 AI 直接通过 MCP 注册新平台
```text
调用工具：nexus_add_platform(
  id="my-new-ai",
  name="我的新 AI 助手",
  category="desktop_app",
  capabilities=["文案", "调研"],
  strength_note="擅长快速整理会议纪要",
  mcp_support=False,
  icon="🚀",
  color="#14B8A6"
)
```

### 方式 C：让任意支持 MCP 的新客户端接入 AI Nexus
在 Web 界面点击 **「🔌 一键接入各平台 (MCP)」**，直接复制底部的 **通用 JSON / TOML 配置片段**，粘贴到目标客户端的 MCP 设置中即可（或调用 `GET /api/mcp-snippet` 获取）。

---

## 3. 代码级扩展指南（可直接发给你的 AI 执行）

### 扩展 1：往内置应用市场新增默认平台
编辑 `nexus/store.py` 中的 `PLATFORM_CATALOG` 字典，按如下结构新增一项：
```python
"my_ai": {
    "id": "my_ai",
    "name": "My AI",
    "type": "ai_agent",           # code_editor | ai_agent | desktop_app | ai_chat | custom
    "category": "cli_agent",      # ide | cli_agent | desktop_app | web_chat | custom
    "icon": "🚀",
    "capabilities": ["代码生成", "重构"],
    "strength_note": "一句话描述它的核心专长",
    "integration_mode": "mcp",    # mcp | rules_file | prompt_handoff
    "mcp_support": True,
    "color": "#14B8A6",
    "url": "https://example.com",
    "builtin": True,
    "enabled": True,
}
```

### 扩展 2：给「一键接入 MCP」增加新客户端自动探测
编辑 `nexus/sync.py` 中的 `_targets(home: Path)`，新增一个配置目标（支持 `json` 与 `toml` 两种格式，写入前自动备份原文件）：
```python
"my_client": {
    "label": "My Client",
    "path": home / ".my-client" / "mcp.json",
    "kind": "json",
    "present": (home / ".my-client").is_dir(),
},
```

### 扩展 3：接入新的底层无头 CLI Runner
编辑 `nexus/dispatcher.py`：
1. 新增 `locate_<tool>_bin()` 探测可执行文件路径（优先 `shutil.which`，兼容 Windows / macOS / Linux）；
2. 在 `get_runners_status()` 中回报安装与就绪状态；
3. 在 `WorkerDispatcher.dispatch()` 中构造命令行参数并通过 UTF-8 `stdin` 传入 prompt；
4. 在 `_parse_stream_line()` 中解析它的 stdout/JSON 流为统一的 `{"kind": "system|think|cmd|file|mcp|reply|error", "text": "..."}` 事件。

### 扩展 4：新增通用核查项（Spot Check）
编辑 `nexus/dispatcher.py` 的 `run_spot_check()` 并在 `static/index.html` 的「当场独立核查台」新增对应按钮即可（例如加入 `go_tests`、`cargo_test`、`ruff_lint`、`docker_ps` 等）。

---

## 4. 数据安全与本地优先原则
- 所有项目数据、审计日志、运行记录默认存储在 `./data/` 下（已被 `.gitignore` 忽略），**纯本地运行、不上传任何云端服务器**。
- 所有写操作均受跨进程文件锁保护，并自动记录修改前旧值快照至 `data/audit_log.jsonl`，随时支持一键回滚。
