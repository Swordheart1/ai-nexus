#!/usr/bin/env python3
"""
AI Nexus - 全功能自动化验证脚本
"""
import sys
import os
import shutil
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from nexus.store import NexusStore
from nexus.server import create_app

class TestNexusSystem(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        self.store = NexusStore(data_dir=self.test_dir)
        self.app = create_app(data_dir=self.test_dir)
        self.client = self.app.test_client()

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_store_lifecycle(self):
        # 1. Projects
        proj = self.store.create_project("电商重构项目", "从单体迁移到微服务架构")
        pid = proj["id"]
        self.assertEqual(proj["name"], "电商重构项目")

        # 2. Contexts
        ctx = self.store.save_context(pid, "tech_stack", "FastAPI + Next.js + PostgreSQL", "moonshot")
        self.assertEqual(ctx["key"], "tech_stack")
        self.assertEqual(len(self.store.list_contexts(pid)), 1)

        # 3. Tasks
        t1 = self.store.create_task(pid, "分析长文档需求", "梳理业务边界", "moonshot", "high")
        t2 = self.store.create_task(pid, "编写认证中心代码", "实现 JWT 颁发与验证", "cursor", "urgent")
        self.assertEqual(len(self.store.list_tasks(pid)), 2)

        # Update task status
        self.store.update_task(pid, t1["id"], status="done", notes="已梳理完成 12 个微服务边界")
        updated_t1 = self.store.get_task(pid, t1["id"])
        self.assertEqual(updated_t1["status"], "done")

        # 4. Handoff & Prompt Generation
        handoff = self.store.create_handoff(
            pid,
            from_platform="moonshot",
            to_platform="cursor",
            task_description="请基于梳理好的服务边界，在 auth-service 中实现 JWT 颁发接口",
            context_keys=["tech_stack"]
        )
        prompt = self.store.generate_handoff_prompt(pid, handoff["id"])
        self.assertIn("电商重构项目", prompt)
        self.assertIn("FastAPI + Next.js + PostgreSQL", prompt)
        self.assertIn("已完成任务: 1", prompt)
        self.assertIn("实现 JWT 颁发接口", prompt)

        # 5. Artifacts
        art = self.store.save_artifact(pid, "schema.sql", "CREATE TABLE users (id SERIAL PRIMARY KEY);", "code", "cursor", t2["id"])
        self.assertEqual(art["name"], "schema.sql")
        self.assertEqual(len(self.store.list_artifacts(pid)), 1)

    def test_rest_api(self):
        # 1. Platform listing
        r = self.client.get('/api/platforms')
        self.assertEqual(r.status_code, 200)
        platforms = r.get_json()["platforms"]
        self.assertGreaterEqual(len(platforms), 5)

        # 2. Project creation via API
        r = self.client.post('/api/projects', json={
            "name": "API测试项目",
            "description": "通过 REST API 创建"
        })
        self.assertEqual(r.status_code, 201)
        pid = r.get_json()["project"]["id"]

        # 3. Context via API
        r = self.client.post(f'/api/projects/{pid}/contexts', json={
            "key": "db_host",
            "value": "localhost:5432",
            "source_platform": "antigravity"
        })
        self.assertEqual(r.status_code, 201)

        # 4. Task via API
        r = self.client.post(f'/api/projects/{pid}/tasks', json={
            "title": "编写单元测试",
            "description": "覆盖率达到80%",
            "assigned_platform": "codex",
            "priority": "medium"
        })
        self.assertEqual(r.status_code, 201)
        tid = r.get_json()["task"]["id"]

        # Update task
        r = self.client.put(f'/api/projects/{pid}/tasks/{tid}', json={
            "status": "in_progress"
        })
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["task"]["status"], "in_progress")

        # 5. Handoff via API
        r = self.client.post(f'/api/projects/{pid}/handoffs', json={
            "from_platform": "antigravity",
            "to_platform": "codex",
            "task_description": "生成测试用例并执行"
        })
        self.assertEqual(r.status_code, 201)
        hid = r.get_json()["handoff"]["id"]

        # Get prompt via API
        r = self.client.get(f'/api/projects/{pid}/handoffs/{hid}/prompt')
        self.assertEqual(r.status_code, 200)
        self.assertIn("prompt", r.get_json())
        self.assertTrue(len(r.get_json()["prompt"]) > 50)

        # 5b. Frontend contract: project detail exposes *_list arrays, handoff returns prompt
        self.assertIn("prompt", self.client.post(f'/api/projects/{pid}/handoffs', json={
            "from_platform": "cursor", "to_platform": "zhipu", "task_description": "x"}).get_json())
        detail = self.client.get(f'/api/projects/{pid}').get_json()["project"]
        for k in ("tasks_list", "contexts_list", "handoffs_list", "artifacts_list"):
            self.assertIsInstance(detail[k], list)
        self.assertEqual(len(detail["tasks_list"]), 1)

        # 5c. Project rename (used by dashboard inline edit)
        r = self.client.post(f'/api/projects/{pid}', json={"name": "改名", "description": "d"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["project"]["name"], "改名")

        # 5d. Regression checks: handoff in_progress, artifact data/note, slash in context key
        r = self.client.put(f'/api/projects/{pid}/handoffs/{hid}', json={"status": "in_progress"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["handoff"]["status"], "in_progress")

        r = self.client.post(f'/api/projects/{pid}/artifacts', json={
            "name": "metrics.json", "content": "{}", "type": "data", "source_platform": "cursor"})
        self.assertEqual(r.status_code, 201)

        r = self.client.post(f'/api/projects/{pid}/contexts', json={
            "key": "api/v1/users", "value": "GET /users", "source_platform": "cursor"})
        self.assertEqual(r.status_code, 201)
        r = self.client.delete(f'/api/projects/{pid}/contexts/api%2Fv1%2Fusers')
        self.assertEqual(r.status_code, 200)

        # 6. Dashboard index.html serving
        r = self.client.get('/')
        self.assertEqual(r.status_code, 200)
        self.assertIn("text/html", r.content_type)

if __name__ == '__main__':
    unittest.main()
