"""
AI Nexus - 平台同步 / Platform Sync

让各个 AI 平台"知道"项目的存在：
  1. sync_project():  把项目简报写进项目工作目录
        - AGENTS.md              (Codex / 反重力 / Cursor 都会自动读取)
        - .cursor/rules/ai-nexus.mdc (Cursor 常驻规则，每个项目一个文件)
        - .nexus/briefing.md     (完整简报，可整段粘贴给 智谱 / Kimi 等网页端)
  2. install_mcp():   把 AI Nexus 的 MCP 服务注册到 Cursor / Codex / 反重力 的全局配置
        (先备份；默认可 dry_run 预览，不会改动无法解析的文件)
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

START = "<!-- AI-NEXUS:START"
END = "<!-- AI-NEXUS:END"


def _markers(project_id: str):
    """每个项目一对独立标记，多个项目共用一个目录(共享区)时互不覆盖。"""
    return f"{START} {project_id} -->", f"{END} {project_id} -->"
MCP_NAME = "ai-nexus"

PLATFORM_HINT = "source_platform 请填你自己的平台 id（如 cursor / codex / claude / antigravity / windsurf / trae / doubao / workbuddy / moonshot / zhipu 或自定义 id）"


# ───────────────────────── 简报渲染 ─────────────────────────

def _clip(text: str, n: int) -> str:
    text = (text or "").strip()
    return text if len(text) <= n else text[:n] + " …(已截断，完整内容请调用 nexus_get_context)"


def render_briefing(store, project_id: str, ctx_limit: Optional[int] = None) -> str:
    """生成项目简报 (Markdown)。ctx_limit=None 表示不截断。"""
    p = store.get_project(project_id)
    if p is None:
        raise KeyError(f"项目不存在: {project_id}")
    contexts = list(p.get("contexts", {}).values())
    tasks = list(p.get("tasks", {}).values())
    label = {"pending": "⏳ 待处理", "in_progress": "🔄 进行中", "done": "✅ 已完成", "blocked": "🚫 已阻塞"}

    out: List[str] = [f"- 项目名: {p['name']}", f"- 项目ID: `{project_id}`"]
    if p.get("description"):
        out.append(f"- 背景: {p['description']}")
    if p.get("workspace_path"):
        out.append(f"- 工作目录: `{p['workspace_path']}`")

    out.append("\n### 共享上下文")
    if contexts:
        for c in contexts:
            val = c["value"] if ctx_limit is None else _clip(c["value"], ctx_limit)
            out.append(f"**{c['key']}** (来源: {c.get('source_platform', '?')})\n{val}\n")
    else:
        out.append("（暂无）")

    out.append("### 任务")
    if tasks:
        for t in tasks:
            line = f"- [{label.get(t['status'], t['status'])}] {t['title']} → {t.get('assigned_platform') or '未分配'}"
            if t.get("notes"):
                line += f"（备注: {_clip(t['notes'], 200)}）"
            out.append(line)
    else:
        out.append("（暂无）")
    return "\n".join(out)


def render_compact_index(store, project_id: str) -> str:
    """生成紧凑索引（供 AGENTS.md 使用，避免多个项目共用目录时占用过多上下文窗口）。"""
    p = store.get_project(project_id)
    if p is None:
        raise KeyError(f"项目不存在: {project_id}")
    contexts = list(p.get("contexts", {}).values())
    tasks = list(p.get("tasks", {}).values())
    label = {"pending": "⏳", "in_progress": "🔄", "done": "✅", "blocked": "🚫"}
    tag = project_id[:8]

    out: List[str] = [f"- 项目名: {p['name']} | 项目ID: `{project_id}`"]
    if p.get("description"):
        out.append(f"- 背景: {_clip(p['description'], 160)}")
    out.append(f"- 完整简报文件: `.nexus/briefing-{tag}.md` | 协作操作日志: `.nexus/ai-worklog-{tag}.md`")

    out.append(f"\n### 共享上下文索引（共 {len(contexts)} 条，完整内容调用 `nexus_get_context` 或查看简报文件）")
    if contexts:
        for c in contexts:
            flat = " ".join((c.get("value") or "").split())
            preview = flat if len(flat) <= 120 else flat[:120] + "…"
            out.append(f"- **{c['key']}** ({c.get('source_platform', '?')}): {preview}")
    else:
        out.append("（暂无）")

    done_n = sum(1 for t in tasks if t["status"] == "done")
    out.append(f"\n### 任务（已完成 {done_n}/{len(tasks)}）")
    if tasks:
        for t in tasks:
            line = f"- [{label.get(t['status'], t['status'])}] {t['title']} → {t.get('assigned_platform') or '未分配'}"
            if t.get("notes"):
                line += f"（备注: {_clip(t['notes'], 80)}）"
            out.append(line)
    else:
        out.append("（暂无）")
    return "\n".join(out)


def _managed_block(store, project_id: str) -> str:
    p = store.get_project(project_id)
    start, end = _markers(project_id)
    return f"""{start}
## 🌐 AI Nexus 跨平台协作：{p['name']}（自动生成，请勿手改本区块）

本项目由 **AI Nexus** 统一托管：Cursor、Codex、Claude Code、反重力 (Antigravity)、Windsurf、Trae、豆包、WorkBuddy、Kimi、智谱等任意 AI 平台共享同一份项目上下文、任务看板与交接记录。

**开放式跨平台协作约定（支持任意平台自由接入）**
1. **分工清晰、不越界**：各端优先认领并执行指派给自己的任务（开工前将任务改为 `in_progress`），如需跨端协作请通过交接单或共享上下文对齐，不擅自推翻既定架构契约。
2. **开工必读账本**：动手改代码前，建议先调用 `nexus_get_briefing(project_id="{project_id}", caller_platform="<你的平台id>")` 读取最新上下文与前序备注（后台 `mcp_calls.jsonl` 全程记账）。
3. **写操作实名制**：调用 `nexus_save_context` / `nexus_save_artifact` 时必须传真实 `source_platform`（如 `cursor` / `codex` / `claude` / `antigravity` / `windsurf` 或自定义平台 id），匿名或 `unknown` 会被拦截。
4. **完工必验留证**：调用 `nexus_update_task(status="done")` 时，必须在 `notes` 中写明【改动文件路径 + 实测命令与结果摘要】（且传入 `actor_platform`），确保可追溯。
5. **契约实时入库**：凡新建或修改表结构、接口路径、环境变量、启动命令，调用 `nexus_save_context` 写入共享上下文（系统自动保留覆盖前旧值快照，随时可回滚）。

{render_compact_index(store, project_id)}
{end}
"""


def _cursor_rule_content(store, project_id: str) -> str:
    """Cursor 规则只保留轻量指引，避免与 AGENTS.md 重复占用双倍上下文。"""
    p = store.get_project(project_id)
    tag = project_id[:8]
    return (
        f"---\n"
        f"description: AI Nexus 跨平台协作索引 - {p['name']}\n"
        f"alwaysApply: true\n"
        f"---\n\n"
        f"当前工作区包含 AI Nexus 托管项目 **{p['name']}**（`project_id={project_id}`）。\n"
        f"- 项目索引与任务摘要见根目录 `AGENTS.md`，完整内容见 `.nexus/briefing-{tag}.md`。\n"
        f"- 处理该项目前请先调用 `nexus_get_briefing(project_id=\"{project_id}\")` 获取最新进度；\n"
        f"- 有结论/进展请调用 `nexus_save_context` / `nexus_update_task`（`source_platform=\"cursor\"`）。\n"
    )


# ───────────────────────── 写入工作目录 ─────────────────────────

def _replace_block(existing: str, block: str, project_id: str) -> str:
    start, end = _markers(project_id)
    pat = re.compile(re.escape(start) + r".*?" + re.escape(end) + r"\n?", re.S)
    if pat.search(existing):
        return pat.sub(lambda _m: block, existing, count=1)
    sep = "" if (not existing or existing.endswith("\n\n")) else ("\n" if existing.endswith("\n") else "\n\n")
    return existing + sep + block


def sync_project(store, project_id: str) -> Dict[str, Any]:
    """把项目简报写进工作目录。返回写入的文件列表。"""
    p = store.get_project(project_id)
    if p is None:
        raise KeyError(f"项目不存在: {project_id}")
    ws = (p.get("workspace_path") or "").strip()
    if not ws:
        raise ValueError("该项目还没有绑定工作目录，请先在项目里填写「工作目录」")
    root = Path(ws).expanduser()
    if not root.is_dir():
        raise ValueError(f"工作目录不存在: {root}")

    block = _managed_block(store, project_id)
    written: List[str] = []

    agents = root / "AGENTS.md"
    old = agents.read_text(encoding="utf-8") if agents.exists() else ""
    agents.write_text(_replace_block(old, block, project_id), encoding="utf-8")
    written.append(str(agents))

    tag = project_id[:8]
    mdc = root / ".cursor" / "rules" / f"ai-nexus-{tag}.mdc"
    mdc.parent.mkdir(parents=True, exist_ok=True)
    mdc.write_text(_cursor_rule_content(store, project_id), encoding="utf-8")
    written.append(str(mdc))

    brief = root / ".nexus" / f"briefing-{tag}.md"
    brief.parent.mkdir(parents=True, exist_ok=True)
    brief.write_text(f"# 🌐 AI Nexus 项目简报：{p['name']}\n\n{render_briefing(store, project_id)}\n", encoding="utf-8")
    written.append(str(brief))

    worklog = root / ".nexus" / f"ai-worklog-{tag}.md"
    worklog.write_text(store.logger.render_worklog_markdown(project_id, p["name"]), encoding="utf-8")
    written.append(str(worklog))
    return {"workspace": str(root), "files": written}


def unsync_project(project_id: str, workspace_path: str) -> None:
    """删除或迁移项目时，清理原工作目录中残留的 AI Nexus 区块与文件。"""
    ws = (workspace_path or "").strip()
    if not ws:
        return
    root = Path(ws).expanduser()
    if not root.is_dir():
        return

    agents = root / "AGENTS.md"
    if agents.exists():
        try:
            start, end = _markers(project_id)
            pat = re.compile(r"\n*" + re.escape(start) + r".*?" + re.escape(end) + r"\n*", re.S)
            old = agents.read_text(encoding="utf-8")
            new = pat.sub("\n", old).strip()
            if new:
                agents.write_text(new + "\n", encoding="utf-8")
            else:
                agents.unlink()
        except OSError:
            pass

    tag = project_id[:8]
    for p in (
        root / ".cursor" / "rules" / f"ai-nexus-{tag}.mdc",
        root / ".nexus" / f"briefing-{tag}.md",
        root / ".nexus" / f"ai-worklog-{tag}.md",
    ):
        if p.exists():
            try:
                p.unlink()
            except OSError:
                pass


def find_project_by_path(store, path: str) -> Optional[Dict[str, Any]]:
    """按路径反查项目：path 等于或位于某项目的工作目录之内。取最深匹配。"""
    target = os.path.normcase(os.path.abspath(path))
    best, best_len = None, -1
    for s in store.list_projects():
        ws = (s.get("workspace_path") or "").strip()
        if not ws:
            continue
        w = os.path.normcase(os.path.abspath(ws))
        if (target == w or target.startswith(w.rstrip("\\/") + os.sep)) and len(w) > best_len:
            best, best_len = s, len(w)
    return best


def auto_sync(store, project_id: str) -> None:
    """静默同步：失败（如未绑定目录）不抛错，用于数据变更后自动刷新。"""
    try:
        sync_project(store, project_id)
    except Exception:  # noqa: BLE001
        pass


# ───────────────────────── 注册 MCP 到各平台 ─────────────────────────

def _targets(home: Path) -> Dict[str, Dict[str, Any]]:
    return {
        "cursor": {
            "label": "Cursor",
            "path": home / ".cursor" / "mcp.json",
            "kind": "json",
            "present": (home / ".cursor").is_dir(),
        },
        "antigravity": {
            "label": "反重力 (Antigravity)",
            "path": home / ".gemini" / "config" / "mcp_config.json",
            "kind": "json",
            "present": (home / ".gemini").is_dir(),
        },
        "codex": {
            "label": "Codex",
            "path": home / ".codex" / "config.toml",
            "kind": "toml",
            "present": (home / ".codex").is_dir(),
        },
        "claude": {
            "label": "Claude Code",
            "path": home / ".claude.json",
            "kind": "json",
            "present": (home / ".claude").is_dir() or (home / ".claude.json").exists(),
        },
        "windsurf": {
            "label": "Windsurf",
            "path": home / ".codeium" / "windsurf" / "mcp_config.json",
            "kind": "json",
            "present": (home / ".codeium" / "windsurf").is_dir(),
        },
        "trae": {
            "label": "Trae",
            "path": home / ".trae" / "mcp.json",
            "kind": "json",
            "present": (home / ".trae").is_dir(),
        },
    }


def get_mcp_snippets(run_py: str, data_dir: str, python_exe: Optional[str] = None) -> Dict[str, Any]:
    """生成通用的 MCP 配置片段（JSON / TOML），方便接入 Cline、WorkBuddy、Roo Code 或任何支持 MCP 的新客户端。"""
    command = python_exe or sys.executable
    args = [str(Path(run_py).resolve()), "--mcp", "--data-dir", str(Path(data_dir).resolve())]
    json_cfg = {
        "mcpServers": {
            MCP_NAME: {
                "command": command,
                "args": args,
            }
        }
    }
    return {
        "command": command,
        "args": args,
        "json": json.dumps(json_cfg, ensure_ascii=False, indent=2),
        "toml": _toml_block(command, args),
    }


def _backup(path: Path) -> Optional[str]:
    if not path.exists():
        return None
    b = path.with_name(path.name + f".bak-nexus-{int(time.time())}")
    shutil.copy2(path, b)
    return str(b)


def _toml_block(command: str, args: List[str]) -> str:
    # 用 TOML 字面量字符串(单引号)，Windows 反斜杠无需转义
    arr = ", ".join("'" + a + "'" for a in args)
    return f"[mcp_servers.{MCP_NAME}]\ncommand = '{command}'\nargs = [{arr}]\n"


def install_mcp(run_py: str, data_dir: str, home: Optional[str] = None,
                dry_run: bool = True, python_exe: Optional[str] = None) -> Dict[str, Any]:
    """把 MCP 服务注册到已安装的平台。dry_run=True 只预览不写盘。"""
    homep = Path(home) if home else Path.home()
    command = python_exe or sys.executable
    args = [str(Path(run_py).resolve()), "--mcp", "--data-dir", str(Path(data_dir).resolve())]
    results: Dict[str, Any] = {}

    for name, t in _targets(homep).items():
        path: Path = t["path"]
        r: Dict[str, Any] = {
            "label": t.get("label", name),
            "path": str(path),
            "installed": False,
            "action": "skip",
            "note": "",
        }
        results[name] = r
        if not t["present"]:
            r["note"] = "未检测到该平台，已跳过"
            continue
        try:
            if t["kind"] == "json":
                raw = path.read_text(encoding="utf-8").strip() if path.exists() else ""
                try:
                    cfg = json.loads(raw) if raw else {}
                except json.JSONDecodeError:
                    r["action"], r["note"] = "error", "现有配置不是合法 JSON，为避免破坏已跳过，请手动添加"
                    continue
                servers = cfg.setdefault("mcpServers", {})
                new = {"command": command, "args": args}
                r["action"] = "unchanged" if servers.get(MCP_NAME) == new else ("update" if MCP_NAME in servers else "add")
                if r["action"] != "unchanged" and not dry_run:
                    r["backup"] = _backup(path)
                    servers[MCP_NAME] = new
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
            else:  # toml (Codex)
                text = path.read_text(encoding="utf-8") if path.exists() else ""
                block = _toml_block(command, args)
                pat = re.compile(r"^\[mcp_servers\." + re.escape(MCP_NAME) + r"\]\n(?:(?!\[).*\n?)*", re.M)
                if pat.search(text):
                    new_text = pat.sub(lambda _m: block, text, count=1)
                    r["action"] = "unchanged" if new_text == text else "update"
                else:
                    new_text = text + ("" if (not text or text.endswith("\n")) else "\n") + ("\n" if text else "") + block
                    r["action"] = "add"
                if r["action"] != "unchanged" and not dry_run:
                    r["backup"] = _backup(path)
                    path.write_text(new_text, encoding="utf-8")
            r["installed"] = (not dry_run) or r["action"] == "unchanged"
        except OSError as e:
            r["action"], r["note"] = "error", str(e)
    return {"dry_run": dry_run, "command": command, "args": args, "targets": results}
