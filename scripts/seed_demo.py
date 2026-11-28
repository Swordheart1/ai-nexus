"""向一个正在运行的 AI Nexus 写入「干净的演示项目」数据（不含任何个人信息），用于录屏/截图。

用法:
  python run.py --no-browser --port 9801 --data-dir ../ai-nexus-demo-data
  python scripts/seed_demo.py --base http://127.0.0.1:9801
"""
import argparse
import json
import sys
import urllib.request


def call(base, method, path, body=None):
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    req = urllib.request.Request(base + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode("utf-8"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:9801")
    a = ap.parse_args()
    base = a.base.rstrip("/")

    existing = call(base, "GET", "/api/projects").get("projects", [])
    if any(p["name"].startswith("智能待办") for p in existing):
        print("演示项目已存在，跳过")
        return

    pid = call(base, "POST", "/api/projects", {
        "name": "智能待办 App · 演示项目",
        "description": "一款面向个人的待办清单应用：支持语音录入、智能分组与跨设备同步。多个 AI 协同完成需求、开发、审查与文案。",
        "auto_extract": False,
    })["project"]["id"]

    contexts = [
        ("tech_stack", "前端 Vue 3 + Tailwind；后端 FastAPI + SQLite；同步走 WebSocket；统一 UTF-8。", "antigravity"),
        ("api_contract", "GET /api/todos 列表；POST /api/todos 新建；PATCH /api/todos/{id} 更新状态；DELETE /api/todos/{id} 删除。", "cursor"),
        ("db_schema", "todos(id, title, done, group_id, due_at, updated_at)；groups(id, name, color)。", "codex"),
        ("decision_sync", "冲突策略：以 updated_at 较新者为准；离线编辑在恢复联网后合并，不覆盖云端更新。", "claude"),
        ("competitor_notes", "竞品共同短板：语音录入准确率低、跨设备同步偶发丢数据；我们的差异化在于智能分组与可靠同步。", "moonshot"),
    ]
    for k, v, who in contexts:
        call(base, "POST", f"/api/projects/{pid}/contexts", {"key": k, "value": v, "source_platform": who})

    tasks = [
        ("梳理需求与整体架构", "拆解功能边界，确定技术栈与模块划分", "antigravity", "high", "done", "已输出架构说明并写入共享上下文 tech_stack，评审通过"),
        ("调研竞品与长文档", "阅读竞品文档与用户反馈，提炼差异化", "moonshot", "medium", "done", "已完成竞品对比并存入 competitor_notes，共 12 条要点"),
        ("实现前端列表与分组页", "待办列表、分组筛选、拖拽排序", "cursor", "high", "done", "已完成列表页与分组筛选，本地联调通过"),
        ("代码审查与边界测试", "审查同步模块，补充离线与并发边界用例", "codex", "high", "in_progress", ""),
        ("重构同步冲突合并逻辑", "按 decision_sync 重写合并策略并补测试", "claude", "urgent", "pending", ""),
        ("润色上线文案与商店描述", "中文文案润色，输出三个版本", "doubao", "low", "pending", ""),
        ("整理本周进展与周报", "汇总各端产出，生成周报草稿", "workbuddy", "medium", "pending", ""),
    ]
    for title, desc, who, pri, status, notes in tasks:
        t = call(base, "POST", f"/api/projects/{pid}/tasks", {
            "title": title, "description": desc, "assigned_platform": who, "priority": pri})["task"]
        if status != "pending":
            call(base, "PUT", f"/api/projects/{pid}/tasks/{t['id']}", {"status": status, "notes": notes})

    h = call(base, "POST", f"/api/projects/{pid}/handoffs", {
        "from_platform": "moonshot", "to_platform": "cursor",
        "task_description": "基于竞品调研结论，实现智能分组的交互原型",
        "context_keys": ["competitor_notes", "api_contract"],
    })
    print("演示项目已创建:", pid, "| handoff:", h.get("handoff", {}).get("id", "?"))


if __name__ == "__main__":
    sys.exit(main())
