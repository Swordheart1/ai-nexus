"""
AI Nexus - 审计流水与 MCP 调用日志模块 (Audit & MCP Call Logger)

提供两套不可篡改的追加式 (append-only) 日志与协作工作日志渲染：
1. audit_log.jsonl  — 记录每一次数据增删改的时间、通道(mcp/web)、操作端、修改前旧值(before)与修改后新值(after)，支持误覆盖一键回滚。
2. mcp_calls.jsonl  — 记录每一次 MCP 工具调用(含只读查询与被拦截的违规调用)的入参摘要、耗时与结果，用于统筹查账。
3. render_worklog() — 从真实审计流水自动生成人类可读的《跨平台 AI 协作日志》(.nexus/ai-worklog-<tag>.md)。
"""

from __future__ import annotations

import contextlib
import copy
import json
import os
import threading
import uuid
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

_CN_TZ = timezone(timedelta(hours=8))
_ctx = threading.local()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _fmt_cn_time(iso_str: str) -> str:
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00")).astimezone(_CN_TZ)
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return iso_str[:19]


@contextlib.contextmanager
def audit_context(channel: str = "internal", actor: str = "") -> Iterator[None]:
    """标记当前线程内写操作的来源通道 (web / mcp / cli) 与操作方平台。"""
    prev_channel = getattr(_ctx, "channel", "internal")
    prev_actor = getattr(_ctx, "actor", "")
    _ctx.channel = channel
    if actor:
        _ctx.actor = actor
    try:
        yield
    finally:
        _ctx.channel = prev_channel
        _ctx.actor = prev_actor


def current_audit_meta() -> Dict[str, str]:
    return {
        "channel": getattr(_ctx, "channel", "internal"),
        "actor": getattr(_ctx, "actor", ""),
    }


class _FileLock:
    """跨线程 + 跨进程文件锁（兼容 Windows msvcrt 与 POSIX fcntl）。"""

    def __init__(self, lock_path: Path) -> None:
        self._lock_path = lock_path
        self._tlock = threading.RLock()
        self._depth = 0
        self._fh = None

    def __enter__(self):
        self._tlock.acquire()
        if self._depth == 0:
            self._lock_path.parent.mkdir(parents=True, exist_ok=True)
            self._fh = open(self._lock_path, "a+b")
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


class NexusLogger:
    """管理 audit_log.jsonl 与 mcp_calls.jsonl 的追加写入与检索。"""

    def __init__(self, data_dir: str = "./data") -> None:
        self._dir = Path(data_dir)
        self._dir.mkdir(parents=True, exist_ok=True)
        self.audit_path = self._dir / "audit_log.jsonl"
        self.mcp_path = self._dir / "mcp_calls.jsonl"
        self._lock = _FileLock(self._dir / "nexus_logs.lock")

    def append_audit(
        self,
        action: str,
        project_id: str = "",
        project_name: str = "",
        target_id: str = "",
        target_label: str = "",
        actor: str = "",
        channel: str = "",
        summary: str = "",
        before: Any = None,
        after: Any = None,
    ) -> Dict[str, Any]:
        meta = current_audit_meta()
        eff_channel = channel or meta["channel"] or "internal"
        eff_actor = actor or meta["actor"] or ("web" if eff_channel == "web" else "system")
        now = _now_iso()
        entry: Dict[str, Any] = {
            "id": str(uuid.uuid4()),
            "timestamp": now,
            "time_cn": _fmt_cn_time(now),
            "channel": eff_channel,
            "actor": eff_actor,
            "project_id": project_id,
            "project_name": project_name,
            "action": action,
            "target_id": target_id,
            "target_label": target_label,
            "summary": summary,
            "before": copy.deepcopy(before) if before is not None else None,
            "after": copy.deepcopy(after) if after is not None else None,
        }
        line = json.dumps(entry, ensure_ascii=False) + "\n"
        with self._lock:
            with open(self.audit_path, "a", encoding="utf-8") as f:
                f.write(line)
        return entry

    def append_mcp_call(
        self,
        tool: str,
        args: Dict[str, Any],
        ok: bool,
        duration_ms: float,
        actor: str = "",
        project_id: str = "",
        error: str = "",
        result_preview: str = "",
    ) -> Dict[str, Any]:
        now = _now_iso()
        # 裁剪大字段避免日志膨胀
        safe_args: Dict[str, Any] = {}
        for k, v in (args or {}).items():
            if isinstance(v, str) and len(v) > 200:
                safe_args[k] = v[:200] + f"…({len(v)} chars)"
            else:
                safe_args[k] = v

        entry: Dict[str, Any] = {
            "id": str(uuid.uuid4()),
            "timestamp": now,
            "time_cn": _fmt_cn_time(now),
            "tool": tool,
            "actor": actor or "mcp-client",
            "project_id": project_id,
            "args": safe_args,
            "ok": ok,
            "duration_ms": round(duration_ms, 1),
            "error": error,
            "result_preview": (result_preview[:160] + "…") if len(result_preview) > 160 else result_preview,
        }
        line = json.dumps(entry, ensure_ascii=False) + "\n"
        with self._lock:
            with open(self.mcp_path, "a", encoding="utf-8") as f:
                f.write(line)
        return entry

    def _read_jsonl(self, path: Path) -> List[Dict[str, Any]]:
        if not path.exists():
            return []
        items: List[Dict[str, Any]] = []
        with self._lock:
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        items.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
        return items

    def list_audit_logs(
        self,
        project_id: Optional[str] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        items = self._read_jsonl(self.audit_path)
        if project_id:
            items = [x for x in items if x.get("project_id") == project_id]
        items.reverse()  # 最新在前
        return items[:limit]

    def get_audit_event(self, event_id: str) -> Optional[Dict[str, Any]]:
        for item in self._read_jsonl(self.audit_path):
            if item.get("id") == event_id:
                return item
        return None

    def list_mcp_calls(
        self,
        project_id: Optional[str] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        items = self._read_jsonl(self.mcp_path)
        if project_id:
            # 保留关联该项目或全局级调用(如 list_projects / find_project)
            items = [x for x in items if x.get("project_id") in (project_id, "")]
        items.reverse()
        return items[:limit]

    def render_worklog_markdown(self, project_id: str, project_name: str = "") -> str:
        """从真实审计流水生成按时间正序排列的《跨平台 AI 协作日志》Markdown。"""
        items = [x for x in self._read_jsonl(self.audit_path) if x.get("project_id") == project_id]
        title = f"# 📜 跨平台 AI 协作日志 — {project_name or project_id}\n\n"
        title += "> 本文件由 **AI Nexus** 根据真实操作流水（`audit_log.jsonl`）自动生成，每次变更实时追加，不可篡改。\n\n"
        if not items:
            return title + "（暂无协作变更记录）\n"

        by_date: Dict[str, List[Dict[str, Any]]] = {}
        for ev in items:
            day = (ev.get("time_cn") or ev.get("timestamp", ""))[:10] or "未知日期"
            by_date.setdefault(day, []).append(ev)

        lines: List[str] = [title]
        for day, evs in by_date.items():
            lines.append(f"## {day}\n")
            for ev in evs:
                tm = (ev.get("time_cn") or "")[11:] or ev.get("timestamp", "")[11:19]
                actor = ev.get("actor") or "system"
                ch = ev.get("channel") or "internal"
                summary = ev.get("summary") or f"{ev.get('action')} {ev.get('target_label')}"
                lines.append(f"- **{tm}** `[{actor} / {ch}]` {summary}")
                after = ev.get("after")
                if isinstance(after, dict) and ev.get("action") == "task.update" and after.get("notes"):
                    note_flat = " ".join(str(after["notes"]).split())
                    lines.append(f"  - 验证与交付备注：{note_flat[:300]}")
            lines.append("")
        return "\n".join(lines)
