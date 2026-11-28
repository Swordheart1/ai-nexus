"""
AI Nexus 数据存储模块 / AI Nexus Data Store Module
===================================================

基于 JSON 文件的线程安全数据存储，用于跨平台 AI 协调中心。
Thread-safe JSON-file-based data store for the cross-platform AI coordination hub.

数据模型包含：项目、上下文、任务、交接、工件、平台。
Data model includes: projects, contexts, tasks, handoffs, artifacts, platforms.
"""

import copy
import json
import os
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from nexus.logger import NexusLogger


# ─────────────────────────────────────────────────────────────
# 内置全生态 AI 应用端目录 / Built-in AI Platform Catalog
# 开源用户可通过 Web 界面、REST API、MCP 或直接扩展本字典接入任意新平台
# ─────────────────────────────────────────────────────────────

PLATFORM_CATEGORIES: Dict[str, str] = {
    "ide": "IDE / 代码编辑器",
    "cli_agent": "CLI / 自主智能体",
    "desktop_app": "桌面协同 / 办公应用",
    "web_chat": "网页对话 / 长文推理",
    "custom": "自定义平台",
}

PLATFORM_CATALOG: Dict[str, Dict[str, Any]] = {
    "cursor": {
        "id": "cursor",
        "name": "Cursor",
        "type": "code_editor",
        "category": "ide",
        "icon": "🖱️",
        "capabilities": ["代码编辑", "重构", "调试", "代码生成"],
        "strength_note": "IDE 内精准代码编写、多文件重构与 Tab 补全",
        "integration_mode": "mcp",
        "mcp_support": True,
        "color": "#00D4AA",
        "url": "https://cursor.com",
        "builtin": True,
        "enabled": True,
    },
    "antigravity": {
        "id": "antigravity",
        "name": "反重力 (Antigravity)",
        "type": "ai_agent",
        "category": "cli_agent",
        "icon": "🌌",
        "capabilities": ["复杂编排", "多智能体", "插件系统", "顺畅沟通"],
        "strength_note": "沟通顺畅、擅长宏观架构编排与多端统筹调度",
        "integration_mode": "mcp",
        "mcp_support": True,
        "color": "#6366F1",
        "url": "https://antigravity.google",
        "builtin": True,
        "enabled": True,
    },
    "codex": {
        "id": "codex",
        "name": "Codex",
        "type": "ai_agent",
        "category": "cli_agent",
        "icon": "🤖",
        "capabilities": ["严谨审计", "代码分析", "自动化测试", "沙盒执行"],
        "strength_note": "逻辑严谨、擅长边界排查、代码审查与自动化验证",
        "integration_mode": "mcp",
        "mcp_support": True,
        "color": "#10A37F",
        "url": "https://openai.com/codex",
        "builtin": True,
        "enabled": True,
    },
    "claude": {
        "id": "claude",
        "name": "Claude Code",
        "type": "ai_agent",
        "category": "cli_agent",
        "icon": "🕵️",
        "capabilities": ["深度计算", "架构推理", "大型重构", "长文创作"],
        "strength_note": "计算推理与代码质量极强，适合复杂模块与深度核验",
        "integration_mode": "mcp",
        "mcp_support": True,
        "color": "#D97706",
        "url": "https://claude.ai/code",
        "builtin": True,
        "enabled": True,
    },
    "doubao": {
        "id": "doubao",
        "name": "豆包 (Doubao)",
        "type": "desktop_app",
        "category": "desktop_app",
        "icon": "🫘",
        "capabilities": ["日常问答", "中文润色", "多模态", "快速调研"],
        "strength_note": "高频轻量对话、中文表达自然、语音与多模态辅助",
        "integration_mode": "prompt_handoff",
        "mcp_support": False,
        "color": "#2563EB",
        "url": "https://www.doubao.com",
        "builtin": True,
        "enabled": True,
    },
    "workbuddy": {
        "id": "workbuddy",
        "name": "WorkBuddy",
        "type": "desktop_app",
        "category": "desktop_app",
        "icon": "🤝",
        "capabilities": ["办公协同", "跨应用任务", "文档整理", "自动化"],
        "strength_note": "桌面协同办公助手，串联文档、工作流与日常事务",
        "integration_mode": "mcp",
        "mcp_support": True,
        "color": "#EC4899",
        "url": "",
        "builtin": True,
        "enabled": True,
    },
    "moonshot": {
        "id": "moonshot",
        "name": "月之暗面 (Kimi)",
        "type": "ai_chat",
        "category": "web_chat",
        "icon": "🌙",
        "capabilities": ["长文档分析", "研究", "摘要", "中文NLP", "推理"],
        "strength_note": "超长文档/PDF 研读、竞品调研与信息提炼",
        "integration_mode": "prompt_handoff",
        "mcp_support": False,
        "color": "#8B5CF6",
        "url": "https://kimi.moonshot.cn",
        "builtin": True,
        "enabled": True,
    },
    "zhipu": {
        "id": "zhipu",
        "name": "智谱 (GLM)",
        "type": "ai_chat",
        "category": "web_chat",
        "icon": "🔥",
        "capabilities": ["中文NLP", "通用知识", "文本生成", "推理"],
        "strength_note": "中文理解与文案能力强，高性价比通用辅助",
        "integration_mode": "prompt_handoff",
        "mcp_support": False,
        "color": "#FF6B35",
        "url": "https://chatglm.cn",
        "builtin": True,
        "enabled": True,
    },
    "windsurf": {
        "id": "windsurf",
        "name": "Windsurf",
        "type": "code_editor",
        "category": "ide",
        "icon": "🏄",
        "capabilities": ["Cascade流式编辑", "代码生成", "多文件理解"],
        "strength_note": "Cascade 流式上下文编辑，适合快速迭代功能",
        "integration_mode": "mcp",
        "mcp_support": True,
        "color": "#06B6D4",
        "url": "https://codeium.com/windsurf",
        "builtin": True,
        "enabled": True,
    },
    "trae": {
        "id": "trae",
        "name": "Trae",
        "type": "code_editor",
        "category": "ide",
        "icon": "⚡",
        "capabilities": ["Builder模式", "中文IDE", "全栈开发"],
        "strength_note": "字节系 AI IDE，中文工程开发与 Builder 模式开箱即用",
        "integration_mode": "mcp",
        "mcp_support": True,
        "color": "#38BDF8",
        "url": "https://www.trae.ai",
        "builtin": True,
        "enabled": True,
    },
    "cline": {
        "id": "cline",
        "name": "Cline / Roo Code",
        "type": "code_editor",
        "category": "ide",
        "icon": "🧩",
        "capabilities": ["开源插件", "自由接API", "自主编码"],
        "strength_note": "VS Code 开源代理插件，支持自定义任意模型与 MCP",
        "integration_mode": "mcp",
        "mcp_support": True,
        "color": "#A855F7",
        "url": "https://cline.bot",
        "builtin": True,
        "enabled": True,
    },
    "copilot": {
        "id": "copilot",
        "name": "GitHub Copilot",
        "type": "code_editor",
        "category": "ide",
        "icon": "🐙",
        "capabilities": ["行内补全", "PR审查", "GitHub集成"],
        "strength_note": "GitHub 原生生态集成、代码补全与 PR 审查",
        "integration_mode": "mcp",
        "mcp_support": True,
        "color": "#64748B",
        "url": "https://github.com/features/copilot",
        "builtin": True,
        "enabled": True,
    },
    "opencode": {
        "id": "opencode",
        "name": "OpenCode / Aider",
        "type": "ai_agent",
        "category": "cli_agent",
        "icon": "🛠️",
        "capabilities": ["终端代理", "Git Diff", "多模型切换"],
        "strength_note": "轻量终端 AI 编程代理，专注精准 Git 修改",
        "integration_mode": "mcp",
        "mcp_support": True,
        "color": "#F43F5E",
        "url": "https://opencode.ai",
        "builtin": True,
        "enabled": True,
    },
    "deepseek": {
        "id": "deepseek",
        "name": "DeepSeek",
        "type": "ai_chat",
        "category": "web_chat",
        "icon": "🐳",
        "capabilities": ["深度思考R1", "算法推导", "高性价比推理"],
        "strength_note": "深度推理与算法数学能力强，适合攻克核心逻辑难题",
        "integration_mode": "prompt_handoff",
        "mcp_support": False,
        "color": "#0EA5E9",
        "url": "https://chat.deepseek.com",
        "builtin": True,
        "enabled": True,
    },
    "qwen": {
        "id": "qwen",
        "name": "通义千问 (Qwen)",
        "type": "ai_chat",
        "category": "web_chat",
        "icon": "☁️",
        "capabilities": ["代码模型", "长上下文", "中文技术文档"],
        "strength_note": "阿里系全栈代码与长文助手，中文技术栈理解扎实",
        "integration_mode": "prompt_handoff",
        "mcp_support": False,
        "color": "#7C3AED",
        "url": "https://tongyi.aliyun.com",
        "builtin": True,
        "enabled": True,
    },
    "chatgpt": {
        "id": "chatgpt",
        "name": "ChatGPT",
        "type": "ai_chat",
        "category": "web_chat",
        "icon": "💬",
        "capabilities": ["通用推理", "产品构思", "多模态", "深度研究"],
        "strength_note": "全能型通用对话、产品方案头脑风暴与深度研究",
        "integration_mode": "prompt_handoff",
        "mcp_support": False,
        "color": "#10B981",
        "url": "https://chatgpt.com",
        "builtin": True,
        "enabled": True,
    },
    "gemini": {
        "id": "gemini",
        "name": "Gemini",
        "type": "ai_chat",
        "category": "web_chat",
        "icon": "✨",
        "capabilities": ["超长上下文", "音视频理解", "多模态分析"],
        "strength_note": "超长上下文与原生音视频多模态理解",
        "integration_mode": "prompt_handoff",
        "mcp_support": False,
        "color": "#3B82F6",
        "url": "https://gemini.google.com",
        "builtin": True,
        "enabled": True,
    },
    "perplexity": {
        "id": "perplexity",
        "name": "Perplexity",
        "type": "ai_chat",
        "category": "web_chat",
        "icon": "🔎",
        "capabilities": ["联网检索", "引用溯源", "技术调研"],
        "strength_note": "实时联网搜索，快速输出带真实出处的调研结论",
        "integration_mode": "prompt_handoff",
        "mcp_support": False,
        "color": "#14B8A6",
        "url": "https://www.perplexity.ai",
        "builtin": True,
        "enabled": True,
    },
}

# 首次初始化默认启用的精选核心平台（其余可在应用端管理中心一键启用）
DEFAULT_PLATFORM_IDS = [
    "cursor", "antigravity", "codex", "claude",
    "doubao", "workbuddy", "moonshot", "zhipu",
]

DEFAULT_PLATFORMS: Dict[str, Dict[str, Any]] = {
    pid: copy.deepcopy(PLATFORM_CATALOG[pid]) for pid in DEFAULT_PLATFORM_IDS
}


def _now_iso() -> str:
    """返回当前 UTC 时间的 ISO 8601 字符串 / Return current UTC time as ISO 8601 string."""
    return datetime.now(timezone.utc).isoformat()


def _new_id() -> str:
    """生成一个新的 UUID / Generate a new UUID."""
    return str(uuid.uuid4())



class _StoreLock:
    """线程锁 + 跨进程文件锁；每次进入都从磁盘重新加载，保证多进程(网页/MCP)数据一致。
    Thread lock + cross-process file lock; reloads from disk on every entry so the
    web server and MCP processes always see each other's writes."""

    def __init__(self, store: "NexusStore") -> None:
        self._store = store
        self._tlock = threading.RLock()
        self._depth = 0
        self._fh = None

    def __enter__(self):
        self._tlock.acquire()
        if self._depth == 0:
            self._fh = open(self._store._lock_path, "a+b")
            if os.name == "nt":
                import msvcrt
                self._fh.seek(0)
                while True:
                    try:
                        msvcrt.locking(self._fh.fileno(), msvcrt.LK_LOCK, 1)
                        break
                    except OSError:
                        continue
            else:
                import fcntl
                fcntl.flock(self._fh.fileno(), fcntl.LOCK_EX)
            self._store._data = self._store._load()
        self._depth += 1
        return self

    def __exit__(self, *exc):
        self._depth -= 1
        if self._depth == 0 and self._fh is not None:
            try:
                if os.name == "nt":
                    import msvcrt
                    self._fh.seek(0)
                    msvcrt.locking(self._fh.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(self._fh.fileno(), fcntl.LOCK_UN)
            finally:
                self._fh.close()
                self._fh = None
        self._tlock.release()
        return False


class NexusStore:
    """
    AI Nexus 核心数据存储 / AI Nexus Core Data Store

    线程安全的 JSON 文件数据存储，支持项目、上下文、任务、交接和工件的 CRUD 操作。
    Thread-safe JSON-file data store supporting CRUD operations for
    projects, contexts, tasks, handoffs, and artifacts.

    每次写操作后自动持久化到磁盘。
    Automatically persists to disk after every mutation.
    """

    def __init__(self, data_dir: str = "./data") -> None:
        """
        初始化数据存储 / Initialize the data store.

        Args:
            data_dir: 数据文件所在目录 / Directory for the data file.
        """
        self._data_dir = Path(data_dir)
        self._store_path = self._data_dir / "nexus_store.json"
        self._lock_path = self._data_dir / "nexus_store.lock"
        self._lock = _StoreLock(self)

        # 确保数据目录存在 / Ensure the data directory exists
        self._data_dir.mkdir(parents=True, exist_ok=True)
        self.logger = NexusLogger(str(self._data_dir))

        # 加载或初始化数据 / Load or initialize data
        self._data: Dict[str, Any] = self._load()

    # ─────────────────────────────────────────────────────────
    # 内部：持久化方法 / Internal: Persistence Methods
    # ─────────────────────────────────────────────────────────

    def _load(self) -> Dict[str, Any]:
        """
        从磁盘加载数据，如果文件不存在则初始化默认结构。
        Load data from disk; initialize with defaults if the file doesn't exist.
        """
        if self._store_path.exists():
            try:
                with open(self._store_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
            except (json.JSONDecodeError, IOError):
                # 文件损坏：先备份再重新初始化，绝不静默丢数据
                try:
                    import shutil, time
                    shutil.copy2(self._store_path,
                                 self._store_path.with_suffix(f".corrupt-{int(time.time())}.json"))
                except OSError:
                    pass
                data = self._empty_store()
        else:
            data = self._empty_store()

        # 如果没有平台数据，写入默认平台 / Seed default platforms if empty
        if not data.get("platforms"):
            data["platforms"] = {k: copy.deepcopy(v) for k, v in DEFAULT_PLATFORMS.items()}
        else:
            # 平滑补全旧版数据中缺失的平台元字段（不覆盖用户自定义值）
            for pid, pval in data["platforms"].items():
                preset = PLATFORM_CATALOG.get(pid)
                if preset:
                    for field in ("category", "icon", "strength_note", "integration_mode", "url", "builtin", "enabled"):
                        pval.setdefault(field, copy.deepcopy(preset[field]))
                else:
                    pval.setdefault("category", "custom")
                    pval.setdefault("icon", "🤖")
                    pval.setdefault("strength_note", "")
                    pval.setdefault("integration_mode", "mcp" if pval.get("mcp_support") else "prompt_handoff")
                    pval.setdefault("url", "")
                    pval.setdefault("builtin", False)
                    pval.setdefault("enabled", True)

        return data

    @staticmethod
    def _empty_store() -> Dict[str, Any]:
        """返回空的存储骨架 / Return an empty store skeleton."""
        return {"projects": {}, "platforms": {}}

    def _save(self) -> None:
        """
        将当前数据写入磁盘（调用方必须持有锁）。
        Persist current data to disk (caller must hold the lock).
        """
        tmp = self._store_path.with_suffix(".json.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self._data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, self._store_path)  # 原子替换，避免写一半崩溃

    def _get_project_or_raise(self, project_id: str) -> Dict[str, Any]:
        """
        获取项目，不存在则抛出 KeyError。
        Return the project dict or raise KeyError if it doesn't exist.
        """
        proj = self._data["projects"].get(project_id)
        if proj is None:
            raise KeyError(f"项目不存在 / Project not found: {project_id}")
        return proj

    # ═════════════════════════════════════════════════════════
    # 项目管理 / Project Management
    # ═════════════════════════════════════════════════════════

    def create_project(self, name: str, description: str = "", workspace_path: str = "") -> Dict[str, Any]:
        """
        创建一个新项目 / Create a new project.

        Args:
            name: 项目名称 / Project name.
            description: 项目描述 / Project description.

        Returns:
            新创建的项目字典 / The newly created project dict.
        """
        project_id = _new_id()
        now = _now_iso()
        project: Dict[str, Any] = {
            "id": project_id,
            "name": name,
            "description": description,
            "workspace_path": workspace_path,
            "created_at": now,
            "updated_at": now,
            "contexts": {},
            "tasks": {},
            "handoffs": {},
            "artifacts": {},
        }
        with self._lock:
            self._data["projects"][project_id] = project
            self._save()
        self.logger.append_audit(
            action="project.create",
            project_id=project_id,
            project_name=name,
            target_id=project_id,
            target_label=name,
            summary=f"创建项目「{name}」" + (f"（目录: {workspace_path}）" if workspace_path else ""),
            after={"id": project_id, "name": name, "description": description, "workspace_path": workspace_path},
        )
        return project

    def get_project(self, project_id: str) -> Optional[Dict[str, Any]]:
        """
        获取指定项目 / Retrieve a project by ID.

        Args:
            project_id: 项目 ID / Project ID.

        Returns:
            项目字典，或 None / The project dict, or None if not found.
        """
        with self._lock:
            return self._data["projects"].get(project_id)

    def list_projects(self) -> List[Dict[str, Any]]:
        """
        列出所有项目的摘要信息（不含嵌套数据，仅含计数）。
        List all projects as summaries (no nested data, only counts).

        Returns:
            项目摘要列表 / A list of project summary dicts.
        """
        summaries: List[Dict[str, Any]] = []
        with self._lock:
            for proj in self._data["projects"].values():
                summaries.append({
                    "id": proj["id"],
                    "name": proj["name"],
                    "workspace_path": proj.get("workspace_path", ""),
                    "description": proj["description"],
                    "created_at": proj["created_at"],
                    "updated_at": proj["updated_at"],
                    "context_count": len(proj.get("contexts", {})),
                    "task_count": len(proj.get("tasks", {})),
                    "handoff_count": len(proj.get("handoffs", {})),
                    "artifact_count": len(proj.get("artifacts", {})),
                })
        return summaries

    def update_project(self, project_id: str, **kwargs: Any) -> Dict[str, Any]:
        """
        更新项目的可变字段（name, description）。
        Update mutable fields of a project (name, description).

        Args:
            project_id: 项目 ID / Project ID.
            **kwargs: 要更新的字段 / Fields to update.

        Returns:
            更新后的项目字典 / The updated project dict.

        Raises:
            KeyError: 项目不存在 / Project not found.
        """
        allowed = {"name", "description", "workspace_path"}
        with self._lock:
            proj = self._get_project_or_raise(project_id)
            before_meta = {k: proj.get(k, "") for k in allowed}
            for key, value in kwargs.items():
                if key in allowed:
                    proj[key] = value
            proj["updated_at"] = _now_iso()
            after_meta = {k: proj.get(k, "") for k in allowed}
            pname = proj["name"]
            self._save()
            res = copy.deepcopy(proj)
        if before_meta != after_meta:
            self.logger.append_audit(
                action="project.update",
                project_id=project_id,
                project_name=pname,
                target_id=project_id,
                target_label=pname,
                summary=f"更新项目设置「{pname}」",
                before=before_meta,
                after=after_meta,
            )
        return res

    def delete_project(self, project_id: str) -> bool:
        """
        删除指定项目 / Delete a project by ID.

        Args:
            project_id: 项目 ID / Project ID.

        Returns:
            是否成功删除 / True if deleted, False if not found.
        """
        removed_meta = None
        with self._lock:
            if project_id in self._data["projects"]:
                p = self._data["projects"][project_id]
                removed_meta = {"id": project_id, "name": p.get("name", ""), "workspace_path": p.get("workspace_path", "")}
                del self._data["projects"][project_id]
                self._save()
        if removed_meta is not None:
            self.logger.append_audit(
                action="project.delete",
                project_id=project_id,
                project_name=removed_meta["name"],
                target_id=project_id,
                target_label=removed_meta["name"],
                summary=f"删除项目「{removed_meta['name']}」",
                before=removed_meta,
            )
            return True
        return False

    # ═════════════════════════════════════════════════════════
    # 上下文管理 / Context Management
    # ═════════════════════════════════════════════════════════

    def save_context(
        self,
        project_id: str,
        key: str,
        value: str,
        source_platform: str = "unknown",
    ) -> Dict[str, Any]:
        """
        保存或更新一条上下文 / Save or update a context entry.

        Args:
            project_id: 项目 ID / Project ID.
            key: 上下文键名 / Context key.
            value: 上下文值 / Context value.
            source_platform: 来源平台 / Source platform.

        Returns:
            保存后的上下文字典 / The saved context dict.

        Raises:
            KeyError: 项目不存在 / Project not found.
        """
        now = _now_iso()
        with self._lock:
            proj = self._get_project_or_raise(project_id)
            pname = proj["name"]
            existing = proj["contexts"].get(key)
            before_ctx = copy.deepcopy(existing) if existing else None
            if existing:
                # 更新已有上下文 / Update existing context
                existing["value"] = value
                existing["source_platform"] = source_platform
                existing["updated_at"] = now
                ctx = copy.deepcopy(existing)
            else:
                # 新建上下文 / Create new context
                new_ctx = {
                    "key": key,
                    "value": value,
                    "source_platform": source_platform,
                    "created_at": now,
                    "updated_at": now,
                }
                proj["contexts"][key] = new_ctx
                ctx = copy.deepcopy(new_ctx)
            proj["updated_at"] = now
            self._save()
        act_actor = source_platform if source_platform and source_platform != "unknown" else ""
        self.logger.append_audit(
            action="context.update" if before_ctx else "context.create",
            project_id=project_id,
            project_name=pname,
            target_id=key,
            target_label=key,
            actor=act_actor,
            summary=f"{'覆盖更新' if before_ctx else '新增'}共享上下文「{key}」",
            before=before_ctx,
            after=ctx,
        )
        return ctx

    def get_context(self, project_id: str, key: str) -> Optional[Dict[str, Any]]:
        """
        获取指定上下文 / Retrieve a context entry by key.

        Args:
            project_id: 项目 ID / Project ID.
            key: 上下文键名 / Context key.

        Returns:
            上下文字典，或 None / The context dict, or None.

        Raises:
            KeyError: 项目不存在 / Project not found.
        """
        with self._lock:
            proj = self._get_project_or_raise(project_id)
            return proj["contexts"].get(key)

    def list_contexts(self, project_id: str) -> List[Dict[str, Any]]:
        """
        列出项目的所有上下文 / List all context entries for a project.

        Args:
            project_id: 项目 ID / Project ID.

        Returns:
            上下文列表 / A list of context dicts.

        Raises:
            KeyError: 项目不存在 / Project not found.
        """
        with self._lock:
            proj = self._get_project_or_raise(project_id)
            return list(proj["contexts"].values())

    def delete_context(self, project_id: str, key: str) -> bool:
        """
        删除指定上下文 / Delete a context entry by key.

        Args:
            project_id: 项目 ID / Project ID.
            key: 上下文键名 / Context key.

        Returns:
            是否成功删除 / True if deleted, False if not found.

        Raises:
            KeyError: 项目不存在 / Project not found.
        """
        removed_ctx = None
        pname = ""
        with self._lock:
            proj = self._get_project_or_raise(project_id)
            pname = proj["name"]
            if key in proj["contexts"]:
                removed_ctx = copy.deepcopy(proj["contexts"][key])
                del proj["contexts"][key]
                proj["updated_at"] = _now_iso()
                self._save()
        if removed_ctx is not None:
            self.logger.append_audit(
                action="context.delete",
                project_id=project_id,
                project_name=pname,
                target_id=key,
                target_label=key,
                summary=f"删除共享上下文「{key}」",
                before=removed_ctx,
            )
            return True
        return False

    # ═════════════════════════════════════════════════════════
    # 任务管理 / Task Management
    # ═════════════════════════════════════════════════════════

    def create_task(
        self,
        project_id: str,
        title: str,
        description: str = "",
        assigned_platform: str = "",
        priority: str = "medium",
    ) -> Dict[str, Any]:
        """
        在项目中创建一个新任务 / Create a new task within a project.

        Args:
            project_id: 项目 ID / Project ID.
            title: 任务标题 / Task title.
            description: 任务描述 / Task description.
            assigned_platform: 分配的平台 / Assigned platform.
            priority: 优先级 (low|medium|high|urgent) / Priority level.

        Returns:
            新创建的任务字典 / The newly created task dict.

        Raises:
            KeyError: 项目不存在 / Project not found.
            ValueError: 优先级无效 / Invalid priority.
        """
        valid_priorities = {"low", "medium", "high", "urgent"}
        if priority not in valid_priorities:
            raise ValueError(
                f"无效优先级 / Invalid priority: {priority}. "
                f"可选值 / Valid values: {valid_priorities}"
            )

        task_id = _new_id()
        now = _now_iso()
        task: Dict[str, Any] = {
            "id": task_id,
            "title": title,
            "description": description,
            "status": "pending",
            "assigned_platform": assigned_platform,
            "priority": priority,
            "created_at": now,
            "updated_at": now,
            "notes": "",
        }
        with self._lock:
            proj = self._get_project_or_raise(project_id)
            pname = proj["name"]
            proj["tasks"][task_id] = task
            proj["updated_at"] = now
            self._save()
        self.logger.append_audit(
            action="task.create",
            project_id=project_id,
            project_name=pname,
            target_id=task_id,
            target_label=title,
            summary=f"新建任务「{title}」" + (f"（指派: {assigned_platform}）" if assigned_platform else ""),
            after=task,
        )
        return task

    def get_task(self, project_id: str, task_id: str) -> Optional[Dict[str, Any]]:
        """
        获取指定任务 / Retrieve a task by ID.

        Args:
            project_id: 项目 ID / Project ID.
            task_id: 任务 ID / Task ID.

        Returns:
            任务字典，或 None / The task dict, or None.

        Raises:
            KeyError: 项目不存在 / Project not found.
        """
        with self._lock:
            proj = self._get_project_or_raise(project_id)
            return proj["tasks"].get(task_id)

    def list_tasks(
        self,
        project_id: str,
        status: Optional[str] = None,
        platform: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        列出项目中的任务，可按状态和平台过滤。
        List tasks in a project, optionally filtered by status and/or platform.

        Args:
            project_id: 项目 ID / Project ID.
            status: 按状态过滤 / Filter by status.
            platform: 按平台过滤 / Filter by assigned platform.

        Returns:
            任务列表 / A list of task dicts.

        Raises:
            KeyError: 项目不存在 / Project not found.
        """
        with self._lock:
            proj = self._get_project_or_raise(project_id)
            tasks = list(proj["tasks"].values())

        # 过滤（在锁外进行，因为是浅拷贝列表）
        # Filtering outside the lock (operating on a shallow-copy list)
        if status is not None:
            tasks = [t for t in tasks if t["status"] == status]
        if platform is not None:
            tasks = [t for t in tasks if t["assigned_platform"] == platform]
        return tasks

    def update_task(
        self, project_id: str, task_id: str, **kwargs: Any
    ) -> Dict[str, Any]:
        """
        更新任务的可变字段。
        Update mutable fields of a task.

        可更新字段 / Updatable fields:
            title, description, status, assigned_platform, priority, notes

        Args:
            project_id: 项目 ID / Project ID.
            task_id: 任务 ID / Task ID.
            **kwargs: 要更新的字段 / Fields to update.

        Returns:
            更新后的任务字典 / The updated task dict.

        Raises:
            KeyError: 项目或任务不存在 / Project or task not found.
            ValueError: 状态或优先级无效 / Invalid status or priority.
        """
        allowed = {"title", "description", "status", "assigned_platform", "priority", "notes"}
        valid_statuses = {"pending", "in_progress", "done", "blocked"}
        valid_priorities = {"low", "medium", "high", "urgent"}

        if "status" in kwargs and kwargs["status"] not in valid_statuses:
            raise ValueError(
                f"无效状态 / Invalid status: {kwargs['status']}. "
                f"可选值 / Valid values: {valid_statuses}"
            )
        if "priority" in kwargs and kwargs["priority"] not in valid_priorities:
            raise ValueError(
                f"无效优先级 / Invalid priority: {kwargs['priority']}. "
                f"可选值 / Valid values: {valid_priorities}"
            )

        with self._lock:
            proj = self._get_project_or_raise(project_id)
            pname = proj["name"]
            task = proj["tasks"].get(task_id)
            if task is None:
                raise KeyError(f"任务不存在 / Task not found: {task_id}")
            before_task = copy.deepcopy(task)
            changes: List[str] = []
            for key, value in kwargs.items():
                if key in allowed and task.get(key) != value:
                    if key == "status":
                        changes.append(f"状态 {task.get('status')} → {value}")
                    elif key == "assigned_platform":
                        changes.append(f"负责端 {task.get('assigned_platform') or '未分配'} → {value or '未分配'}")
                    elif key == "notes":
                        changes.append("更新备注")
                    else:
                        changes.append(f"修改 {key}")
                    task[key] = value
            task["updated_at"] = _now_iso()
            proj["updated_at"] = task["updated_at"]
            after_task = copy.deepcopy(task)
            self._save()
        if changes:
            self.logger.append_audit(
                action="task.update",
                project_id=project_id,
                project_name=pname,
                target_id=task_id,
                target_label=after_task["title"],
                actor=kwargs.get("_actor", ""),
                summary=f"更新任务「{after_task['title']}」：" + "，".join(changes),
                before=before_task,
                after=after_task,
            )
        return after_task

    def delete_task(self, project_id: str, task_id: str) -> bool:
        """
        删除指定任务 / Delete a task by ID.

        Args:
            project_id: 项目 ID / Project ID.
            task_id: 任务 ID / Task ID.

        Returns:
            是否成功删除 / True if deleted, False if not found.

        Raises:
            KeyError: 项目不存在 / Project not found.
        """
        removed_task = None
        pname = ""
        with self._lock:
            proj = self._get_project_or_raise(project_id)
            pname = proj["name"]
            if task_id in proj["tasks"]:
                removed_task = copy.deepcopy(proj["tasks"][task_id])
                del proj["tasks"][task_id]
                proj["updated_at"] = _now_iso()
                self._save()
        if removed_task is not None:
            self.logger.append_audit(
                action="task.delete",
                project_id=project_id,
                project_name=pname,
                target_id=task_id,
                target_label=removed_task["title"],
                summary=f"删除任务「{removed_task['title']}」",
                before=removed_task,
            )
            return True
        return False

    # ═════════════════════════════════════════════════════════
    # 交接管理 / Handoff Management
    # ═════════════════════════════════════════════════════════

    def create_handoff(
        self,
        project_id: str,
        from_platform: str,
        to_platform: str,
        task_description: str,
        context_keys: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """
        创建一个跨平台交接记录 / Create a cross-platform handoff record.

        Args:
            project_id: 项目 ID / Project ID.
            from_platform: 源平台 / Source platform.
            to_platform: 目标平台 / Target platform.
            task_description: 交接任务描述 / Handoff task description.
            context_keys: 要包含的上下文键列表 / Context keys to include.

        Returns:
            新创建的交接字典 / The newly created handoff dict.

        Raises:
            KeyError: 项目不存在 / Project not found.
        """
        handoff_id = _new_id()
        now = _now_iso()
        handoff: Dict[str, Any] = {
            "id": handoff_id,
            "from_platform": from_platform,
            "to_platform": to_platform,
            "task_description": task_description,
            "context_keys": context_keys or [],
            "status": "pending",
            "created_at": now,
        }
        with self._lock:
            proj = self._get_project_or_raise(project_id)
            pname = proj["name"]
            proj["handoffs"][handoff_id] = handoff
            proj["updated_at"] = now
            self._save()
        self.logger.append_audit(
            action="handoff.create",
            project_id=project_id,
            project_name=pname,
            target_id=handoff_id,
            target_label=f"{from_platform} → {to_platform}",
            actor=from_platform,
            summary=f"发起跨端交接：{from_platform} → {to_platform}（{task_description[:40]}）",
            after=handoff,
        )
        return handoff

    def list_handoffs(self, project_id: str) -> List[Dict[str, Any]]:
        """
        列出项目中的所有交接 / List all handoffs for a project.

        Args:
            project_id: 项目 ID / Project ID.

        Returns:
            交接列表 / A list of handoff dicts.

        Raises:
            KeyError: 项目不存在 / Project not found.
        """
        with self._lock:
            proj = self._get_project_or_raise(project_id)
            return list(proj["handoffs"].values())

    def update_handoff_status(
        self, project_id: str, handoff_id: str, status: str
    ) -> Dict[str, Any]:
        """
        更新交接状态 / Update a handoff's status.

        Args:
            project_id: 项目 ID / Project ID.
            handoff_id: 交接 ID / Handoff ID.
            status: 新状态 (pending|accepted|completed) / New status.

        Returns:
            更新后的交接字典 / The updated handoff dict.

        Raises:
            KeyError: 项目或交接不存在 / Project or handoff not found.
            ValueError: 状态无效 / Invalid status.
        """
        valid_statuses = {"pending", "accepted", "in_progress", "completed"}
        if status not in valid_statuses:
            raise ValueError(
                f"无效交接状态 / Invalid handoff status: {status}. "
                f"可选值 / Valid values: {valid_statuses}"
            )
        with self._lock:
            proj = self._get_project_or_raise(project_id)
            pname = proj["name"]
            handoff = proj["handoffs"].get(handoff_id)
            if handoff is None:
                raise KeyError(f"交接不存在 / Handoff not found: {handoff_id}")
            old_status = handoff["status"]
            handoff["status"] = status
            proj["updated_at"] = _now_iso()
            res = copy.deepcopy(handoff)
            self._save()
        if old_status != status:
            self.logger.append_audit(
                action="handoff.status",
                project_id=project_id,
                project_name=pname,
                target_id=handoff_id,
                target_label=f"{res['from_platform']} → {res['to_platform']}",
                summary=f"更新交接状态 ({res['from_platform']} → {res['to_platform']}): {old_status} → {status}",
                before={"status": old_status},
                after={"status": status},
            )
        return res

    def generate_handoff_prompt(self, project_id: str, handoff_id: str) -> str:
        """
        生成综合交接提示词 —— 核心功能 ✨
        Generate a comprehensive handoff prompt — the KILLER FEATURE ✨

        该方法生成一段格式化文本，包含项目背景、任务进度、共享上下文和
        相关工件的完整信息，可直接粘贴到另一个 AI 平台中使用。
        Generates a formatted text block containing full project background,
        task progress, shared context, and relevant artifacts that can be
        pasted directly into another AI platform.

        Args:
            project_id: 项目 ID / Project ID.
            handoff_id: 交接 ID / Handoff ID.

        Returns:
            格式化的交接提示词 / Formatted handoff prompt string.

        Raises:
            KeyError: 项目或交接不存在 / Project or handoff not found.
        """
        with self._lock:
            proj = self._get_project_or_raise(project_id)
            handoff = proj["handoffs"].get(handoff_id)
            if handoff is None:
                raise KeyError(f"交接不存在 / Handoff not found: {handoff_id}")

            # ── 收集任务统计 / Gather task statistics ──
            tasks = proj.get("tasks", {})
            done_tasks = [t for t in tasks.values() if t["status"] == "done"]
            in_progress_tasks = [t for t in tasks.values() if t["status"] == "in_progress"]
            pending_tasks = [t for t in tasks.values() if t["status"] == "pending"]
            blocked_tasks = [t for t in tasks.values() if t["status"] == "blocked"]

            # ── 收集上下文 / Gather context entries ──
            contexts = proj.get("contexts", {})
            context_keys = handoff.get("context_keys", [])
            if context_keys:
                # 仅包含指定的键 / Include only specified keys
                relevant_contexts = {
                    k: v for k, v in contexts.items() if k in context_keys
                }
            else:
                # 未指定则包含全部 / Include all if none specified
                relevant_contexts = contexts

            # ── 收集工件 / Gather artifacts ──
            artifacts = proj.get("artifacts", {})

            # ── 获取平台名称 / Resolve platform display names ──
            from_name = self._resolve_platform_name(handoff["from_platform"])
            to_name = self._resolve_platform_name(handoff["to_platform"])
            to_plat_obj = self._data["platforms"].get(handoff["to_platform"], {})
            to_mcp_support = bool(to_plat_obj.get("mcp_support", False))
            workspace_path = (proj.get("workspace_path") or "").strip()

        # ── 构建提示词（在锁外拼接字符串）/ Build prompt (string concat outside lock) ──
        lines: List[str] = []

        # 标题 / Header
        lines.append(f"# 🔄 项目交接 - {proj['name']}")
        lines.append(f"> 从 {from_name} 交接到 {to_name}")
        lines.append("")

        # 项目背景 / Project background
        lines.append("## 📋 项目背景")
        lines.append(proj.get("description", "") or "（无描述 / No description）")
        lines.append("")

        # 当前进度 / Current progress
        lines.append("## 📌 当前进度")
        lines.append(f"已完成任务: {len(done_tasks)}")
        lines.append(f"进行中任务: {len(in_progress_tasks)}")
        lines.append(f"待处理任务: {len(pending_tasks)}")
        if blocked_tasks:
            lines.append(f"阻塞中任务: {len(blocked_tasks)}")
        lines.append("")

        # 已完成的工作 / Done tasks
        lines.append("### 已完成的工作:")
        if done_tasks:
            for t in done_tasks:
                note_part = f" — 备注: {t['notes']}" if t.get("notes") else ""
                lines.append(f"- ✅ {t['title']}{note_part}")
        else:
            lines.append("- （暂无 / None yet）")
        lines.append("")

        # 进行中的工作 / In-progress tasks
        lines.append("### 进行中的工作:")
        if in_progress_tasks:
            for t in in_progress_tasks:
                platform_part = f" [{t['assigned_platform']}]" if t.get("assigned_platform") else ""
                lines.append(f"- 🔄 {t['title']}{platform_part}")
        else:
            lines.append("- （暂无 / None）")
        lines.append("")

        # 待处理的工作 / Pending tasks
        if pending_tasks:
            lines.append("### 待处理的工作:")
            for t in pending_tasks:
                pri = f" [优先级: {t['priority']}]" if t.get("priority") else ""
                lines.append(f"- ⏳ {t['title']}{pri}")
            lines.append("")

        # 阻塞中的工作 / Blocked tasks
        if blocked_tasks:
            lines.append("### 阻塞中的工作:")
            for t in blocked_tasks:
                desc_part = f" — {t['description']}" if t.get("description") else ""
                lines.append(f"- 🚫 {t['title']}{desc_part}")
            lines.append("")

        # 共享上下文 / Shared context
        lines.append("## 🧠 共享上下文")
        if relevant_contexts:
            for ctx in relevant_contexts.values():
                lines.append(f"- **{ctx['key']}** (来源: {ctx['source_platform']})")
                # 对多行值缩进显示 / Indent multi-line values
                for val_line in ctx["value"].splitlines():
                    lines.append(f"  {val_line}")
        else:
            lines.append("（暂无上下文 / No context entries）")
        lines.append("")

        # 交接任务 / Handoff task
        lines.append("## 🎯 你的任务")
        lines.append(handoff["task_description"])
        lines.append("")

        # 重要记录（工件）/ Important records (artifacts)
        lines.append("## 📝 重要记录")
        if artifacts:
            for art in artifacts.values():
                type_emoji = {
                    "code": "💻",
                    "document": "📄",
                    "config": "⚙️",
                    "note": "🗒️",
                    "other": "📎",
                }.get(art.get("type", "other"), "📎")
                task_ref = f" (关联任务: {art['task_id']})" if art.get("task_id") else ""
                lines.append(
                    f"- {type_emoji} **{art['name']}** [{art.get('type', 'other')}]"
                    f" (来源: {art.get('source_platform', 'unknown')}){task_ref}"
                )
                # 显示内容摘要（前 200 字符）/ Show content preview (first 200 chars)
                content = art.get("content", "")
                preview = content[:200] + ("..." if len(content) > 200 else "")
                if preview:
                    lines.append(f"  > {preview}")
        else:
            lines.append("（暂无工件记录 / No artifacts）")
        lines.append("")

        # 注意事项 / Notes
        lines.append("## ⚠️ 注意事项")
        if to_mcp_support:
            lines.append("- 本平台支持 MCP：完成后请调用 `nexus_save_context` / `nexus_update_task` / `nexus_save_artifact` 把关键结果写回 AI Nexus")
        else:
            lines.append("- 如果当前平台不支持 MCP，请在回复末尾附带一段「## 📤 同步回 AI Nexus 摘要」（包含关键结论、已完成任务与下一步建议），方便用户记录回中枢")
        if workspace_path:
            lines.append(f"- 共享工作目录: `{workspace_path}`")
        lines.append(f"- 项目ID: `{project_id}`")
        lines.append("")

        return "\n".join(lines)

    def _resolve_platform_name(self, platform_id: str) -> str:
        """
        解析平台显示名称（调用方必须持有锁）。
        Resolve a platform's display name (caller must hold the lock).
        """
        plat = self._data["platforms"].get(platform_id)
        if plat:
            return plat["name"]
        return platform_id

    # ═════════════════════════════════════════════════════════
    # 工件管理 / Artifact Management
    # ═════════════════════════════════════════════════════════

    def save_artifact(
        self,
        project_id: str,
        name: str,
        content: str,
        type: str = "note",
        source_platform: str = "unknown",
        task_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        保存一个工件 / Save an artifact.

        Args:
            project_id: 项目 ID / Project ID.
            name: 工件名称 / Artifact name.
            content: 工件内容 / Artifact content.
            type: 工件类型 (code|document|config|note|other) / Artifact type.
            source_platform: 来源平台 / Source platform.
            task_id: 关联的任务 ID / Associated task ID (optional).

        Returns:
            新保存的工件字典 / The saved artifact dict.

        Raises:
            KeyError: 项目不存在 / Project not found.
            ValueError: 工件类型无效 / Invalid artifact type.
        """
        valid_types = {"code", "document", "config", "note", "data", "other"}
        if type not in valid_types:
            raise ValueError(
                f"无效工件类型 / Invalid artifact type: {type}. "
                f"可选值 / Valid values: {valid_types}"
            )

        artifact_id = _new_id()
        now = _now_iso()
        artifact: Dict[str, Any] = {
            "id": artifact_id,
            "name": name,
            "type": type,
            "content": content,
            "source_platform": source_platform,
            "task_id": task_id,
            "created_at": now,
        }
        with self._lock:
            proj = self._get_project_or_raise(project_id)
            pname = proj["name"]
            proj["artifacts"][artifact_id] = artifact
            proj["updated_at"] = now
            self._save()
        act_actor = source_platform if source_platform and source_platform != "unknown" else ""
        self.logger.append_audit(
            action="artifact.save",
            project_id=project_id,
            project_name=pname,
            target_id=artifact_id,
            target_label=name,
            actor=act_actor,
            summary=f"保存产物「{name}」[{type}]",
            after={"id": artifact_id, "name": name, "type": type, "source_platform": source_platform, "task_id": task_id, "size": len(content)},
        )
        return artifact

    def restore_audit_event(self, project_id: str, event_id: str) -> Dict[str, Any]:
        """根据审计事件 ID 将被覆盖或误删的上下文/任务恢复到修改前快照 (before)。"""
        ev = self.logger.get_audit_event(event_id)
        if ev is None or ev.get("project_id") != project_id:
            raise KeyError(f"未找到对应的审计记录: {event_id}")
        action = ev.get("action", "")
        before = ev.get("before")
        if not isinstance(before, dict):
            raise ValueError(f"该事件 ({action}) 没有可恢复的历史旧值快照")

        now = _now_iso()
        with self._lock:
            proj = self._get_project_or_raise(project_id)
            pname = proj["name"]
            if action in ("context.update", "context.delete"):
                k = before["key"]
                cur_val = copy.deepcopy(proj["contexts"].get(k))
                restored = copy.deepcopy(before)
                restored["updated_at"] = now
                proj["contexts"][k] = restored
                proj["updated_at"] = now
                self._save()
                target_label = k
            elif action in ("task.update", "task.delete"):
                tid = before["id"]
                cur_val = copy.deepcopy(proj["tasks"].get(tid))
                restored = copy.deepcopy(before)
                restored["updated_at"] = now
                proj["tasks"][tid] = restored
                proj["updated_at"] = now
                self._save()
                target_label = restored.get("title", tid)
            else:
                raise ValueError(f"暂不支持回滚此类型的事件: {action}")

        self.logger.append_audit(
            action="audit.rollback",
            project_id=project_id,
            project_name=pname,
            target_id=ev.get("target_id", ""),
            target_label=target_label,
            summary=f"⏪ 回滚恢复「{target_label}」至 {ev.get('time_cn', '')} 修改前的状态",
            before=cur_val,
            after=restored,
        )
        return restored

    def list_artifacts(self, project_id: str) -> List[Dict[str, Any]]:
        """
        列出项目中的所有工件 / List all artifacts for a project.

        Args:
            project_id: 项目 ID / Project ID.

        Returns:
            工件列表 / A list of artifact dicts.

        Raises:
            KeyError: 项目不存在 / Project not found.
        """
        with self._lock:
            proj = self._get_project_or_raise(project_id)
            return list(proj["artifacts"].values())

    def get_artifact(
        self, project_id: str, artifact_id: str
    ) -> Optional[Dict[str, Any]]:
        """
        获取指定工件 / Retrieve an artifact by ID.

        Args:
            project_id: 项目 ID / Project ID.
            artifact_id: 工件 ID / Artifact ID.

        Returns:
            工件字典，或 None / The artifact dict, or None.

        Raises:
            KeyError: 项目不存在 / Project not found.
        """
        with self._lock:
            proj = self._get_project_or_raise(project_id)
            return proj["artifacts"].get(artifact_id)

    # ═════════════════════════════════════════════════════════
    # 平台管理 / Platform Management
    # ═════════════════════════════════════════════════════════

    def list_platforms(self, include_disabled: bool = True) -> List[Dict[str, Any]]:
        """
        列出所有已注册的平台 / List all registered platforms.

        Returns:
            平台列表 / A list of platform dicts.
        """
        with self._lock:
            items = [copy.deepcopy(p) for p in self._data["platforms"].values()]
        if not include_disabled:
            items = [p for p in items if p.get("enabled", True)]
        return items

    def list_platform_catalog(self) -> List[Dict[str, Any]]:
        """列出内置全生态 AI 应用端目录，并标记哪些已在当前工作区添加。"""
        with self._lock:
            installed_ids = set(self._data["platforms"].keys())
        out: List[Dict[str, Any]] = []
        for pid, preset in PLATFORM_CATALOG.items():
            item = copy.deepcopy(preset)
            item["installed"] = pid in installed_ids
            out.append(item)
        return out

    def import_preset_platform(self, platform_id: str) -> Dict[str, Any]:
        """从内置应用端目录一键添加/恢复指定平台。"""
        pid = (platform_id or "").strip().lower()
        if pid not in PLATFORM_CATALOG:
            raise KeyError(f"内置目录中未找到平台: {platform_id}")
        platform = copy.deepcopy(PLATFORM_CATALOG[pid])
        with self._lock:
            self._data["platforms"][pid] = platform
            self._save()
        return copy.deepcopy(platform)

    def add_platform(
        self,
        id: str,
        name: str,
        type: str = "custom",
        capabilities: Optional[List[str]] = None,
        mcp_support: bool = False,
        color: str = "#888888",
        icon: str = "🤖",
        category: str = "",
        strength_note: str = "",
        integration_mode: str = "",
        url: str = "",
        enabled: bool = True,
        builtin: Optional[bool] = None,
    ) -> Dict[str, Any]:
        """
        添加或更新一个平台 / Add or update a platform.
        支持任意自定义 AI 应用端（不锁死平台列表）。
        """
        pid = (id or "").strip().lower().replace(" ", "-")
        if not pid:
            raise ValueError("平台 ID 不能为空 / Platform ID is required")
        pname = (name or "").strip()
        if not pname:
            raise ValueError("平台名称不能为空 / Platform name is required")
        caps = [str(c).strip() for c in (capabilities or []) if str(c).strip()]
        inferred_cat = category or (
            "ide" if type == "code_editor" else
            "cli_agent" if type == "ai_agent" else
            "desktop_app" if type == "desktop_app" else
            "web_chat" if type == "ai_chat" else "custom"
        )
        inferred_mode = integration_mode or ("mcp" if mcp_support else "prompt_handoff")
        platform: Dict[str, Any] = {
            "id": pid,
            "name": pname,
            "type": type or "custom",
            "category": inferred_cat,
            "icon": (icon or "🤖").strip(),
            "capabilities": caps,
            "strength_note": (strength_note or "").strip(),
            "integration_mode": inferred_mode,
            "mcp_support": bool(mcp_support),
            "color": (color or "#6366F1").strip(),
            "url": (url or "").strip(),
            "enabled": bool(enabled),
            "builtin": (pid in PLATFORM_CATALOG) if builtin is None else bool(builtin),
        }
        with self._lock:
            self._data["platforms"][pid] = platform
            self._save()
        return copy.deepcopy(platform)

    def update_platform(self, platform_id: str, **fields: Any) -> Dict[str, Any]:
        """局部更新已有平台配置（名称、能力、专长说明、颜色、启用状态等）。"""
        allowed = {
            "name", "type", "category", "icon", "capabilities",
            "strength_note", "integration_mode", "mcp_support",
            "color", "url", "enabled",
        }
        with self._lock:
            plat = self._data["platforms"].get(platform_id)
            if plat is None:
                raise KeyError(f"平台不存在 / Platform not found: {platform_id}")
            for k, v in fields.items():
                if k in allowed and v is not None:
                    if k == "capabilities" and isinstance(v, list):
                        plat[k] = [str(c).strip() for c in v if str(c).strip()]
                    else:
                        plat[k] = v
            self._save()
            return copy.deepcopy(plat)

    def remove_platform(self, platform_id: str) -> bool:
        """
        移除指定平台 / Remove a platform by ID.

        Args:
            platform_id: 平台 ID / Platform ID.

        Returns:
            是否成功移除 / True if removed, False if not found.
        """
        with self._lock:
            if platform_id in self._data["platforms"]:
                del self._data["platforms"][platform_id]
                self._save()
                return True
            return False
