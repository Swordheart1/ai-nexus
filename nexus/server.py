"""
AI Nexus - Flask HTTP Server
Serves the REST API and static dashboard for the AI coordination hub.
"""

import copy
import os
import urllib.parse
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
from nexus.logger import _ctx as _audit_tls
from nexus.store import NexusStore, PLATFORM_CATEGORIES
from nexus.sync import auto_sync, get_mcp_snippets, install_mcp, render_briefing, sync_project, unsync_project
from nexus.extractor import discover_local_sources, populate_project_from_real_sources
from nexus.dispatcher import WorkerDispatcher, get_runners_status, run_spot_check, trigger_cursor_cli_login
from nexus.api_client import API_PROVIDER_PRESETS, ApiProviderManager


def create_app(data_dir: str = "./data") -> Flask:
    """Create and configure the Flask application."""
    static_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "static")
    app = Flask(__name__, static_folder=static_dir)
    CORS(app)

    store = NexusStore(data_dir)
    dispatcher = WorkerDispatcher(store)
    api_mgr = ApiProviderManager(store)

    @app.before_request
    def _set_web_audit_ctx():
        _audit_tls.channel = "web"
        _audit_tls.actor = "web"

    @app.teardown_request
    def _clear_web_audit_ctx(_exc=None):
        _audit_tls.channel = "internal"
        _audit_tls.actor = ""

    # ── Error handlers ───────────────────────────────────────────────

    @app.errorhandler(404)
    def not_found(e):
        return jsonify({"error": "Not found"}), 404

    @app.errorhandler(400)
    def bad_request(e):
        return jsonify({"error": str(e)}), 400

    @app.errorhandler(500)
    def internal_error(e):
        return jsonify({"error": "Internal server error"}), 500

    # ── Dashboard ────────────────────────────────────────────────────

    @app.route("/")
    def index():
        return send_from_directory(static_dir, "index.html")

    @app.route("/<path:filename>")
    def static_files(filename: str):
        return send_from_directory(static_dir, filename)

    # ── Projects ─────────────────────────────────────────────────────

    @app.route("/api/projects", methods=["GET"])
    def list_projects():
        try:
            projects = store.list_projects()
            return jsonify({"projects": projects})
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    @app.route("/api/projects", methods=["POST"])
    def create_project():
        data = request.get_json()
        if not data or "name" not in data:
            return jsonify({"error": "Missing required field: name"}), 400
        try:
            ws = (data.get("workspace_path") or "").strip()
            docx_path = (data.get("docx_path") or "").strip()
            if ws and os.path.isfile(ws) and ws.lower().endswith(".docx"):
                docx_path = ws
                ws = os.path.dirname(ws)
            if ws and not os.path.isdir(ws):
                return jsonify({"error": f"工作目录不存在: {ws}"}), 400
            project = store.create_project(
                name=data["name"],
                description=data.get("description", ""),
                workspace_path=ws,
            )
            extract_result = None
            if data.get("auto_extract", True):
                try:
                    extract_result = populate_project_from_real_sources(
                        store, project["id"], workspace_path=ws or None, docx_path=docx_path or None
                    )
                    project = store.get_project(project["id"])
                except Exception:
                    pass
            sync_result = None
            if project.get("workspace_path"):
                try:
                    sync_result = sync_project(store, project["id"])
                except Exception as e:  # noqa: BLE001
                    sync_result = {"error": str(e)}
            return jsonify({"project": project, "sync": sync_result, "extract": extract_result}), 201
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    @app.route("/api/projects/<project_id>", methods=["GET"])
    def get_project(project_id: str):
        try:
            project = store.get_project(project_id)
            if project is None:
                return jsonify({"error": "Project not found"}), 404
            res = copy.deepcopy(project)
            res["tasks_list"] = list(project.get("tasks", {}).values())
            res["contexts_list"] = list(project.get("contexts", {}).values())
            res["handoffs_list"] = list(project.get("handoffs", {}).values())
            res["artifacts_list"] = list(project.get("artifacts", {}).values())
            return jsonify({"project": res})
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    @app.route("/api/projects/<project_id>", methods=["PUT", "POST"])
    def update_project(project_id: str):
        data = request.get_json()
        if not data:
            return jsonify({"error": "No data provided"}), 400
        try:
            old_proj = store.get_project(project_id)
            if old_proj is None:
                return jsonify({"error": "Project not found"}), 404
            if "workspace_path" in data:
                ws = (data["workspace_path"] or "").strip()
                if ws and not os.path.isdir(ws):
                    return jsonify({"error": f"工作目录不存在: {ws}"}), 400
                data["workspace_path"] = ws
                old_ws = (old_proj.get("workspace_path") or "").strip()
                if old_ws and (not ws or os.path.normcase(os.path.abspath(old_ws)) != os.path.normcase(os.path.abspath(ws))):
                    unsync_project(project_id, old_ws)
            project = store.update_project(project_id, **data)
            return jsonify({"project": project})
        except KeyError as e:
            return jsonify({"error": str(e)}), 404
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    @app.route("/api/projects/<project_id>", methods=["DELETE"])
    def delete_project(project_id: str):
        try:
            old_proj = store.get_project(project_id)
            store.delete_project(project_id)
            if old_proj and old_proj.get("workspace_path"):
                unsync_project(project_id, old_proj["workspace_path"])
            return jsonify({"success": True})
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    # ── Contexts ─────────────────────────────────────────────────────

    @app.route("/api/projects/<project_id>/contexts", methods=["GET"])
    def list_contexts(project_id: str):
        try:
            contexts = store.list_contexts(project_id)
            return jsonify({"contexts": contexts})
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    @app.route("/api/projects/<project_id>/contexts", methods=["POST"])
    def save_context(project_id: str):
        data = request.get_json()
        if not data or "key" not in data or "value" not in data:
            return jsonify({"error": "Missing required fields: key, value"}), 400
        try:
            context = store.save_context(
                project_id=project_id,
                key=data["key"],
                value=data["value"],
                source_platform=data.get("source_platform", "unknown"),
            )
            return jsonify({"context": context}), 201
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    @app.route("/api/projects/<project_id>/contexts/<path:key>", methods=["DELETE"])
    def delete_context(project_id: str, key: str):
        try:
            decoded_key = urllib.parse.unquote(key)
            store.delete_context(project_id, decoded_key)
            return jsonify({"success": True})
        except KeyError as e:
            return jsonify({"error": str(e)}), 404
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    # ── Tasks ────────────────────────────────────────────────────────

    @app.route("/api/projects/<project_id>/tasks", methods=["GET"])
    def list_tasks(project_id: str):
        status = request.args.get("status")
        platform = request.args.get("platform")
        try:
            tasks = store.list_tasks(project_id, status=status, platform=platform)
            return jsonify({"tasks": tasks})
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    @app.route("/api/projects/<project_id>/tasks", methods=["POST"])
    def create_task(project_id: str):
        data = request.get_json()
        if not data or "title" not in data:
            return jsonify({"error": "Missing required field: title"}), 400
        try:
            task = store.create_task(
                project_id=project_id,
                title=data["title"],
                description=data.get("description", ""),
                assigned_platform=data.get("assigned_platform", ""),
                priority=data.get("priority", "medium"),
            )
            return jsonify({"task": task}), 201
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    @app.route("/api/projects/<project_id>/tasks/<task_id>", methods=["PUT"])
    def update_task(project_id: str, task_id: str):
        data = request.get_json()
        if not data:
            return jsonify({"error": "No update data provided"}), 400
        try:
            task = store.update_task(project_id, task_id, **data)
            return jsonify({"task": task})
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        except KeyError as e:
            return jsonify({"error": str(e)}), 404
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    @app.route("/api/projects/<project_id>/tasks/<task_id>", methods=["DELETE"])
    def delete_task(project_id: str, task_id: str):
        try:
            store.delete_task(project_id, task_id)
            return jsonify({"success": True})
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    # ── Handoffs ─────────────────────────────────────────────────────

    @app.route("/api/projects/<project_id>/handoffs", methods=["GET"])
    def list_handoffs(project_id: str):
        try:
            handoffs = store.list_handoffs(project_id)
            return jsonify({"handoffs": handoffs})
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    @app.route("/api/projects/<project_id>/handoffs", methods=["POST"])
    def create_handoff(project_id: str):
        data = request.get_json()
        if not data:
            return jsonify({"error": "Missing request body"}), 400
        required = ["from_platform", "to_platform", "task_description"]
        for field in required:
            if field not in data:
                return jsonify({"error": f"Missing required field: {field}"}), 400
        try:
            handoff = store.create_handoff(
                project_id=project_id,
                from_platform=data["from_platform"],
                to_platform=data["to_platform"],
                task_description=data["task_description"],
                context_keys=data.get("context_keys"),
            )
            try:
                prompt = store.generate_handoff_prompt(project_id, handoff["id"])
            except Exception:
                prompt = ""
            return jsonify({"handoff": handoff, "prompt": prompt}), 201
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    @app.route("/api/projects/<project_id>/handoffs/<handoff_id>/prompt", methods=["GET"])
    def get_handoff_prompt(project_id: str, handoff_id: str):
        try:
            prompt = store.generate_handoff_prompt(project_id, handoff_id)
            return jsonify({"prompt": prompt})
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    @app.route("/api/projects/<project_id>/handoffs/<handoff_id>", methods=["PUT"])
    def update_handoff(project_id: str, handoff_id: str):
        data = request.get_json()
        if not data or "status" not in data:
            return jsonify({"error": "Missing required field: status"}), 400
        try:
            handoff = store.update_handoff_status(project_id, handoff_id, data["status"])
            return jsonify({"handoff": handoff})
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        except KeyError as e:
            return jsonify({"error": str(e)}), 404
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    # ── Artifacts ────────────────────────────────────────────────────

    @app.route("/api/projects/<project_id>/artifacts", methods=["GET"])
    def list_artifacts(project_id: str):
        try:
            artifacts = store.list_artifacts(project_id)
            return jsonify({"artifacts": artifacts})
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    @app.route("/api/projects/<project_id>/artifacts", methods=["POST"])
    def save_artifact(project_id: str):
        data = request.get_json()
        if not data:
            return jsonify({"error": "Missing request body"}), 400
        required = ["name", "content", "type"]
        for field in required:
            if field not in data:
                return jsonify({"error": f"Missing required field: {field}"}), 400
        try:
            artifact = store.save_artifact(
                project_id=project_id,
                name=data["name"],
                content=data["content"],
                type=data.get("type", "note"),
                source_platform=data.get("source_platform", "unknown"),
                task_id=data.get("task_id"),
            )
            return jsonify({"artifact": artifact}), 201
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        except KeyError as e:
            return jsonify({"error": str(e)}), 404
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    # ── Platforms ────────────────────────────────────────────────────

    @app.route("/api/platforms", methods=["GET"])
    def list_platforms():
        try:
            include_disabled = request.args.get("include_disabled", "true").lower() != "false"
            platforms = store.list_platforms(include_disabled=include_disabled)
            return jsonify({"platforms": platforms, "categories": PLATFORM_CATEGORIES})
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    @app.route("/api/platforms/catalog", methods=["GET"])
    def list_platform_catalog():
        try:
            return jsonify({
                "catalog": store.list_platform_catalog(),
                "categories": PLATFORM_CATEGORIES,
            })
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    @app.route("/api/platforms/preset/<platform_id>", methods=["POST"])
    def import_preset_platform(platform_id: str):
        try:
            platform = store.import_preset_platform(platform_id)
            return jsonify({"platform": platform}), 201
        except KeyError as e:
            return jsonify({"error": str(e)}), 404
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    @app.route("/api/platforms", methods=["POST"])
    def add_platform():
        data = request.get_json()
        if not data:
            return jsonify({"error": "Missing request body"}), 400
        for field in ("id", "name"):
            if not (data.get(field) or "").strip():
                return jsonify({"error": f"Missing required field: {field}"}), 400
        try:
            caps = data.get("capabilities", [])
            if isinstance(caps, str):
                caps = [c.strip() for c in caps.replace("，", ",").split(",") if c.strip()]
            platform = store.add_platform(
                id=data["id"],
                name=data["name"],
                type=data.get("type", "custom"),
                capabilities=caps,
                mcp_support=bool(data.get("mcp_support", False)),
                color=data.get("color", "#6366F1"),
                icon=data.get("icon", "🤖"),
                category=data.get("category", ""),
                strength_note=data.get("strength_note", ""),
                integration_mode=data.get("integration_mode", ""),
                url=data.get("url", ""),
                enabled=bool(data.get("enabled", True)),
            )
            return jsonify({"platform": platform}), 201
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    @app.route("/api/platforms/<platform_id>", methods=["PUT"])
    def update_platform(platform_id: str):
        data = request.get_json()
        if not data:
            return jsonify({"error": "Missing request body"}), 400
        try:
            if "capabilities" in data and isinstance(data["capabilities"], str):
                data["capabilities"] = [
                    c.strip() for c in data["capabilities"].replace("，", ",").split(",") if c.strip()
                ]
            platform = store.update_platform(platform_id, **data)
            return jsonify({"platform": platform})
        except KeyError as e:
            return jsonify({"error": str(e)}), 404
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    @app.route("/api/platforms/<platform_id>", methods=["DELETE"])
    def remove_platform(platform_id: str):
        try:
            removed = store.remove_platform(platform_id)
            if not removed:
                return jsonify({"error": f"Platform not found: {platform_id}"}), 404
            return jsonify({"success": True})
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    # ── Auto sync: 数据一变，工作目录里的 AGENTS.md 等自动刷新 ─────────
    import re as _re
    _proj_path = _re.compile(r"^/api/projects/([^/]+)(/.*)?$")

    @app.after_request
    def _auto_sync(resp):
        if request.method != "GET" and resp.status_code < 300:
            m = _proj_path.match(request.path)
            if m and not (m.group(2) or "").startswith("/sync"):
                auto_sync(store, m.group(1))
        return resp

    # ── 同步 / 简报 / 接入各平台 ──────────────────────────────────────
    root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    abs_data = os.path.abspath(data_dir)

    @app.route("/api/projects/<project_id>/sync", methods=["POST"])
    def sync_to_platforms(project_id: str):
        try:
            return jsonify(sync_project(store, project_id))
        except (ValueError, KeyError) as e:
            return jsonify({"error": str(e)}), 400

    @app.route("/api/projects/<project_id>/briefing", methods=["GET"])
    def get_briefing(project_id: str):
        try:
            return jsonify({"briefing": "# 🌐 AI Nexus 项目简报\n\n" + render_briefing(store, project_id)})
        except KeyError as e:
            return jsonify({"error": str(e)}), 404

    @app.route("/api/info", methods=["GET"])
    def info():
        return jsonify({
            "app_dir": root_dir,
            "data_file": os.path.join(abs_data, "nexus_store.json"),
            "audit_log_file": os.path.join(abs_data, "audit_log.jsonl"),
            "mcp_log_file": os.path.join(abs_data, "mcp_calls.jsonl"),
            "start_bat": os.path.join(root_dir, "start.bat"),
        })

    @app.route("/api/projects/<project_id>/logs", methods=["GET"])
    def get_project_logs(project_id: str):
        limit = int(request.args.get("limit", 100))
        return jsonify({
            "audit_logs": store.logger.list_audit_logs(project_id=project_id, limit=limit),
            "mcp_calls": store.logger.list_mcp_calls(project_id=project_id, limit=limit),
        })

    @app.route("/api/projects/<project_id>/logs/<event_id>/restore", methods=["POST"])
    def restore_project_log(project_id: str, event_id: str):
        try:
            restored = store.restore_audit_event(project_id, event_id)
            return jsonify({"restored": restored})
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        except KeyError as e:
            return jsonify({"error": str(e)}), 404

    @app.route("/api/projects/<project_id>/worklog", methods=["GET"])
    def get_project_worklog(project_id: str):
        proj = store.get_project(project_id)
        if proj is None:
            return jsonify({"error": "Project not found"}), 404
        return jsonify({
            "worklog": store.logger.render_worklog_markdown(project_id, proj["name"])
        })

    @app.route("/api/install-mcp", methods=["POST"])
    def api_install_mcp():
        data = request.get_json(silent=True) or {}
        try:
            res = install_mcp(os.path.join(root_dir, "run.py"), abs_data,
                              dry_run=not data.get("apply", False))
            res["snippets"] = get_mcp_snippets(os.path.join(root_dir, "run.py"), abs_data)
            return jsonify(res)
        except Exception as e:  # noqa: BLE001
            return jsonify({"error": str(e)}), 500

    @app.route("/api/mcp-snippet", methods=["GET"])
    def api_mcp_snippet():
        try:
            return jsonify(get_mcp_snippets(os.path.join(root_dir, "run.py"), abs_data))
        except Exception as e:  # noqa: BLE001
            return jsonify({"error": str(e)}), 500

    @app.route("/api/discover", methods=["GET"])
    def api_discover():
        try:
            return jsonify(discover_local_sources())
        except Exception as e:  # noqa: BLE001
            return jsonify({"error": str(e)}), 500

    @app.route("/api/projects/<project_id>/extract", methods=["POST"])
    def api_extract_project(project_id: str):
        data = request.get_json(silent=True) or {}
        ws = (data.get("workspace_path") or "").strip() or None
        docx_path = (data.get("docx_path") or "").strip() or None
        if ws and os.path.isfile(ws) and ws.lower().endswith(".docx"):
            docx_path = ws
            ws = os.path.dirname(ws)
        try:
            res = populate_project_from_real_sources(
                store,
                project_id,
                workspace_path=ws,
                docx_path=docx_path,
                clear_existing=bool(data.get("clear_existing", False)),
            )
            auto_sync(store, project_id)
            return jsonify(res)
        except (ValueError, KeyError) as e:
            return jsonify({"error": str(e)}), 400
        except Exception as e:  # noqa: BLE001
            return jsonify({"error": str(e)}), 500

    @app.route("/api/import-local", methods=["POST"])
    def api_import_local():
        data = request.get_json(silent=True) or {}
        name = (data.get("name") or "").strip()
        ws = (data.get("path") or data.get("workspace_path") or "").strip()
        docx_path = (data.get("docx_path") or "").strip() or None
        if not name and ws:
            name = os.path.basename(ws)
        if not name:
            return jsonify({"error": "缺少项目名称"}), 400
        try:
            project = store.create_project(
                name=name,
                description=data.get("description") or f"从本机真实目录导入: {docx_path or ws}",
                workspace_path=ws,
            )
            ext = populate_project_from_real_sources(
                store, project["id"], workspace_path=ws or None, docx_path=docx_path
            )
            auto_sync(store, project["id"])
            return jsonify({"project": store.get_project(project["id"]), "extract": ext}), 201
        except Exception as e:  # noqa: BLE001
            return jsonify({"error": str(e)}), 500

    # ── 底层无头调度 / 实时监控 / 当场核查 ──────────────────────────────
    @app.route("/api/runners/status", methods=["GET"])
    def api_runners_status():
        return jsonify({"runners": get_runners_status()})

    @app.route("/api/runners/cursor-login", methods=["POST"])
    def api_cursor_login():
        try:
            return jsonify(trigger_cursor_cli_login())
        except Exception as e:  # noqa: BLE001
            return jsonify({"error": str(e)}), 400

    @app.route("/api/projects/<project_id>/runs", methods=["GET"])
    def api_list_runs(project_id: str):
        limit = int(request.args.get("limit", 30))
        return jsonify({"runs": dispatcher.list_runs(project_id=project_id, limit=limit)})

    @app.route("/api/projects/<project_id>/runs", methods=["POST"])
    def api_dispatch_run(project_id: str):
        data = request.get_json(silent=True) or {}
        platform = (data.get("platform") or "").strip()
        prompt = (data.get("prompt") or "").strip()
        if not platform or not prompt:
            return jsonify({"error": "缺少必填字段: platform, prompt"}), 400
        try:
            run_meta = dispatcher.dispatch(
                project_id=project_id,
                platform=platform,
                prompt=prompt,
                task_id=data.get("task_id", ""),
                title=data.get("title", ""),
                model=data.get("model", ""),
                cwd=data.get("cwd", ""),
                dispatched_by=data.get("dispatched_by", "web"),
            )
            return jsonify({"run": run_meta}), 201
        except (ValueError, KeyError, RuntimeError) as e:
            return jsonify({"error": str(e)}), 400
        except Exception as e:  # noqa: BLE001
            return jsonify({"error": str(e)}), 500

    @app.route("/api/runs/<run_id>", methods=["GET"])
    def api_get_run(run_id: str):
        tail = int(request.args.get("tail", 150))
        rec = dispatcher.get_run(run_id, include_events=True, tail=tail)
        if rec is None:
            return jsonify({"error": "Run not found"}), 404
        return jsonify({"run": rec})

    @app.route("/api/runs/<run_id>/stop", methods=["POST"])
    def api_stop_run(run_id: str):
        try:
            return jsonify({"run": dispatcher.stop_run(run_id)})
        except KeyError as e:
            return jsonify({"error": str(e)}), 404
        except Exception as e:  # noqa: BLE001
            return jsonify({"error": str(e)}), 500

    @app.route("/api/projects/<project_id>/spot-check", methods=["POST"])
    def api_spot_check(project_id: str):
        data = request.get_json(silent=True) or {}
        kind = (data.get("check_kind") or "git_status").strip()
        try:
            return jsonify(run_spot_check(store, project_id, kind))
        except (ValueError, KeyError) as e:
            return jsonify({"error": str(e)}), 400
        except Exception as e:  # noqa: BLE001
            return jsonify({"error": str(e)}), 500

    # ── 通用大模型 API 接入与直连调用 ─────────────────────────────────
    @app.route("/api/api-providers", methods=["GET"])
    def list_api_providers():
        return jsonify({
            "providers": api_mgr.list_providers(),
            "presets": API_PROVIDER_PRESETS,
        })

    @app.route("/api/api-providers", methods=["POST"])
    def save_api_provider():
        data = request.get_json(silent=True) or {}
        try:
            prov = api_mgr.save_provider(
                id=data.get("id", ""),
                name=data.get("name", ""),
                base_url=data.get("base_url", ""),
                model=data.get("model", ""),
                api_key=data.get("api_key", ""),
                protocol=data.get("protocol", "openai"),
                icon=data.get("icon", "⚡"),
                color=data.get("color", "#6366F1"),
                note=data.get("note", ""),
                system_prompt=data.get("system_prompt", ""),
            )
            return jsonify({"provider": prov}), 201
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        except Exception as e:  # noqa: BLE001
            return jsonify({"error": str(e)}), 500

    @app.route("/api/api-providers/<provider_id>", methods=["DELETE"])
    def delete_api_provider(provider_id: str):
        if not api_mgr.delete_provider(provider_id):
            return jsonify({"error": f"Provider not found: {provider_id}"}), 404
        return jsonify({"success": True})

    @app.route("/api/api-providers/<provider_id>/test", methods=["POST"])
    def test_api_provider(provider_id: str):
        try:
            return jsonify(api_mgr.test_provider(provider_id))
        except KeyError as e:
            return jsonify({"error": str(e)}), 404
        except Exception as e:  # noqa: BLE001
            return jsonify({"ok": False, "error": str(e)}), 500

    @app.route("/api/api-providers/<provider_id>/run", methods=["POST"])
    def run_api_provider(provider_id: str):
        data = request.get_json(silent=True) or {}
        try:
            res = api_mgr.run_prompt(
                provider_id=provider_id,
                prompt=data.get("prompt", ""),
                project_id=data.get("project_id", ""),
                include_briefing=bool(data.get("include_briefing", True)),
                save_context_key=data.get("save_context_key", ""),
                save_artifact_name=data.get("save_artifact_name", ""),
            )
            if data.get("project_id") and (res.get("saved_context") or res.get("saved_artifact")):
                auto_sync(store, data["project_id"])
            return jsonify(res)
        except KeyError as e:
            return jsonify({"error": str(e)}), 404
        except (ValueError, RuntimeError) as e:
            return jsonify({"error": str(e)}), 400
        except Exception as e:  # noqa: BLE001
            return jsonify({"error": str(e)}), 500

    return app
