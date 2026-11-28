"""
AI Nexus - 通用大模型 API 引擎 / Universal LLM API Provider Engine
====================================================================

不仅支持桌面/IDE/网页应用端，还支持直连任意大模型 API（零额外第三方依赖，纯 Python stdlib）：
- 支持所有 OpenAI 兼容协议（DeepSeek、Kimi、智谱 GLM、豆包火山方舟、通义千问、OpenAI、OpenRouter、硅基流动、本地 Ollama、任意中转站）
- 支持 Anthropic Messages 协议
- API Key 仅保存在本地 data/api_providers.json（已被 .gitignore 忽略），接口返回自动脱敏
- 调用时可一键自动注入当前项目的共享上下文简报，并可将回复一键沉淀回共享上下文或产物
"""

from __future__ import annotations

import copy
import json
import os
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from nexus.logger import _FileLock
from nexus.sync import render_briefing


API_PROVIDER_PRESETS: List[Dict[str, Any]] = [
    {
        "id": "deepseek-api",
        "name": "DeepSeek API",
        "icon": "🐳",
        "color": "#0EA5E9",
        "protocol": "openai",
        "base_url": "https://api.deepseek.com/v1",
        "model": "deepseek-chat",
        "models_hint": "deepseek-chat / deepseek-reasoner",
        "note": "性价比极高，深度推理与代码推导强",
        "key_required": True,
    },
    {
        "id": "kimi-api",
        "name": "月之暗面 Kimi API",
        "icon": "🌙",
        "color": "#8B5CF6",
        "protocol": "openai",
        "base_url": "https://api.moonshot.cn/v1",
        "model": "moonshot-v1-8k",
        "models_hint": "moonshot-v1-8k / moonshot-v1-32k / kimi-k2-0711-preview",
        "note": "超长上下文与中文文档分析",
        "key_required": True,
    },
    {
        "id": "zhipu-api",
        "name": "智谱 GLM API",
        "icon": "🔥",
        "color": "#FF6B35",
        "protocol": "openai",
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "model": "glm-4-flash",
        "models_hint": "glm-4-flash(免费) / glm-4-plus / glm-4.5",
        "note": "glm-4-flash 免费额度充足，适合日常辅助",
        "key_required": True,
    },
    {
        "id": "doubao-api",
        "name": "豆包 (火山方舟 API)",
        "icon": "🫘",
        "color": "#2563EB",
        "protocol": "openai",
        "base_url": "https://ark.cn-beijing.volces.com/api/v3",
        "model": "doubao-1-5-pro-32k-250115",
        "models_hint": "填你的接入点 Endpoint ID (ep-xxx) 或模型名",
        "note": "字节火山方舟，中文润色与高频问答极快",
        "key_required": True,
    },
    {
        "id": "qwen-api",
        "name": "通义千问 DashScope API",
        "icon": "☁️",
        "color": "#7C3AED",
        "protocol": "openai",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "model": "qwen-plus",
        "models_hint": "qwen-plus / qwen-max / qwen-coder-plus",
        "note": "阿里百炼 OpenAI 兼容模式，代码与中文均衡",
        "key_required": True,
    },
    {
        "id": "openai-api",
        "name": "OpenAI API",
        "icon": "💬",
        "color": "#10B981",
        "protocol": "openai",
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
        "models_hint": "gpt-4o-mini / gpt-4o / o3-mini",
        "note": "OpenAI 官方接口（支持任意兼容中转地址）",
        "key_required": True,
    },
    {
        "id": "anthropic-api",
        "name": "Anthropic Claude API",
        "icon": "🕵️",
        "color": "#D97706",
        "protocol": "anthropic",
        "base_url": "https://api.anthropic.com",
        "model": "claude-sonnet-4-20250514",
        "models_hint": "claude-sonnet-4-20250514 / claude-3-7-sonnet-latest",
        "note": "原生 Anthropic Messages 协议，计算与代码能力顶尖",
        "key_required": True,
    },
    {
        "id": "siliconflow-api",
        "name": "硅基流动 SiliconFlow",
        "icon": "⚡",
        "color": "#6366F1",
        "protocol": "openai",
        "base_url": "https://api.siliconflow.cn/v1",
        "model": "deepseek-ai/DeepSeek-V3",
        "models_hint": "deepseek-ai/DeepSeek-V3 / Qwen/Qwen2.5-72B-Instruct",
        "note": "聚合多家开源大模型，国内直连速度快",
        "key_required": True,
    },
    {
        "id": "openrouter-api",
        "name": "OpenRouter",
        "icon": "🌐",
        "color": "#EC4899",
        "protocol": "openai",
        "base_url": "https://openrouter.ai/api/v1",
        "model": "anthropic/claude-3.5-sonnet",
        "models_hint": "一个 Key 调用全球 200+ 顶级模型",
        "note": "聚合全球主流模型与免费模型额度",
        "key_required": True,
    },
    {
        "id": "ollama-local",
        "name": "Ollama 本地模型",
        "icon": "🦙",
        "color": "#14B8A6",
        "protocol": "openai",
        "base_url": "http://127.0.0.1:11434/v1",
        "model": "qwen2.5:7b",
        "models_hint": "qwen2.5:7b / deepseek-r1:8b / llama3.1",
        "note": "纯离线本地免费模型，无需 API Key",
        "key_required": False,
    },
]


def _mask_key(key: str) -> str:
    k = (key or "").strip()
    if not k:
        return ""
    if len(k) <= 8:
        return "*" * len(k)
    return f"{k[:4]}***{k[-4:]}"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class ApiProviderManager:
    """管理本地大模型 API 接入点与直连调用（数据保存在 data/api_providers.json）。"""

    def __init__(self, store) -> None:
        self.store = store
        self._dir = Path(store._data_dir)
        self._dir.mkdir(parents=True, exist_ok=True)
        self._path = self._dir / "api_providers.json"
        self._lock = _FileLock(self._dir / "api_providers.lock")

    def _load(self) -> Dict[str, Dict[str, Any]]:
        if not self._path.exists():
            return {}
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _save(self, data: Dict[str, Dict[str, Any]]) -> None:
        tmp = self._path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self._path)

    @staticmethod
    def _public_view(item: Dict[str, Any]) -> Dict[str, Any]:
        out = copy.deepcopy(item)
        raw_key = out.pop("api_key", "")
        out["has_key"] = bool(raw_key)
        out["api_key_masked"] = _mask_key(raw_key)
        return out

    def list_providers(self) -> List[Dict[str, Any]]:
        with self._lock:
            data = self._load()
        return [self._public_view(v) for v in data.values()]

    def get_provider_raw(self, provider_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            data = self._load()
        item = data.get(provider_id)
        return copy.deepcopy(item) if item else None

    def save_provider(
        self,
        id: str,
        name: str,
        base_url: str,
        model: str,
        api_key: str = "",
        protocol: str = "openai",
        icon: str = "⚡",
        color: str = "#6366F1",
        note: str = "",
        system_prompt: str = "",
    ) -> Dict[str, Any]:
        pid = (id or "").strip().lower().replace(" ", "-")
        if not pid:
            raise ValueError("API 配置 ID 不能为空")
        if not (name or "").strip():
            raise ValueError("显示名称不能为空")
        if not (base_url or "").strip():
            raise ValueError("Base URL 不能为空")
        if not (model or "").strip():
            raise ValueError("模型名称不能为空")
        proto = (protocol or "openai").strip().lower()
        if proto not in ("openai", "anthropic"):
            raise ValueError("protocol 仅支持 openai 或 anthropic")

        now = _now_iso()
        with self._lock:
            data = self._load()
            prev = data.get(pid, {})
            eff_key = api_key.strip() if api_key and api_key.strip() else prev.get("api_key", "")
            rec: Dict[str, Any] = {
                "id": pid,
                "name": name.strip(),
                "base_url": base_url.strip().rstrip("/"),
                "model": model.strip(),
                "api_key": eff_key,
                "protocol": proto,
                "icon": (icon or "⚡").strip(),
                "color": (color or "#6366F1").strip(),
                "note": (note or "").strip(),
                "system_prompt": (system_prompt or "").strip(),
                "created_at": prev.get("created_at", now),
                "updated_at": now,
            }
            data[pid] = rec
            self._save(data)
        return self._public_view(rec)

    def delete_provider(self, provider_id: str) -> bool:
        with self._lock:
            data = self._load()
            if provider_id not in data:
                return False
            del data[provider_id]
            self._save(data)
            return True

    def _invoke_http(
        self,
        prov: Dict[str, Any],
        messages: List[Dict[str, str]],
        system_text: str = "",
        max_tokens: Optional[int] = None,
        timeout_sec: int = 90,
    ) -> Dict[str, Any]:
        proto = prov.get("protocol", "openai")
        base_url = prov["base_url"].rstrip("/")
        api_key = prov.get("api_key", "")
        model = prov["model"]

        t0 = time.perf_counter()
        if proto == "anthropic":
            url = base_url if base_url.endswith("/v1/messages") else f"{base_url}/v1/messages"
            headers = {
                "Content-Type": "application/json",
                "anthropic-version": "2023-06-01",
            }
            if api_key:
                headers["x-api-key"] = api_key
            payload: Dict[str, Any] = {
                "model": model,
                "max_tokens": max_tokens or 2048,
                "messages": messages,
            }
            if system_text:
                payload["system"] = system_text
        else:
            url = base_url if base_url.endswith("/chat/completions") else f"{base_url}/chat/completions"
            headers = {"Content-Type": "application/json"}
            if api_key:
                headers["Authorization"] = f"Bearer {api_key}"
            full_msgs = ([{"role": "system", "content": system_text}] if system_text else []) + messages
            payload = {
                "model": model,
                "messages": full_msgs,
            }
            if max_tokens:
                payload["max_tokens"] = max_tokens

        req = urllib.request.Request(
            url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                body = json.loads(raw)
        except urllib.error.HTTPError as he:
            err_body = he.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"HTTP {he.code}: {err_body[:400]}") from he
        except urllib.error.URLError as ue:
            raise RuntimeError(f"网络连接失败: {ue.reason}") from ue

        latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)

        if proto == "anthropic":
            parts = body.get("content") or []
            reply = "\n".join(p.get("text", "") for p in parts if isinstance(p, dict) and p.get("type") == "text").strip()
            usage = body.get("usage") or {}
        else:
            choices = body.get("choices") or []
            msg = (choices[0].get("message") or {}) if choices else {}
            reasoning = (msg.get("reasoning_content") or "").strip()
            content = (msg.get("content") or "").strip()
            reply = f"【思考过程】\n{reasoning}\n\n【最终回答】\n{content}" if (reasoning and content) else (content or reasoning)
            usage = body.get("usage") or {}

        return {
            "reply": reply,
            "model": body.get("model") or model,
            "usage": usage,
            "latency_ms": latency_ms,
        }

    def test_provider(self, provider_id: str) -> Dict[str, Any]:
        prov = self.get_provider_raw(provider_id)
        if prov is None:
            raise KeyError(f"未找到 API 配置: {provider_id}")
        try:
            res = self._invoke_http(
                prov,
                messages=[{"role": "user", "content": "请只回复 OK 两个字。"}],
                max_tokens=16,
                timeout_sec=25,
            )
            return {"ok": True, **res}
        except Exception as e:
            return {"ok": False, "error": str(e), "latency_ms": 0}

    def run_prompt(
        self,
        provider_id: str,
        prompt: str,
        project_id: str = "",
        include_briefing: bool = True,
        save_context_key: str = "",
        save_artifact_name: str = "",
    ) -> Dict[str, Any]:
        prov = self.get_provider_raw(provider_id)
        if prov is None:
            raise KeyError(f"未找到 API 配置: {provider_id}")
        if not (prompt or "").strip():
            raise ValueError("提示词不能为空")

        sys_parts: List[str] = []
        if prov.get("system_prompt"):
            sys_parts.append(prov["system_prompt"])
        if project_id and include_briefing:
            try:
                briefing = render_briefing(self.store, project_id, ctx_limit=1500)
                sys_parts.append(
                    "以下是当前项目的 AI Nexus 共享上下文与任务进度，请严格基于此上下文回答：\n\n" + briefing
                )
            except Exception:
                pass
        system_text = "\n\n---\n\n".join(sys_parts)

        res = self._invoke_http(
            prov,
            messages=[{"role": "user", "content": prompt.strip()}],
            system_text=system_text,
            timeout_sec=120,
        )

        saved_context = None
        saved_artifact = None
        if project_id:
            if save_context_key and save_context_key.strip():
                saved_context = self.store.save_context(
                    project_id=project_id,
                    key=save_context_key.strip(),
                    value=res["reply"],
                    source_platform=provider_id,
                )
            if save_artifact_name and save_artifact_name.strip():
                saved_artifact = self.store.save_artifact(
                    project_id=project_id,
                    name=save_artifact_name.strip(),
                    content=res["reply"],
                    type="note",
                    source_platform=provider_id,
                )

        return {
            "provider_id": provider_id,
            "provider_name": prov["name"],
            "saved_context": saved_context,
            "saved_artifact": saved_artifact,
            **res,
        }
