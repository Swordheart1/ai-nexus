# AI Nexus - AI Assistant Guidance (CLAUDE.md)

You are working inside **AI Nexus**, an open-source, local-first cross-platform AI collaboration hub.

## Core Design Principles
1. **Open & Never Locked-In**: Never hardcode a single AI vendor, personal filesystem path, or private project name into the codebase. All platforms are dynamically configurable via `PLATFORM_CATALOG`, REST API, Web UI, and MCP tools.
2. **Local-First & Zero-Build Frontend**: Backend is lightweight Python (`Flask` + `mcp` SDK + cross-process file-locked JSON store). Frontend is a single-file Vue 3 + Tailwind CSS app at `static/index.html` (no bundler required).
3. **Privacy by Default**: Never commit `data/`, `.env`, `.nexus/`, or local logs.

## Where to Extend
See `docs/EXTENDING.md` for the full module map and exact extension recipes:
- Add built-in AI platforms: `nexus/store.py` (`PLATFORM_CATALOG`)
- Add MCP auto-install targets: `nexus/sync.py` (`_targets`)
- Add headless CLI runners or spot checks: `nexus/dispatcher.py`
- Add MCP tools: `nexus/mcp_bridge.py`
- Verify changes: run `python -m unittest discover -s tests -v`
