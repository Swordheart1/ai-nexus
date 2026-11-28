"""AI Nexus - 平台同步 / MCP 注册 测试 (全部在临时目录，不碰真实配置)"""
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from nexus.server import create_app
from nexus.store import NexusStore
from nexus.sync import START, END, _markers, find_project_by_path, install_mcp, sync_project

RUN_PY = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'run.py'))


class TestSync(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.ws = self.tmp / "myproj"
        self.ws.mkdir()
        self.store = NexusStore(str(self.tmp / "data"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_sync_writes_all_platform_files_and_keeps_user_content(self):
        (self.ws / "AGENTS.md").write_text("# 我自己的规则\n不要用 tab\n", encoding="utf-8")
        p = self.store.create_project("电商", "重构", workspace_path=str(self.ws))
        self.store.save_context(p["id"], "stack", "FastAPI+Vue", "moonshot")

        res = sync_project(self.store, p["id"])
        self.assertEqual(len(res["files"]), 4)
        agents = (self.ws / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("不要用 tab", agents)               # 用户原内容保留
        self.assertIn(p["id"], agents)                     # 平台能看到项目ID
        self.assertIn("FastAPI+Vue", agents)               # 含上下文快照
        self.assertIn("nexus_get_briefing", agents)
        tag = p["id"][:8]
        mdc = (self.ws / ".cursor" / "rules" / f"ai-nexus-{tag}.mdc").read_text(encoding="utf-8")
        self.assertIn("alwaysApply: true", mdc)
        self.assertTrue((self.ws / ".nexus" / f"briefing-{tag}.md").exists())
        self.assertTrue((self.ws / ".nexus" / f"ai-worklog-{tag}.md").exists())

        # 幂等：再次同步不会重复追加区块；新数据会刷新
        self.store.save_context(p["id"], "db", "Postgres", "cursor")
        sync_project(self.store, p["id"])
        agents = (self.ws / "AGENTS.md").read_text(encoding="utf-8")
        s_mark, e_mark = _markers(p["id"])
        self.assertEqual(agents.count(s_mark), 1)
        self.assertEqual(agents.count(e_mark), 1)
        self.assertIn("Postgres", agents)
        self.assertIn("不要用 tab", agents)

    def test_sync_requires_valid_workspace(self):
        p = self.store.create_project("x")
        with self.assertRaises(ValueError):
            sync_project(self.store, p["id"])
        self.store.update_project(p["id"], workspace_path=str(self.tmp / "nope"))
        with self.assertRaises(ValueError):
            sync_project(self.store, p["id"])

    def test_find_project_by_path_deepest_match(self):
        sub = self.ws / "pkg" / "inner"
        sub.mkdir(parents=True)
        a = self.store.create_project("outer", workspace_path=str(self.ws))
        b = self.store.create_project("inner", workspace_path=str(self.ws / "pkg"))
        self.assertEqual(find_project_by_path(self.store, str(sub))["id"], b["id"])
        self.assertEqual(find_project_by_path(self.store, str(self.ws))["id"], a["id"])
        self.assertIsNone(find_project_by_path(self.store, str(self.tmp)))

    def test_api_create_binds_and_auto_syncs(self):
        app = create_app(str(self.tmp / "data"))
        c = app.test_client()
        r = c.post("/api/projects", json={"name": "绑定", "workspace_path": str(self.ws)})
        self.assertEqual(r.status_code, 201)
        pid = r.get_json()["project"]["id"]
        self.assertTrue((self.ws / "AGENTS.md").exists())          # 创建即写入
        c.post(f"/api/projects/{pid}/contexts", json={"key": "k", "value": "NEWVALUE", "source_platform": "cursor"})
        self.assertIn("NEWVALUE", (self.ws / "AGENTS.md").read_text(encoding="utf-8"))  # 变更自动刷新
        bad = c.post("/api/projects", json={"name": "x", "workspace_path": str(self.tmp / "nope")})
        self.assertEqual(bad.status_code, 400)
        self.assertIn("briefing", c.get(f"/api/projects/{pid}/briefing").get_json())
        self.assertIn("app_dir", c.get("/api/info").get_json())

    def test_two_projects_can_share_one_folder(self):
        a = self.store.create_project("项目A", workspace_path=str(self.ws))
        b = self.store.create_project("项目B", workspace_path=str(self.ws))
        self.store.save_context(a["id"], "ka", "A-ONLY-VALUE")
        self.store.save_context(b["id"], "kb", "B-ONLY-VALUE")
        (self.ws / "AGENTS.md").write_text("# 用户自己的规则\n", encoding="utf-8")
        sync_project(self.store, a["id"])
        sync_project(self.store, b["id"])
        sync_project(self.store, a["id"])            # 再同步A，不得吞掉B
        text = (self.ws / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("A-ONLY-VALUE", text)
        self.assertIn("B-ONLY-VALUE", text)
        self.assertIn("用户自己的规则", text)
        self.assertEqual(text.count(_markers(a["id"])[0]), 1)
        self.assertEqual(text.count(_markers(b["id"])[0]), 1)
        self.assertEqual(len(list((self.ws / ".cursor" / "rules").glob("ai-nexus-*.mdc"))), 2)

        # 删除项目B后，B的区块和文件被清理，A与用户内容保持完整
        app = create_app(str(self.tmp / "data"))
        c = app.test_client()
        self.assertEqual(c.delete(f"/api/projects/{b['id']}").status_code, 200)
        text_after = (self.ws / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("A-ONLY-VALUE", text_after)
        self.assertNotIn("B-ONLY-VALUE", text_after)
        self.assertIn("用户自己的规则", text_after)
        self.assertFalse((self.ws / ".cursor" / "rules" / f"ai-nexus-{b['id'][:8]}.mdc").exists())
        self.assertFalse((self.ws / ".nexus" / f"briefing-{b['id'][:8]}.md").exists())
        self.assertTrue((self.ws / ".cursor" / "rules" / f"ai-nexus-{a['id'][:8]}.mdc").exists())

    def test_cursor_rule_stays_lightweight_and_briefing_stays_full(self):
        long_table = "表头|" * 400
        p = self.store.create_project("长文档", workspace_path=str(self.ws))
        self.store.save_context(p["id"], "big", long_table, "cursor")
        sync_project(self.store, p["id"])
        tag = p["id"][:8]
        mdc = (self.ws / ".cursor" / "rules" / f"ai-nexus-{tag}.mdc").read_text(encoding="utf-8")
        brief = (self.ws / ".nexus" / f"briefing-{tag}.md").read_text(encoding="utf-8")
        self.assertLess(len(mdc), 800)
        self.assertIn(long_table, brief)

    def test_two_store_instances_share_state(self):
        other = NexusStore(str(self.tmp / "data"))
        p = self.store.create_project("shared")
        self.assertIn("shared", [x["name"] for x in other.list_projects()])


class TestInstallMcp(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        for d in (".cursor", ".gemini/config", ".codex"):
            (self.home / d).mkdir(parents=True)
        self.data = self.home / "data"

    def tearDown(self):
        shutil.rmtree(self.home, ignore_errors=True)

    def run_install(self, dry):
        return install_mcp(RUN_PY, str(self.data), home=str(self.home), dry_run=dry, python_exe="PY")

    def test_dry_run_writes_nothing(self):
        (self.home / ".codex" / "config.toml").write_text("model = 'x'\n", encoding="utf-8")
        res = self.run_install(True)
        self.assertEqual(res["targets"]["codex"]["action"], "add")
        self.assertEqual((self.home / ".codex" / "config.toml").read_text(encoding="utf-8"), "model = 'x'\n")
        self.assertFalse((self.home / ".cursor" / "mcp.json").exists())

    def test_apply_merges_and_backs_up(self):
        cur = self.home / ".cursor" / "mcp.json"
        cur.write_text(json.dumps({"mcpServers": {"other": {"command": "x"}}}), encoding="utf-8")
        (self.home / ".gemini" / "config" / "mcp_config.json").write_text("", encoding="utf-8")  # 空文件
        codex = self.home / ".codex" / "config.toml"
        codex.write_text("model = 'gpt'\n\n[projects.'C:\\a']\ntrust = 'x'\n", encoding="utf-8")

        res = self.run_install(False)
        cfg = json.loads(cur.read_text(encoding="utf-8"))
        self.assertIn("other", cfg["mcpServers"])                 # 原有服务保留
        self.assertEqual(cfg["mcpServers"]["ai-nexus"]["command"], "PY")
        self.assertTrue(res["targets"]["cursor"]["backup"])
        ag = json.loads((self.home / ".gemini" / "config" / "mcp_config.json").read_text(encoding="utf-8"))
        self.assertIn("ai-nexus", ag["mcpServers"])
        t = codex.read_text(encoding="utf-8")
        self.assertIn("model = 'gpt'", t)
        self.assertIn("[projects.'C:\\a']", t)
        self.assertIn("[mcp_servers.ai-nexus]", t)

        # 幂等
        self.assertEqual(self.run_install(False)["targets"]["codex"]["action"], "unchanged")
        self.assertEqual(codex.read_text(encoding="utf-8").count("[mcp_servers.ai-nexus]"), 1)

    def test_invalid_json_is_not_clobbered(self):
        cur = self.home / ".cursor" / "mcp.json"
        cur.write_text("{ not json", encoding="utf-8")
        res = self.run_install(False)
        self.assertEqual(res["targets"]["cursor"]["action"], "error")
        self.assertEqual(cur.read_text(encoding="utf-8"), "{ not json")

    def test_absent_platform_skipped(self):
        shutil.rmtree(self.home / ".cursor")
        self.assertEqual(self.run_install(True)["targets"]["cursor"]["action"], "skip")


if __name__ == "__main__":
    unittest.main()
