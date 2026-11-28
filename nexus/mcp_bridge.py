"""
AI Nexus - MCP Bridge Server / MCP 桥接服务器
Exposes NexusStore as MCP tools for Cursor, Codex, Antigravity, etc. (stdio transport).
兼容 mcp 1.x (FastMCP) 与 mcp 2.x (MCPServer)，内置全量调用日志与协作宪章强校验。
"""

import json
import sys
import time
from typing import Any, Dict, List, Optional

try:  # mcp 2.x
    from mcp.server.mcpserver import MCPServer as _MCP
    MCP_AVAILABLE = True
except ImportError:
    try:  # mcp 1.x
        from mcp.server.fastmcp import FastMCP as _MCP
        MCP_AVAILABLE = True
    except ImportError:
        _MCP = None
        MCP_AVAILABLE = False

from nexus.api_client import ApiProviderManager
from nexus.dispatcher import WorkerDispatcher, get_runners_status, run_spot_check
from nexus.logger import audit_context
from nexus.store import NexusStore
from nexus.sync import auto_sync, find_project_by_path, render_briefing


def _dump(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2)


def build_server(data_dir: str = "./data"):
    """Create the MCP server with all Nexus tools, call logging, and rule enforcement."""
    if not MCP_AVAILABLE:
        raise RuntimeError("未安装 mcp 包，请先执行: pip install mcp")

    store = NexusStore(data_dir)
    dispatcher = WorkerDispatcher(store)
    api_mgr = ApiProviderManager(store)
    mcp = _MCP("ai-nexus")

    def _run_tool(
        tool_name: str,
        args: Dict[str, Any],
        fn,
        actor: str = "",
        project_id: str = "",
        sync_after: bool = False,
        raw_text: bool = False,
    ) -> str:
        t0 = time.perf_counter()
        eff_actor = (actor or "").strip()
        try:
            with audit_context(channel="mcp", actor=eff_actor or "mcp-client"):
                res = fn()
            if sync_after and project_id:
                auto_sync(store, project_id)
            out_str = res if raw_text and isinstance(res, str) else _dump(res)
            dt = (time.perf_counter() - t0) * 1000.0
            store.logger.append_mcp_call(
                tool=tool_name,
                args=args,
                ok=True,
                duration_ms=dt,
                actor=eff_actor or "mcp-client",
                project_id=project_id,
                result_preview=out_str,
            )
            return out_str
        except Exception as e:  # noqa: BLE001
            dt = (time.perf_counter() - t0) * 1000.0
            err_msg = str(e)
            store.logger.append_mcp_call(
                tool=tool_name,
                args=args,
                ok=False,
                duration_ms=dt,
                actor=eff_actor or "mcp-client",
                project_id=project_id,
                error=err_msg,
            )
            return _dump({"error": err_msg})

    def _require_platform(plat: str, field_name: str = "source_platform") -> str:
        p = (plat or "").strip()
        if not p or p.lower() == "unknown":
            raise ValueError(
                f"【协作宪章拦截】调用写操作必须传入真实的 {field_name}（如 cursor / codex / antigravity），禁止匿名写入。"
            )
        return p

    @mcp.tool()
    def nexus_list_projects(caller_platform: str = "") -> str:
        """列出所有项目 - 返回 Nexus 中所有项目的摘要列表"""
        return _run_tool("nexus_list_projects", {"caller_platform": caller_platform},
                         store.list_projects, actor=caller_platform)

    @mcp.tool()
    def nexus_create_project(name: str, description: str = "", workspace_path: str = "",
                             caller_platform: str = "") -> str:
        """创建新项目。workspace_path 填项目所在目录，之后其它平台打开该目录就能自动识别本项目"""
        args = {"name": name, "description": description, "workspace_path": workspace_path}
        def _do():
            p = store.create_project(name, description, workspace_path)
            auto_sync(store, p["id"])
            return p
        return _run_tool("nexus_create_project", args, _do, actor=caller_platform)

    @mcp.tool()
    def nexus_find_project(path: str, caller_platform: str = "") -> str:
        """按目录反查项目：传入当前工作目录，返回绑定了该目录(或其上级)的项目；找不到返回 null"""
        return _run_tool("nexus_find_project", {"path": path},
                         lambda: find_project_by_path(store, path), actor=caller_platform)

    @mcp.tool()
    def nexus_get_briefing(project_id: str, caller_platform: str = "") -> str:
        """获取项目最新简报(背景/共享上下文/任务进度)。每次开工前必须先调用它（调用记录入账）"""
        return _run_tool("nexus_get_briefing", {"project_id": project_id, "caller_platform": caller_platform},
                         lambda: render_briefing(store, project_id),
                         actor=caller_platform, project_id=project_id, raw_text=True)

    @mcp.tool()
    def nexus_save_context(project_id: str, key: str, value: str,
                           source_platform: str = "unknown") -> str:
        """保存上下文 - 必填真实 source_platform(cursor/codex/antigravity)；系统自动保留覆盖前旧值"""
        args = {"project_id": project_id, "key": key, "value": value, "source_platform": source_platform}
        def _do():
            plat = _require_platform(source_platform, "source_platform")
            return store.save_context(project_id, key, value, plat)
        return _run_tool("nexus_save_context", args, _do,
                         actor=source_platform, project_id=project_id, sync_after=True)

    @mcp.tool()
    def nexus_get_context(project_id: str, key: str, caller_platform: str = "") -> str:
        """读取单条上下文"""
        return _run_tool("nexus_get_context", {"project_id": project_id, "key": key},
                         lambda: store.get_context(project_id, key),
                         actor=caller_platform, project_id=project_id)

    @mcp.tool()
    def nexus_list_contexts(project_id: str, caller_platform: str = "") -> str:
        """列出项目的全部共享上下文"""
        return _run_tool("nexus_list_contexts", {"project_id": project_id},
                         lambda: store.list_contexts(project_id),
                         actor=caller_platform, project_id=project_id)

    @mcp.tool()
    def nexus_create_task(project_id: str, title: str, description: str = "",
                          assigned_platform: str = "", priority: str = "medium",
                          caller_platform: str = "") -> str:
        """创建任务 - priority: low|medium|high|urgent"""
        args = {"project_id": project_id, "title": title, "assigned_platform": assigned_platform, "priority": priority}
        return _run_tool("nexus_create_task", args,
                         lambda: store.create_task(project_id, title, description, assigned_platform, priority),
                         actor=caller_platform or assigned_platform, project_id=project_id, sync_after=True)

    @mcp.tool()
    def nexus_list_tasks(project_id: str, status: Optional[str] = None,
                         platform: Optional[str] = None, caller_platform: str = "") -> str:
        """列出任务，可按 status(pending|in_progress|done|blocked) 或 platform 过滤"""
        args = {"project_id": project_id, "status": status, "platform": platform}
        return _run_tool("nexus_list_tasks", args,
                         lambda: store.list_tasks(project_id, status=status, platform=platform),
                         actor=caller_platform, project_id=project_id)

    @mcp.tool()
    def nexus_update_task(project_id: str, task_id: str, status: Optional[str] = None,
                          notes: Optional[str] = None,
                          assigned_platform: Optional[str] = None,
                          actor_platform: str = "") -> str:
        """更新任务状态、备注或负责平台。注意：status='done' 时 notes 必填改动文件与实测结果，否则会被拦截！"""
        args = {
            "project_id": project_id, "task_id": task_id, "status": status,
            "notes": notes, "assigned_platform": assigned_platform, "actor_platform": actor_platform,
        }
        def _do():
            existing = store.get_task(project_id, task_id)
            if existing is None:
                raise KeyError(f"任务不存在: {task_id}")
            if status == "done":
                eff_notes = (notes if notes is not None else existing.get("notes", "")).strip()
                if len(eff_notes) < 10:
                    raise ValueError(
                        "【协作宪章拦截】禁止无证据完工：将任务标为 done 时，必须在 notes 中写明"
                        "【改动/新建的文件路径 + 实际执行的验证命令与结果】（至少 10 个字）。"
                    )
            fields: Dict[str, Any] = {
                k: v for k, v in (
                    ("status", status), ("notes", notes), ("assigned_platform", assigned_platform)
                ) if v is not None
            }
            eff_actor = (actor_platform or assigned_platform or existing.get("assigned_platform") or "").strip()
            if eff_actor:
                fields["_actor"] = eff_actor
            return store.update_task(project_id, task_id, **fields)

        inferred_actor = actor_platform or assigned_platform or ""
        return _run_tool("nexus_update_task", args, _do,
                         actor=inferred_actor, project_id=project_id, sync_after=True)

    @mcp.tool()
    def nexus_save_artifact(project_id: str, name: str, content: str, type: str = "note",
                            source_platform: str = "unknown",
                            task_id: Optional[str] = None) -> str:
        """保存工作产物 - 必填真实 source_platform；type: code|document|config|note|data|other"""
        args = {"project_id": project_id, "name": name, "type": type, "source_platform": source_platform, "task_id": task_id}
        def _do():
            plat = _require_platform(source_platform, "source_platform")
            return store.save_artifact(project_id, name, content, type, plat, task_id)
        return _run_tool("nexus_save_artifact", args, _do,
                         actor=source_platform, project_id=project_id, sync_after=True)

    @mcp.tool()
    def nexus_create_handoff(project_id: str, from_platform: str, to_platform: str,
                             task_description: str,
                             context_keys: Optional[List[str]] = None) -> str:
        """创建平台交接，并直接返回可粘贴给目标 AI 的交接提示词"""
        args = {"project_id": project_id, "from_platform": from_platform, "to_platform": to_platform,
                "task_description": task_description, "context_keys": context_keys}
        def _do():
            h = store.create_handoff(project_id, from_platform, to_platform,
                                     task_description, context_keys)
            h = dict(h)
            h["prompt"] = store.generate_handoff_prompt(project_id, h["id"])
            return h
        return _run_tool("nexus_create_handoff", args, _do,
                         actor=from_platform, project_id=project_id, sync_after=True)

    @mcp.tool()
    def nexus_generate_handoff_prompt(project_id: str, handoff_id: str, caller_platform: str = "") -> str:
        """为已有交接重新生成提示词文本"""
        return _run_tool("nexus_generate_handoff_prompt", {"project_id": project_id, "handoff_id": handoff_id},
                         lambda: store.generate_handoff_prompt(project_id, handoff_id),
                         actor=caller_platform, project_id=project_id, raw_text=True)

    @mcp.tool()
    def nexus_list_platforms() -> str:
        """列出已配置的 AI 平台（含能力标签、专长说明与 MCP 支持状态）"""
        return _run_tool("nexus_list_platforms", {}, store.list_platforms)

    @mcp.tool()
    def nexus_add_platform(
        id: str,
        name: str,
        category: str = "custom",
        capabilities: Optional[List[str]] = None,
        strength_note: str = "",
        mcp_support: bool = False,
        icon: str = "🤖",
        color: str = "#6366F1",
        caller_platform: str = "",
    ) -> str:
        """动态注册或更新任意 AI 应用端（不锁死平台列表，支持豆包/WorkBuddy/新工具等）"""
        args = {"id": id, "name": name, "category": category, "mcp_support": mcp_support}
        return _run_tool(
            "nexus_add_platform",
            args,
            lambda: store.add_platform(
                id=id, name=name, category=category, capabilities=capabilities or [],
                strength_note=strength_note, mcp_support=mcp_support, icon=icon, color=color,
            ),
            actor=caller_platform,
        )

    @mcp.tool()
    def nexus_list_logs(project_id: str = "", limit: int = 30) -> str:
        """查看项目的操作审计流水与 MCP 工具调用账本（供统筹核查各平台执行留痕）"""
        def _do():
            return {
                "audit_logs": store.logger.list_audit_logs(project_id=project_id or None, limit=limit),
                "mcp_calls": store.logger.list_mcp_calls(project_id=project_id or None, limit=limit),
            }
        return _run_tool("nexus_list_logs", {"project_id": project_id, "limit": limit},
                         _do, project_id=project_id)

    @mcp.tool()
    def nexus_dispatch_worker(
        project_id: str,
        platform: str,
        prompt: str,
        title: str = "",
        task_id: str = "",
        model: str = "",
        wait: bool = True,
        timeout_sec: int = 300,
    ) -> str:
        """统筹专用：在底层直接无头拉起 codex 或 cursor 执行任务，实时流式写入监控大屏；wait=True 时等待执行结束返回结果"""
        args = {"project_id": project_id, "platform": platform, "title": title, "model": model, "wait": wait}
        def _do():
            import urllib.request
            run_meta = None
            # 优先委托给常驻 9800 守护服务管理子进程生命周期；若守护服务未开则本地直接拉起
            try:
                payload = json.dumps({
                    "platform": platform, "prompt": prompt, "title": title,
                    "task_id": task_id, "model": model, "dispatched_by": "antigravity",
                }).encode("utf-8")
                req = urllib.request.Request(
                    f"http://127.0.0.1:9800/api/projects/{project_id}/runs",
                    data=payload, headers={"Content-Type": "application/json"}, method="POST",
                )
                resp = json.loads(urllib.request.urlopen(req, timeout=5).read())
                run_meta = resp.get("run")
            except urllib.error.HTTPError as he:
                body = he.read().decode("utf-8", errors="ignore")
                try:
                    msg = json.loads(body).get("error") or body
                except Exception:
                    msg = body
                raise RuntimeError(msg) from he
            except Exception:
                run_meta = dispatcher.dispatch(
                    project_id=project_id, platform=platform, prompt=prompt,
                    task_id=task_id, title=title, model=model, dispatched_by="antigravity",
                )

            run_id = run_meta["id"]
            if not wait:
                return run_meta
            deadline = time.monotonic() + max(10, timeout_sec)
            while time.monotonic() < deadline:
                cur = dispatcher.get_run(run_id, include_events=True, tail=30)
                if cur and cur.get("status") != "running":
                    return cur
                time.sleep(2.0)
            return dispatcher.get_run(run_id, include_events=True, tail=30) or run_meta

        return _run_tool("nexus_dispatch_worker", args, _do, actor="antigravity", project_id=project_id)

    @mcp.tool()
    def nexus_get_run(run_id: str, tail: int = 50) -> str:
        """查看底层执行任务 (run) 的实时状态与最近动作流"""
        return _run_tool("nexus_get_run", {"run_id": run_id, "tail": tail},
                         lambda: dispatcher.get_run(run_id, include_events=True, tail=tail), actor="antigravity")

    @mcp.tool()
    def nexus_runners_status() -> str:
        """查看本机 Codex CLI / Cursor Agent CLI / Claude Code 的安装与登录就绪状态"""
        return _run_tool("nexus_runners_status", {}, get_runners_status, actor="antigravity")

    @mcp.tool()
    def nexus_list_api_providers() -> str:
        """列出已配置的大模型 API 接入点（DeepSeek / Kimi / 智谱 / 豆包 / 通义千问 / Ollama 等，Key 已脱敏）"""
        return _run_tool("nexus_list_api_providers", {}, api_mgr.list_providers)

    @mcp.tool()
    def nexus_call_api_model(
        provider_id: str,
        prompt: str,
        project_id: str = "",
        include_briefing: bool = True,
        caller_platform: str = "",
    ) -> str:
        """直接调用已配置的大模型 API（自动携带项目共享上下文），实现应用端与 API 额度联合协同"""
        args = {"provider_id": provider_id, "project_id": project_id, "include_briefing": include_briefing}
        return _run_tool(
            "nexus_call_api_model",
            args,
            lambda: api_mgr.run_prompt(
                provider_id=provider_id,
                prompt=prompt,
                project_id=project_id,
                include_briefing=include_briefing,
            ),
            actor=caller_platform or "mcp-client",
            project_id=project_id,
        )

    return mcp


def run_mcp_server(data_dir: str = "./data") -> None:
    """Start the MCP server on stdio."""
    build_server(data_dir).run()  # default transport: stdio


if __name__ == "__main__":
    run_mcp_server(sys.argv[1] if len(sys.argv) > 1 else "./data")
