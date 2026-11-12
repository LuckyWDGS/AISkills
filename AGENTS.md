# Codex Project Instructions

## Repository Layout

- This repository stores reusable Codex skills.
- Skill packages live under `skills/<skill-name>/`.
- Each skill intended for Codex discovery must contain `SKILL.md`.
- Local Codex installs should expose skills by junction/symlink from `$CODEX_HOME/skills/<skill-name>` to this repo's `skills/<skill-name>`.
- Do not commit local runtime outputs, caches, API keys, or generated experiments unless they are intentionally promoted to durable assets/references.

## UE 5.9 Development Branch

On branch `ue5.9-mcp`, develop and test the UE skills from this checkout's
`skills/` directories. The existing global skill junctions serve the user's
UE 5.8 installation; leave those junctions and their source checkout intact.
Use the sibling core/material/Niagara/Sequencer/flipbook packages from this
worktree together so their shared imports do not cross into the stable copy.

Read `skills/unreal-engine-mcp/references/ue-5.9-preview-audit.md` before a
5.9 MCP task. Keep local paths, setup evidence and continuation notes in
`.codex/session/`; the current setup is recorded in `HANDOFF.md` there.

Use a new UE 5.9 test project or an explicitly selected copy of a UE 5.8
project. For concurrent editors, reserve port 8000 for the existing setup
and prefer 8001 for the test editor. Before asset writes, use fresh editor
identity and live schema discovery to verify UE 5.9 and the intended absolute
`.uproject` path. Keep this worktree's MCP cache/session state separate with
`UE_MCP_CACHE_DIR`, or use `--no-cache --new-session` for initial discovery.

Treat installed-source findings as candidates until the target editor exposes
the corresponding schema. Record read, write, compile and runtime validation
separately; do not claim UE 5.8 regression coverage from UE 5.9 tests.
