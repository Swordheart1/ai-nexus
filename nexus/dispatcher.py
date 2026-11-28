"""
AI Nexus - 底层无头调度与实时监控引擎 (Headless Worker Dispatcher & Live Monitor)

让总统筹 (Antigravity) 或网页端直接在底层拉起 Codex CLI / Cursor Agent CLI 干活：
1. 通过 UTF-8 stdin 传递完整指令（彻底规避 Windows 命令行引号与长度限制）
2. 实时解析 Codex (--json) 与 Cursor (--output-format stream-json) 的动作流：
   思考过程、执行命令、文件改动、MCP 工具调用、最终回复，毫秒级落盘至 data/runs/<run_id>.jsonl
3. 支持网页端 1.5s 实时监控大屏、一键紧急叫停 (taskkill 进程树)、以及「当场核查」独立黑盒检验。
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import time
import uuid
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

from nexus.logger import _FileLock, audit_context
from nexus.sync import auto_sync

_CN_TZ = timezone(timedelta(hours=8))


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _now_cn() -> str:
    return datetime.now(_CN_TZ).strftime("%Y-%m-%d %H:%M:%S")


_CACHED_CODEX_BIN: Optional[str] = None


def locate_codex_bin() -> Optional[str]:
    global _CACHED_CODEX_BIN
    if _CACHED_CODEX_BIN and os.path.exists(_CACHED_CODEX_BIN):
        return _CACHED_CODEX_BIN

    if os.name == "nt":
        # 动态扫描 WindowsApps 中最新版本的 OpenAI.Codex 安装包（不硬编码版本号）
        import glob as _glob
        appx_matches = sorted(
            _glob.glob(r"C:\Program Files\WindowsApps\OpenAI.Codex*\app\resources\codex.exe"),
            reverse=True,
        )
        for cand in appx_matches:
            if os.path.exists(cand):
                _CACHED_CODEX_BIN = cand
                return cand
        try:
            r = subprocess.run(
                [
                    "powershell", "-NoProfile", "-Command",
                    "(Get-AppxPackage -Name '*OpenAI.Codex*' | Sort-Object Version -Descending | Select-Object -First 1).InstallLocation",
                ],
                capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=4,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            loc = (r.stdout or "").strip()
            if loc:
                cand = os.path.join(loc, "app", "resources", "codex.exe")
                if os.path.exists(cand):
                    _CACHED_CODEX_BIN = cand
                    return cand
        except Exception:
            pass

    candidates = [
        shutil.which("codex") or "",
        str(Path.home() / ".codex" / ".sandbox-bin" / ("codex.exe" if os.name == "nt" else "codex")),
    ]
    for c in candidates:
        if c and os.path.exists(c):
            _CACHED_CODEX_BIN = c
            return c
    return None


def locate_cursor_agent_bin() -> Optional[str]:
    candidates = [
        str(Path.home() / "AppData" / "Local" / "cursor-agent" / "agent.cmd"),
        str(Path.home() / ".local" / "bin" / "agent.cmd"),
        shutil.which("cursor-agent") or "",
        shutil.which("agent") or "",
    ]
    for c in candidates:
        if c and os.path.exists(c):
            return c
    return None


def locate_claude_bin() -> Optional[str]:
    candidates = [
        str(Path.home() / ".local" / "bin" / "claude.exe"),
        shutil.which("claude") or "",
    ]
    for c in candidates:
        if c and os.path.exists(c):
            return c
    return None


def get_runners_status() -> Dict[str, Any]:
    """检测本机 Codex CLI 与 Cursor Agent CLI 的可执行文件及登录状态。"""
    out: Dict[str, Any] = {}

    codex_bin = locate_codex_bin()
    if codex_bin:
        try:
            r = subprocess.run(
                [codex_bin, "login", "status"],
                capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=6,
            )
            txt = (r.stdout + " " + r.stderr).strip()
            logged_in = ("Logged in" in txt) or (r.returncode == 0 and "not logged" not in txt.lower())
            out["codex"] = {"installed": True, "bin": codex_bin, "logged_in": logged_in, "detail": txt[:120]}
        except Exception as e:
            out["codex"] = {"installed": True, "bin": codex_bin, "logged_in": False, "detail": str(e)}
    else:
        out["codex"] = {"installed": False, "bin": "", "logged_in": False, "detail": "未找到 codex.exe"}

    cursor_bin = locate_cursor_agent_bin()
    if cursor_bin:
        try:
            r = subprocess.run(
                [cursor_bin, "status"],
                capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=8,
            )
            txt = (r.stdout + " " + r.stderr).strip()
            logged_in = ("Not logged in" not in txt) and ("login" not in txt.lower() or "logged in" in txt.lower())
            out["cursor"] = {"installed": True, "bin": cursor_bin, "logged_in": logged_in, "detail": txt[:120]}
        except Exception as e:
            out["cursor"] = {"installed": True, "bin": cursor_bin, "logged_in": False, "detail": str(e)}
    else:
        out["cursor"] = {"installed": False, "bin": "", "logged_in": False, "detail": "未安装 Cursor Agent CLI"}

    claude_bin = locate_claude_bin()
    if claude_bin:
        ver = ""
        try:
            rv = subprocess.run(
                [claude_bin, "--version"],
                capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=4,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            ver = (rv.stdout or rv.stderr or "").strip().splitlines()[0][:80]
        except Exception:
            ver = ""
        settings_ok = (Path.home() / ".claude" / "settings.json").exists() or (Path.home() / ".claude.json").exists()
        detail = f"Claude Code ({ver})" if ver else "Claude Code CLI 已安装"
        out["claude"] = {
            "installed": True,
            "bin": claude_bin,
            "logged_in": bool(settings_ok or ver),
            "detail": detail,
        }
    else:
        out["claude"] = {"installed": False, "bin": "", "logged_in": False, "detail": "未找到 claude CLI"}

    out["antigravity"] = {
        "installed": True,
        "bin": "MCP 协作端 (当前会话)",
        "logged_in": True,
        "detail": "通过 MCP 实时连接 AI Nexus 共享上下文与任务看板",
    }
    return out


_login_proc: Optional[subprocess.Popen] = None
_login_lock = threading.Lock()


def trigger_cursor_cli_login() -> Dict[str, Any]:
    """在后台拉起官方 `agent.cmd login` 等待授权回调，并提取真实 OAuth 登录链接返回给前端直接打开。"""
    global _login_proc
    import re
    cursor_bin = locate_cursor_agent_bin()
    if not cursor_bin:
        raise RuntimeError("未找到 Cursor Agent CLI，请先安装")

    with _login_lock:
        if _login_proc is not None and _login_proc.poll() is None:
            try:
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(_login_proc.pid)],
                               capture_output=True, text=True, errors="ignore")
            except Exception:
                pass

        env = os.environ.copy()
        env["NO_OPEN_BROWSER"] = "1"
        proc = subprocess.Popen(
            [cursor_bin, "login"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            env=env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        _login_proc = proc

    found_url = {"url": ""}
    url_event = threading.Event()

    def _drain_and_capture():
        if not proc.stdout:
            url_event.set()
            return
        for line in proc.stdout:
            m = re.search(r"(https://cursor\.com/\S+)", line)
            if m and not found_url["url"]:
                found_url["url"] = m.group(1).strip()
                url_event.set()
        url_event.set()

    threading.Thread(target=_drain_and_capture, daemon=True).start()
    url_event.wait(timeout=6.0)
    auth_url = found_url["url"]
    if auth_url:
        try:
            import webbrowser
            webbrowser.open(auth_url)
        except Exception:
            pass
    return {
        "started": True,
        "auth_url": auth_url,
        "message": "已获取官方登录链接并打开新标签页，请在打开的 Cursor 页面点击确认授权。" if auth_url else "正在启动登录进程，请稍后重试。",
    }


def _parse_stream_line(platform: str, raw_line: str) -> Dict[str, str]:
    """将 Codex / Cursor 的流式 JSON 行解析为统一的 {kind, text} 监控事件。"""
    line = raw_line.strip()
    if not line:
        return {"kind": "raw", "text": ""}
    try:
        obj = json.loads(line)
    except json.JSONDecodeError:
        return {"kind": "log", "text": line[:500]}

    if not isinstance(obj, dict):
        return {"kind": "log", "text": str(obj)[:500]}

    # ── Codex --json 事件格式 ──
    ev_type = obj.get("type", "")
    if platform == "codex":
        item = obj.get("item") or {}
        itype = item.get("type", "")
        if ev_type == "thread.started":
            return {"kind": "system", "text": f"🚀 Codex 会话已建立 (thread={obj.get('thread_id', '')[:12]})"}
        if ev_type in ("item.started", "item.completed"):
            prefix = "▶" if ev_type == "item.started" else "✓"
            if itype == "reasoning":
                txt = (item.get("text") or "").strip()
                return {"kind": "think", "text": f"💭 {txt[:300]}"} if txt else {"kind": "raw", "text": ""}
            if itype == "command_execution":
                cmd = item.get("command") or ""
                ec = item.get("exit_code")
                if ev_type == "item.started":
                    return {"kind": "cmd", "text": f"⚡ 执行命令: {cmd[:240]}"}
                out_snip = (item.get("aggregated_output") or "").strip().replace("\r", "")
                tail = (" | 输出: " + " / ".join(out_snip.splitlines()[-2:])[:180]) if out_snip else ""
                return {"kind": "cmd", "text": f"✓ 命令完成 (exit={ec}): {cmd[:140]}{tail}"}
            if itype == "file_change":
                changes = item.get("changes") or []
                paths = ", ".join(f"{c.get('kind', 'edit')}:{c.get('path', '')}" for c in changes[:6])
                return {"kind": "file", "text": f"📝 修改文件: {paths}"}
            if itype == "mcp_tool_call":
                srv = item.get("server", "")
                tl = item.get("tool", "")
                return {"kind": "mcp", "text": f"{prefix} 🔌 调用 MCP 工具: {srv}.{tl}"}
            if itype == "agent_message":
                txt = (item.get("text") or "").strip()
                return {"kind": "reply", "text": f"💬 回复: {txt[:600]}"} if txt else {"kind": "raw", "text": ""}
        if ev_type == "turn.completed":
            usage = obj.get("usage") or {}
            return {
                "kind": "system",
                "text": f"🏁 执行回合结束 (in={usage.get('input_tokens', '?')}, out={usage.get('output_tokens', '?')} tokens)",
            }
        if ev_type == "error" or "error" in obj:
            return {"kind": "error", "text": f"❌ 错误: {obj.get('message') or obj.get('error')}"}
        return {"kind": "raw", "text": ""}

    # ── Cursor / Claude stream-json 事件格式 ──
    agent_label = "Claude Code" if platform == "claude" else "Cursor Agent"
    if ev_type == "system":
        sub = obj.get("subtype", "")
        model = obj.get("model", "")
        return {"kind": "system", "text": f"🚀 {agent_label} ({sub} {model})".strip()}
    if ev_type in ("user", "thinking"):
        if ev_type == "thinking" and obj.get("subtype") == "completed":
            return {"kind": "think", "text": f"💭 {agent_label} 思考推理完成"}
        return {"kind": "raw", "text": ""}
    if ev_type == "assistant":
        msg = obj.get("message") or {}
        parts = msg.get("content") or []
        tool_uses = [
            f"{p.get('name', 'tool')}({str((p.get('input') or {}).get('command') or (p.get('input') or {}).get('file_path') or '')[:120]})"
            for p in parts if isinstance(p, dict) and p.get("type") == "tool_use"
        ]
        texts = [p.get("text", "") for p in parts if isinstance(p, dict) and p.get("type") == "text"]
        joined = " ".join(t.strip() for t in texts if t.strip())
        if joined:
            return {"kind": "reply", "text": f"💬 {joined[:500]}"}
        if tool_uses:
            return {"kind": "cmd", "text": f"🔧 工具调用: {', '.join(tool_uses)}"}
        return {"kind": "raw", "text": ""}
    if ev_type == "tool_call":
        sub = obj.get("subtype", "")
        tc = obj.get("tool_call") or {}
        name = next(iter(tc.keys()), "tool")
        detail = ""
        inner = tc.get(name) if isinstance(tc, dict) else None
        if isinstance(inner, dict):
            args = inner.get("args") or {}
            if isinstance(args, dict):
                detail = args.get("command") or args.get("path") or args.get("file_path") or ""
        tail = f" -> {str(detail)[:160]}" if detail else ""
        return {"kind": "cmd", "text": f"🔧 工具 ({sub}): {name}{tail}"}
    if ev_type == "result":
        res_txt = (obj.get("result") or "").strip()
        return {"kind": "system", "text": f"🏁 完成: {res_txt[:400]}"}
    return {"kind": "raw", "text": ""}


class WorkerDispatcher:
    """管理所有底层子进程任务、实时事件流落盘与急停控制。"""

    # 进程内保存活跃 Popen 句柄以便紧急停止
    _active_procs: Dict[str, subprocess.Popen] = {}
    _proc_lock = threading.Lock()

    def __init__(self, store) -> None:
        self.store = store
        self.runs_dir = Path(store._data_dir) / "runs"
        self.runs_dir.mkdir(parents=True, exist_ok=True)
        self.index_path = self.runs_dir / "runs_index.json"
        self._lock = _FileLock(self.runs_dir / "runs.lock")

    def _load_index(self) -> Dict[str, Dict[str, Any]]:
        if not self.index_path.exists():
            return {}
        try:
            return json.loads(self.index_path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _save_index(self, data: Dict[str, Dict[str, Any]]) -> None:
        tmp = self.index_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self.index_path)

    def _update_run_meta(self, run_id: str, **updates: Any) -> Dict[str, Any]:
        with self._lock:
            idx = self._load_index()
            rec = idx.get(run_id, {})
            rec.update(updates)
            idx[run_id] = rec
            self._save_index(idx)
            return dict(rec)

    def _append_event(self, run_id: str, kind: str, text: str) -> None:
        if not text:
            return
        ev = {"time": _now_cn(), "kind": kind, "text": text}
        ev_file = self.runs_dir / f"{run_id}.jsonl"
        with open(ev_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(ev, ensure_ascii=False) + "\n")
        self._update_run_meta(run_id, current_activity=text[:180], updated_at=_now_iso())

    def dispatch(
        self,
        project_id: str,
        platform: str,
        prompt: str,
        task_id: str = "",
        title: str = "",
        model: str = "",
        cwd: str = "",
        dispatched_by: str = "antigravity",
    ) -> Dict[str, Any]:
        """在后台异步拉起指定平台 (codex / cursor) 执行任务并实时流式记录。"""
        proj = self.store.get_project(project_id)
        if proj is None:
            raise KeyError(f"项目不存在: {project_id}")

        platform = platform.lower().strip()
        if platform not in ("codex", "cursor", "claude"):
            raise ValueError(f"底层无头调度目前支持 codex / cursor / claude，收到: {platform}")

        work_dir = (cwd or proj.get("workspace_path") or "").strip()
        if not work_dir or not os.path.isdir(work_dir):
            raise ValueError(f"项目未绑定有效的工作目录: {work_dir}")

        # 组装真实 CLI 命令
        if platform == "codex":
            exe = locate_codex_bin()
            if not exe:
                raise RuntimeError("未找到本机 codex.exe")
            cmd = [
                exe, "exec",
                "-C", work_dir,
                "--skip-git-repo-check",
                "--dangerously-bypass-approvals-and-sandbox",
                "--disable", "plugins",
                "--json",
            ]
            if model:
                cmd.extend(["-m", model])
            cmd.append("-")  # 从 stdin 读取完整 UTF-8 指令
        elif platform == "claude":
            exe = locate_claude_bin()
            if not exe:
                raise RuntimeError("未找到本机 claude.exe")
            cmd = [
                exe, "-p",
                "--output-format", "stream-json",
                "--verbose",
                "--dangerously-skip-permissions",
            ]
            if model:
                cmd.extend(["--model", model])
        else:
            exe = locate_cursor_agent_bin()
            if not exe:
                raise RuntimeError("未安装 Cursor Agent CLI (agent.cmd)")
            status = get_runners_status().get("cursor", {})
            if not status.get("logged_in"):
                raise RuntimeError(
                    "Cursor Agent CLI 尚未登录授权。请在网页「🔴 实时监控」页点击「🔑 一键授权 Cursor CLI」（或在终端执行 agent login）完成一次性登录。"
                )
            eff_model = model or "grok-4.7-high"
            cmd = [
                exe, "-p",
                "--force",
                "--sandbox", "disabled",
                "--trust",
                "--approve-mcps",
                "--workspace", work_dir,
                "--output-format", "stream-json",
                "--model", eff_model,
            ]

        run_id = str(uuid.uuid4())
        now = _now_iso()
        run_title = title or (prompt.strip().splitlines()[0][:60] if prompt.strip() else f"{platform} 任务")
        meta: Dict[str, Any] = {
            "id": run_id,
            "project_id": project_id,
            "project_name": proj["name"],
            "task_id": task_id,
            "platform": platform,
            "model": model,
            "dispatched_by": dispatched_by,
            "title": run_title,
            "prompt": prompt,
            "workspace": work_dir,
            "status": "running",
            "current_activity": f"正在启动 {platform} 进程...",
            "started_at": now,
            "started_cn": _now_cn(),
            "updated_at": now,
            "finished_at": "",
            "duration_sec": 0.0,
            "exit_code": None,
            "pid": None,
            "last_reply": "",
        }
        self._update_run_meta(run_id, **meta)

        with audit_context(channel="dispatcher", actor=dispatched_by):
            self.store.logger.append_audit(
                action="worker.start",
                project_id=project_id,
                project_name=proj["name"],
                target_id=run_id,
                target_label=run_title,
                actor=dispatched_by,
                summary=f"🚀 底层拉起 [{platform}] 执行：{run_title}",
                after={"run_id": run_id, "platform": platform, "model": model, "workspace": work_dir},
            )

        t = threading.Thread(
            target=self._worker_thread,
            args=(run_id, project_id, proj["name"], platform, cmd, prompt, work_dir),
            daemon=True,
        )
        t.start()
        return meta

    def _worker_thread(
        self,
        run_id: str,
        project_id: str,
        project_name: str,
        platform: str,
        cmd: List[str],
        prompt: str,
        work_dir: str,
    ) -> None:
        t0 = time.monotonic()
        last_reply = ""
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"

        try:
            proc = subprocess.Popen(
                cmd,
                cwd=work_dir,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                env=env,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            with self._proc_lock:
                self._active_procs[run_id] = proc
            self._update_run_meta(run_id, pid=proc.pid)
            self._append_event(run_id, "system", f"🟢 进程已拉起 (PID={proc.pid}, 工作目录={work_dir})")

            if proc.stdin:
                proc.stdin.write(prompt)
                if not prompt.endswith("\n"):
                    proc.stdin.write("\n")
                proc.stdin.close()

            if proc.stdout:
                for raw_line in proc.stdout:
                    parsed = _parse_stream_line(platform, raw_line)
                    if parsed["text"]:
                        if parsed["kind"] == "reply":
                            last_reply = parsed["text"]
                        self._append_event(run_id, parsed["kind"], parsed["text"])

            rc = proc.wait()
            dur = round(time.monotonic() - t0, 1)
            cur = self.get_run(run_id, include_events=False) or {}
            if cur.get("status") == "stopped":
                final_status = "stopped"
            else:
                final_status = "completed" if rc == 0 else "failed"

            summary_msg = f"{'✅ 执行完成' if final_status == 'completed' else ('⏹️ 已人工叫停' if final_status == 'stopped' else f'❌ 执行异常退出 (code={rc})')}，耗时 {dur}s"
            self._append_event(run_id, "system", summary_msg)
            self._update_run_meta(
                run_id,
                status=final_status,
                exit_code=rc,
                duration_sec=dur,
                finished_at=_now_iso(),
                last_reply=last_reply[:800],
                current_activity=summary_msg,
            )
            auto_sync(self.store, project_id)
            with audit_context(channel="dispatcher", actor=platform):
                self.store.logger.append_audit(
                    action=f"worker.{final_status}",
                    project_id=project_id,
                    project_name=project_name,
                    target_id=run_id,
                    target_label=cur.get("title", run_id[:8]),
                    actor=platform,
                    summary=f"{summary_msg} — {cur.get('title', '')}",
                    after={"run_id": run_id, "exit_code": rc, "duration_sec": dur, "last_reply": last_reply[:400]},
                )
        except Exception as e:
            dur = round(time.monotonic() - t0, 1)
            err_txt = f"❌ 启动或运行失败: {e}"
            self._append_event(run_id, "error", err_txt)
            self._update_run_meta(
                run_id,
                status="failed",
                exit_code=-1,
                duration_sec=dur,
                finished_at=_now_iso(),
                current_activity=err_txt,
            )
        finally:
            with self._proc_lock:
                self._active_procs.pop(run_id, None)

    def stop_run(self, run_id: str) -> Dict[str, Any]:
        """紧急叫停正在运行的底层任务（Windows 下连同子进程树一起终止）。"""
        meta = self.get_run(run_id, include_events=False)
        if not meta:
            raise KeyError(f"运行记录不存在: {run_id}")
        pid = meta.get("pid")
        self._update_run_meta(run_id, status="stopped", current_activity="⏹️ 收到人工急停指令...")
        with self._proc_lock:
            proc = self._active_procs.get(run_id)
        if pid:
            if os.name == "nt":
                subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", str(pid)],
                    capture_output=True, text=True, errors="ignore",
                )
            elif proc:
                proc.terminate()
        elif proc:
            proc.terminate()
        return self.get_run(run_id, include_events=False) or meta

    def list_runs(self, project_id: Optional[str] = None, limit: int = 30) -> List[Dict[str, Any]]:
        with self._lock:
            idx = self._load_index()
        items = list(idx.values())
        if project_id:
            items = [x for x in items if x.get("project_id") == project_id]
        items.sort(key=lambda x: x.get("started_at", ""), reverse=True)
        # 动态计算运行中任务的实时秒数
        now_dt = datetime.now(timezone.utc)
        for it in items[:limit]:
            if it.get("status") == "running" and it.get("started_at"):
                try:
                    st = datetime.fromisoformat(it["started_at"].replace("Z", "+00:00"))
                    it["duration_sec"] = round((now_dt - st).total_seconds(), 1)
                except Exception:
                    pass
        return items[:limit]

    def get_run(self, run_id: str, include_events: bool = True, tail: int = 150) -> Optional[Dict[str, Any]]:
        with self._lock:
            meta = self._load_index().get(run_id)
        if not meta:
            return None
        out = dict(meta)
        if out.get("status") == "running" and out.get("started_at"):
            try:
                st = datetime.fromisoformat(out["started_at"].replace("Z", "+00:00"))
                out["duration_sec"] = round((datetime.now(timezone.utc) - st).total_seconds(), 1)
            except Exception:
                pass
        if include_events:
            ev_file = self.runs_dir / f"{run_id}.jsonl"
            evs: List[Dict[str, Any]] = []
            if ev_file.exists():
                with open(ev_file, "r", encoding="utf-8", errors="ignore") as f:
                    for line in f:
                        line = line.strip()
                        if line:
                            try:
                                evs.append(json.loads(line))
                            except Exception:
                                pass
            out["events"] = evs[-tail:]
            out["total_events"] = len(evs)
        return out


# ───────────────────────── 当场核查台 (On-the-Spot Inspector) ─────────────────────────

def run_spot_check(store, project_id: str, check_kind: str) -> Dict[str, Any]:
    """
    供用户在网页上点击「当场核查」直接执行客观黑盒检验，不经过任何大模型润色（通用开源版，兼容任意项目）：
    - git_status   : 查看工作目录 Git 状态、差异摘要与最近提交
    - python_tests : 自动探测并运行工作目录的 Python 测试（pytest 或 unittest discover）
    - node_tests   : 若存在 package.json 则运行 npm test
    - project_tree : 检查工作目录顶层文件结构与 AI Nexus 同步文件状态
    """
    import sys as _sys
    proj = store.get_project(project_id)
    if proj is None:
        raise KeyError(f"项目不存在: {project_id}")
    ws = (proj.get("workspace_path") or "").strip()
    if not ws or not os.path.isdir(ws):
        raise ValueError("项目尚未绑定有效的工作目录")

    target_dir = ws
    if os.name == "nt":
        venv_py = os.path.join(target_dir, ".venv", "Scripts", "python.exe")
    else:
        venv_py = os.path.join(target_dir, ".venv", "bin", "python")
    py_exe = venv_py if os.path.exists(venv_py) else _sys.executable

    t0 = time.perf_counter()
    if check_kind == "git_status":
        r = subprocess.run(["git", "status", "-s"], cwd=target_dir, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10)
        r_diff = subprocess.run(["git", "diff", "--stat"], cwd=target_dir, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10)
        r_log = subprocess.run(["git", "log", "-n", "5", "--oneline"], cwd=target_dir, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10)
        if r.returncode != 0:
            out = f"📂 检查目录: {target_dir}\n\n当前目录尚未初始化 Git 仓库。\n{(r.stderr or '').strip()}"
            ok = False
        else:
            out = (
                f"📂 检查目录: {target_dir}\n\n"
                f"$ git status -s\n{r.stdout or '（工作区干净，无未提交变更）'}\n"
                f"$ git diff --stat\n{r_diff.stdout or '（无已跟踪文件差异）'}\n"
                f"$ git log -n 5 --oneline\n{r_log.stdout or '（暂无提交记录）'}"
            )
            ok = True
    elif check_kind == "python_tests":
        tests_dir = os.path.join(target_dir, "tests")
        has_pytest = subprocess.run(
            [py_exe, "-m", "pytest", "--version"],
            cwd=target_dir, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10,
        ).returncode == 0
        if has_pytest:
            cmd = [py_exe, "-m", "pytest", "-q"]
        elif os.path.isdir(tests_dir):
            cmd = [py_exe, "-m", "unittest", "discover", "-s", "tests", "-v"]
        else:
            cmd = [py_exe, "-m", "unittest", "discover", "-v"]
        r = subprocess.run(cmd, cwd=target_dir, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        out = f"$ {' '.join(cmd)}\n\n" + (r.stdout + ("\n" + r.stderr if r.stderr else "")).strip()
        ok = r.returncode == 0
    elif check_kind == "node_tests":
        pkg = os.path.join(target_dir, "package.json")
        if not os.path.exists(pkg):
            raise ValueError(f"当前工作目录未找到 package.json: {target_dir}")
        npm_bin = shutil.which("npm") or ("npm.cmd" if os.name == "nt" else "npm")
        r = subprocess.run([npm_bin, "test"], cwd=target_dir, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        out = (r.stdout + ("\n" + r.stderr if r.stderr else "")).strip()
        ok = r.returncode == 0
    elif check_kind == "project_tree":
        entries = sorted(os.listdir(target_dir))
        lines = [f"📂 工作目录: {target_dir}", f"顶层条目数: {len(entries)}", ""]
        for name in entries[:40]:
            full = os.path.join(target_dir, name)
            kind = "📁" if os.path.isdir(full) else "📄"
            lines.append(f"  {kind} {name}")
        if len(entries) > 40:
            lines.append(f"  ...（其余 {len(entries) - 40} 项已省略）")
        lines.append("")
        lines.append("🔗 AI Nexus 同步文件检查:")
        for rel in ("AGENTS.md", ".nexus", ".cursor/rules"):
            exists = os.path.exists(os.path.join(target_dir, rel))
            lines.append(f"  {'✅' if exists else '⚪'} {rel}")
        out = "\n".join(lines)
        ok = True
    else:
        raise ValueError(f"未知核查类型: {check_kind}（支持: git_status / python_tests / node_tests / project_tree）")

    dur = round((time.perf_counter() - t0) * 1000.0, 1)
    return {
        "check_kind": check_kind,
        "ok": ok,
        "duration_ms": dur,
        "checked_at": _now_cn(),
        "output": out,
    }
