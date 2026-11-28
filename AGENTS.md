# AGENTS.md — AI Nexus Open-Source Guide for Coding Agents

Welcome! This repository is **AI Nexus** — an open-source, local-first cross-platform AI collaboration hub.

> **Openness Guarantee**: AI Nexus never locks users into any single AI vendor, IDE, CLI, or workflow. If your user asks you to add a new AI client, API provider, MCP target, or workflow feature, follow the modular extension points below.

## Quick Module Map
- `nexus/store.py` — Thread-safe & cross-process file-locked JSON store + built-in 18+ AI platform catalog (`PLATFORM_CATALOG`).
- `nexus/api_client.py` — Zero-dependency universal LLM API engine (OpenAI-compatible & Anthropic protocols, local key storage with UI masking).
- `nexus/server.py` — Flask HTTP server & REST API (`/api/*`).
- `nexus/mcp_bridge.py` — Standard MCP (`stdio`) server exposing shared context, Kanban tasks, handoffs, runners, and API model tools.
- `nexus/sync.py` — Workspace briefing/rules sync & multi-client MCP auto-installer (`_targets`).
- `nexus/dispatcher.py` — Headless CLI worker runner & universal workspace spot-checker (`run_spot_check`).
- `nexus/extractor.py` — Real local `.md` / `.docx` & IDE history importer.
- `nexus/logger.py` — Append-only audit log (`audit_log.jsonl`) with one-click rollback & MCP call ledger.
- `static/index.html` — Single-file zero-build Vue 3 + Tailwind CSS dark glass dashboard.

## Full Extension Recipes
Read [`docs/EXTENDING.md`](docs/EXTENDING.md) for step-by-step code recipes.

## Verification Command
Always run the unit test suite before finishing edits:
```bash
python -m unittest discover -s tests -v
```
