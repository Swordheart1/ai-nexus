"""Tests for AI Platform Ecosystem, MCP Snippets, Universal Spot Checks, and Open-Source Hygiene."""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from nexus.server import create_app
from nexus.store import NexusStore, PLATFORM_CATALOG
from nexus.sync import get_mcp_snippets, install_mcp


class TestPlatformsAndOpenSource(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = create_app(data_dir=self.tmp.name)
        self.client = self.app.test_client()

    def tearDown(self):
        self.tmp.cleanup()

    def test_builtin_catalog_covers_key_platforms(self):
        r = self.client.get("/api/platforms/catalog")
        self.assertEqual(r.status_code, 200)
        data = r.get_json()
        ids = {p["id"] for p in data["catalog"]}
        for expected in (
            "cursor", "antigravity", "codex", "claude",
            "doubao", "workbuddy", "moonshot", "zhipu",
            "windsurf", "trae", "deepseek", "qwen",
        ):
            self.assertIn(expected, ids, f"Missing built-in platform: {expected}")
        self.assertGreaterEqual(len(PLATFORM_CATALOG), 18)

    def test_platform_crud_and_preset_import(self):
        # 1. One-click preset import (windsurf)
        r_pre = self.client.post("/api/platforms/preset/windsurf")
        self.assertEqual(r_pre.status_code, 201)
        self.assertEqual(r_pre.get_json()["platform"]["id"], "windsurf")

        # 2. Custom platform creation
        r_add = self.client.post("/api/platforms", json={
            "id": "my-local-agent",
            "name": "My Local Agent",
            "category": "desktop_app",
            "icon": "🚀",
            "color": "#14B8A6",
            "strength_note": "本地私有自动化助手",
            "capabilities": "离线运行, 文档整理",
            "mcp_support": True,
        })
        self.assertEqual(r_add.status_code, 201)
        plat = r_add.get_json()["platform"]
        self.assertEqual(plat["capabilities"], ["离线运行", "文档整理"])
        self.assertTrue(plat["mcp_support"])

        # 3. Partial update & disable toggle
        r_upd = self.client.put("/api/platforms/my-local-agent", json={
            "enabled": False,
            "strength_note": "已更新定位",
        })
        self.assertEqual(r_upd.status_code, 200)
        self.assertFalse(r_upd.get_json()["platform"]["enabled"])
        self.assertEqual(r_upd.get_json()["platform"]["strength_note"], "已更新定位")

        # 4. Delete custom platform
        r_del = self.client.delete("/api/platforms/my-local-agent")
        self.assertEqual(r_del.status_code, 200)
        r_del2 = self.client.delete("/api/platforms/my-local-agent")
        self.assertEqual(r_del2.status_code, 404)

    def test_legacy_store_enrichment(self):
        legacy_dir = tempfile.TemporaryDirectory()
        try:
            store_file = Path(legacy_dir.name) / "nexus_store.json"
            store_file.write_text(json.dumps({
                "projects": {},
                "platforms": {
                    "cursor": {
                        "id": "cursor",
                        "name": "Cursor",
                        "type": "code_editor",
                        "capabilities": ["代码编辑"],
                        "mcp_support": True,
                        "color": "#00D4AA",
                    }
                }
            }, ensure_ascii=False), encoding="utf-8")
            s = NexusStore(legacy_dir.name)
            plats = {p["id"]: p for p in s.list_platforms()}
            self.assertIn("icon", plats["cursor"])
            self.assertIn("strength_note", plats["cursor"])
            self.assertTrue(plats["cursor"]["enabled"])
        finally:
            legacy_dir.cleanup()

    def test_mcp_snippets_and_six_targets(self):
        r = self.client.get("/api/mcp-snippet")
        self.assertEqual(r.status_code, 200)
        snip = r.get_json()
        self.assertIn("ai-nexus", snip["json"])
        self.assertIn("[mcp_servers.ai-nexus]", snip["toml"])

        fake_home = tempfile.TemporaryDirectory()
        try:
            hp = Path(fake_home.name)
            for sub in (".cursor", ".gemini", ".codex", ".claude", ".codeium/windsurf", ".trae"):
                (hp / sub).mkdir(parents=True, exist_ok=True)
            res = install_mcp(str(ROOT / "run.py"), self.tmp.name, home=fake_home.name, dry_run=True)
            self.assertEqual(
                set(res["targets"].keys()),
                {"cursor", "antigravity", "codex", "claude", "windsurf", "trae"},
            )
            for name, info in res["targets"].items():
                self.assertEqual(info["action"], "add", f"Expected add for {name}, got {info}")
        finally:
            fake_home.cleanup()

    def test_api_provider_crud_and_key_masking(self):
        r0 = self.client.get("/api/api-providers")
        self.assertEqual(r0.status_code, 200)
        self.assertGreaterEqual(len(r0.get_json()["presets"]), 8)

        r1 = self.client.post("/api/api-providers", json={
            "id": "deepseek-api",
            "name": "DeepSeek API",
            "base_url": "https://api.deepseek.com/v1",
            "model": "deepseek-chat",
            "api_key": "sk-1234567890abcdef",
            "protocol": "openai",
        })
        self.assertEqual(r1.status_code, 201)
        prov = r1.get_json()["provider"]
        self.assertTrue(prov["has_key"])
        self.assertEqual(prov["api_key_masked"], "sk-1***cdef")
        self.assertNotIn("api_key", prov)

        # Updating without passing api_key preserves existing key
        r2 = self.client.post("/api/api-providers", json={
            "id": "deepseek-api",
            "name": "DeepSeek R1",
            "base_url": "https://api.deepseek.com/v1",
            "model": "deepseek-reasoner",
            "api_key": "",
        })
        self.assertEqual(r2.status_code, 201)
        self.assertEqual(r2.get_json()["provider"]["api_key_masked"], "sk-1***cdef")

        r3 = self.client.delete("/api/api-providers/deepseek-api")
        self.assertEqual(r3.status_code, 200)

    def test_no_personal_hardcoded_secrets_in_tracked_files(self):
        forbidden = ("HONOR", "球馆", "gongxiangworker", "ggboys", "trinhhuong")
        scan_files = [
            *ROOT.glob("nexus/*.py"),
            *ROOT.glob("config/*"),
            ROOT / "static" / "index.html",
            ROOT / "run.py",
            ROOT / "start.bat",
            ROOT / "start.sh",
            ROOT / "README.md",
            ROOT / "CHANGELOG.md",
            ROOT / "CLAUDE.md",
            ROOT / "AGENTS.md",
            ROOT / "docs" / "EXTENDING.md",
        ]
        for f in scan_files:
            if not f.exists():
                continue
            txt = f.read_text(encoding="utf-8", errors="ignore")
            for bad in forbidden:
                self.assertNotIn(bad, txt, f"Found private string '{bad}' in {f.relative_to(ROOT)}")


if __name__ == "__main__":
    unittest.main()
