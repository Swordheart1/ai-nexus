"""AI Nexus - 审计流水、旧值回滚与 MCP 协作宪章强校验测试"""
import asyncio
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from nexus.server import create_app
from nexus.store import NexusStore

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))


class TestAuditAndRules(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.ws = self.tmp / "ws"
        self.ws.mkdir()
        self.data_dir = str(self.tmp / "data")
        self.store = NexusStore(self.data_dir)
        self.app = create_app(self.data_dir)
        self.client = self.app.test_client()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_audit_before_after_and_rollback(self):
        r = self.client.post("/api/projects", json={"name": "审计测试", "workspace_path": str(self.ws)})
        pid = r.get_json()["project"]["id"]

        # 1. 创建上下文，然后覆盖写入 -> 审计保存旧值，且可一键恢复
        self.client.post(f"/api/projects/{pid}/contexts", json={
            "key": "schema", "value": "v1_correct_table", "source_platform": "cursor"
        })
        self.client.post(f"/api/projects/{pid}/contexts", json={
            "key": "schema", "value": "v2_accidental_overwrite", "source_platform": "codex"
        })

        logs_resp = self.client.get(f"/api/projects/{pid}/logs").get_json()
        upd_events = [e for e in logs_resp["audit_logs"] if e["action"] == "context.update"]
        self.assertEqual(len(upd_events), 1)
        self.assertEqual(upd_events[0]["before"]["value"], "v1_correct_table")
        self.assertEqual(upd_events[0]["after"]["value"], "v2_accidental_overwrite")

        # 一键回滚
        rb = self.client.post(f"/api/projects/{pid}/logs/{upd_events[0]['id']}/restore")
        self.assertEqual(rb.status_code, 200)
        self.assertEqual(self.store.get_context(pid, "schema")["value"], "v1_correct_table")

        # 2. 误删任务后一键恢复
        tr = self.client.post(f"/api/projects/{pid}/tasks", json={
            "title": "关键步骤", "assigned_platform": "cursor"
        })
        tid = tr.get_json()["task"]["id"]
        self.client.delete(f"/api/projects/{pid}/tasks/{tid}")
        self.assertIsNone(self.store.get_task(pid, tid))

        del_ev = [e for e in self.client.get(f"/api/projects/{pid}/logs").get_json()["audit_logs"]
                  if e["action"] == "task.delete"][0]
        self.assertEqual(self.client.post(f"/api/projects/{pid}/logs/{del_ev['id']}/restore").status_code, 200)
        self.assertEqual(self.store.get_task(pid, tid)["title"], "关键步骤")

        # 3. 工作日志自动写入共享区
        tag = pid[:8]
        wl_file = self.ws / ".nexus" / f"ai-worklog-{tag}.md"
        self.assertTrue(wl_file.exists())
        wl_text = wl_file.read_text(encoding="utf-8")
        self.assertIn("回滚恢复", wl_text)

    def test_mcp_charter_rules_and_call_ledger(self):
        proj = self.store.create_project("规矩测试", workspace_path=str(self.ws))
        pid = proj["id"]
        task = self.store.create_task(pid, "步骤1", assigned_platform="cursor")
        tid = task["id"]

        async def _exercise_mcp():
            params = StdioServerParameters(
                command=sys.executable,
                args=[os.path.join(ROOT, "run.py"), "--mcp", "--data-dir", self.data_dir],
            )
            async with stdio_client(params) as (r, w):
                async with ClientSession(r, w) as s:
                    await s.initialize()
                    # 规矩1：匿名写上下文被拦截
                    r1 = await s.call_tool("nexus_save_context", {
                        "project_id": pid, "key": "k1", "value": "v1"
                    })
                    self.assertIn("协作宪章拦截", r1.content[0].text)

                    # 实名写上下文通过
                    r2 = await s.call_tool("nexus_save_context", {
                        "project_id": pid, "key": "k1", "value": "v1", "source_platform": "cursor"
                    })
                    self.assertIn('"key": "k1"', r2.content[0].text)

                    # 规矩2：无验证证据标为 done 被拦截
                    r3 = await s.call_tool("nexus_update_task", {
                        "project_id": pid, "task_id": tid, "status": "done", "actor_platform": "cursor"
                    })
                    self.assertIn("禁止无证据完工", r3.content[0].text)

                    # 附带改动文件与实测命令后标为 done 通过
                    r4 = await s.call_tool("nexus_update_task", {
                        "project_id": pid,
                        "task_id": tid,
                        "status": "done",
                        "notes": "新建 README.md 与 schema.sql；执行 pytest -q 4 passed",
                        "actor_platform": "cursor",
                    })
                    self.assertIn('"status": "done"', r4.content[0].text)

        asyncio.run(_exercise_mcp())

        # 核对 mcp_calls.jsonl 完整记录了 2 次通过 + 2 次违规拦截
        calls = self.store.logger.list_mcp_calls(project_id=pid)
        self.assertEqual(len(calls), 4)
        failed = [c for c in calls if not c["ok"]]
        self.assertEqual(len(failed), 2)
        self.assertEqual(self.store.get_task(pid, tid)["status"], "done")


if __name__ == "__main__":
    unittest.main()
