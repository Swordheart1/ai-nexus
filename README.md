<p align="center">
  <img src="assets/logo.png" alt="AI Nexus Logo" width="104" height="104" />
</p>

<h1 align="center">AI Nexus — 跨平台 AI 协作中枢</h1>

<p align="center">
  <b>告别 AI 孤岛，把你手头所有的 AI 应用与大模型 API 额度拧成一支超级战队！</b><br/>
  <sub>纯本地运行 · MCP 原生桥接 · 内置 18+ 应用端 + 10+ API 预设 · 全程审计留痕可回滚 · 永远开放不锁死</sub>
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-6366f1.svg" alt="License: MIT" /></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/Python-3.10+-10b981.svg" alt="Python 3.10+" /></a>
  <a href="https://modelcontextprotocol.io/"><img src="https://img.shields.io/badge/Protocol-MCP-8b5cf6.svg" alt="MCP Compatible" /></a>
  <img src="https://img.shields.io/badge/Data-100%25_Local-0ea5e9.svg" alt="100% Local" />
</p>

---

## 🎯 一句话讲明白：AI Nexus 是干什么的？

现在大家写代码、做项目，电脑和网页里往往同时开着五六个 AI（**Cursor、Codex、Claude Code、反重力 Antigravity、豆包、WorkBuddy、Kimi、DeepSeek、智谱、通义千问……**），但很快就会遇到 **3 个极痛的问题**：

1. **💸 额度分散浪费**：每家都有免费或订阅额度，单用一家很快用完；换一家又得把整个项目背景从头解释一遍。
2. **🧱 上下文彻底割裂**：Kimi 刚读完 50 页需求文档，Cursor 不知道；Cursor 刚改了数据库表结构，Codex 和 Claude 也不知道。
3. **🛠️ 各家看家本领无法组队配合**：
   - 有的 AI **沟通最顺畅、擅长宏观统筹编排**（如 Antigravity）
   - 有的 AI **逻辑极其严谨、擅长边界排查与代码审查**（如 Codex）
   - 有的 AI **深度计算与复杂架构重构能力极强**（如 Claude Code）
   - 有的 AI **IDE 内多文件落地改代码最顺手**（如 Cursor / Windsurf / Trae）
   - 有的 AI **超长文档研读、中文润色、日常办公协同最省心**（如 Kimi / 豆包 / WorkBuddy / DeepSeek / 智谱）

**AI Nexus 就是一个跑在你自己电脑上的「跨平台 AI 共享大脑与调度台」**：它让所有 AI 应用端和大模型 API **读写同一份项目记忆、认领同一个任务看板、共享每一份阶段成果**，彻底消灭重复复制粘贴，把你所有的 AI 额度盘活到极致！

---

## 📸 真实界面一览

### 1. 跨平台项目概览与自动工作区同步
![AI Nexus Dashboard](assets/preview_dashboard.png)

### 2. 全生态 18+ AI 应用市场（支持一键启用 + 3 秒自定义任意新平台）
![AI Nexus Platform Market](assets/preview_platforms.png)

### 3. 大模型 API 直连工作台（自动注入项目共享记忆提问，结果一键入库）
![AI Nexus API Hub](assets/preview_api.png)

---

## ✨ 三种连接方式全打通（不挑工具、不锁死生态）

无论你用的是 **IDE、终端 CLI、桌面助手、网页版 AI，还是各家 API Key**，都能无缝并入 AI Nexus：

| 连接形态 | 适用对象 | 协同体验 |
|---|---|---|
| **① MCP 协议原生直连** | Cursor、Antigravity、Codex、Claude Code、Windsurf、Trae、WorkBuddy、Cline / Roo Code | 一键备份写入配置；AI 在对话里自动调用工具读取简报、认领任务、写回上下文，**零人工拷贝** |
| **② 网页 / 桌面端智能交接** | 豆包 (Doubao)、月之暗面 (Kimi)、智谱 (GLM)、ChatGPT、Gemini、Perplexity | 一键把「项目背景 + 当前进度 + 指定上下文 + 本次指令」打包成结构化交接 Prompt，复制粘贴即刻无缝接棒 |
| **③ 大模型 API 额度直连** | DeepSeek、通义千问、豆包火山方舟、Kimi API、智谱 API、OpenRouter、硅基流动、**本地 Ollama**、任意中转站 | 内置 10+ 预设，勾选「自动注入当前项目记忆」直接提问，生成方案一键存回共享上下文或产物库 |

---

## 🚀 30 秒快速上手

### 第 1 步：克隆仓库并安装轻量依赖（需 Python 3.10+）
```bash
git clone https://github.com/Swordheart1/ai-nexus.git
cd ai-nexus
pip install -r requirements.txt
```

### 第 2 步：启动本地看板
- **Windows**：直接双击 `start.bat`（也可运行 `powershell -ExecutionPolicy Bypass -File scripts/create_desktop_shortcut.ps1` 生成带专属图标的桌面快捷方式），或在终端执行：
  ```bash
  python run.py
  ```
- **macOS / Linux**：
  ```bash
  chmod +x start.sh && ./start.sh
  ```
启动后浏览器自动打开 `http://127.0.0.1:9800`（仅监听本机回环地址，所有数据 100% 保存在本地 `./data/` 目录，绝不上传任何第三方云端）。

### 第 3 步：一键把你的 AI 客户端接进来
- 在网页左下角点击 **「🔌 一键接入各平台 (MCP)」** → 自动检测本机已安装的 Cursor / Codex / Claude Code / Antigravity / Windsurf / Trae → **自动备份原文件后一键写入**（重启对应客户端生效）；
- 其他任意支持 MCP 的客户端（如 WorkBuddy、Cline、Roo Code）可直接复制弹窗底部的 **通用 JSON 配置片段**。

---

## 🛡️ 安全、防乱改与可追溯设计

多 AI 协同时最怕“后面的 AI 把前面的东西改乱了”。AI Nexus 在底层内置了三重保障：
- **跨进程文件锁**：Web 看板与多个 MCP 客户端并发读写同一份存储绝不损坏；
- **全量审计账本 (`audit_log.jsonl` & `mcp_calls.jsonl`)**：哪个平台在什么时间改了哪条上下文或任务，全程自动留痕；
- **误改一键回滚**：每次覆盖或删除自动保存修改前快照 (`before`)，在「日志」页点一下 **「⏪ 恢复修改前旧值」** 即可秒级回退。

---

## 🧩 专为「开放扩展」而生（直接把仓库丢给你的 AI 就能改！）

AI 工具每天都在出新，**AI Nexus 绝不把你锁死在固定列表里**：
- **零代码扩展**：直接在网页「AI 应用端管理中心」或「API 模型」页点新增，3 秒接入任何新工具；
- **让你的 AI 帮你二次开发**：仓库内置了专门写给开发者与 AI 编程助手看的模块化扩展说明书 —— **[`docs/EXTENDING.md`](docs/EXTENDING.md)**、**[`AGENTS.md`](AGENTS.md)** 与 **[`CLAUDE.md`](CLAUDE.md)**。
  > 想要接入新的 CLI 工具、新增 Webhook 或定制团队规则？直接把本仓库在你的 Cursor / Claude Code / Codex / Antigravity 里打开，对它说一句：*“先读 `docs/EXTENDING.md`，帮我加上 XXX 功能”* 即可！

---

## 📂 目录结构

```text
ai-nexus/
├── nexus/
│   ├── store.py          # 跨进程文件锁存储引擎 + 18+ 内置平台目录与自定义 CRUD
│   ├── api_client.py     # 零额外依赖通用大模型 API 直连引擎（OpenAI / Anthropic 协议）
│   ├── server.py         # Flask REST API 与静态单页看板服务
│   ├── mcp_bridge.py     # 标准 MCP (stdio) 协议服务端
│   ├── sync.py           # 工作区 AGENTS.md / .cursor/rules 自动同步与多端 MCP 安装器
│   ├── dispatcher.py     # 底层无头 CLI 调度监控引擎与通用核查台
│   ├── extractor.py      # 本机真实项目文档 (.md/.docx) 与历史会话导入器
│   └── logger.py         # 追加式审计流水与一键回滚日志
├── static/
│   └── index.html        # 零构建 Vue 3 + Tailwind CSS 暗黑毛玻璃工作台
├── docs/
│   └── EXTENDING.md      # 写给开发者与 AI 助手的开放扩展指南
├── scripts/              # 桌面图标生成脚本与干净演示数据种子脚本
├── tests/                # 21 项自动化单元测试套件
├── run.py                # 统一入口（Web 模式 / MCP 模式 / CLI 一键注册）
└── start.bat / start.sh  # Windows / macOS / Linux 一键启动脚本
```

---

## 🧪 运行自动化测试

```bash
python -m unittest discover -s tests -v
```

---

## 📄 开源协议

本项目基于 **[MIT License](LICENSE)** 免费开源。如果它帮你省下了来回切换复制粘贴的时间、盘活了手头的 AI 额度，欢迎点亮一颗 **Star ⭐** 支持！
