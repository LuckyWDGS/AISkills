# Codex Project Instructions

## Repository Layout

- This repository stores reusable Codex skills.
- Skill packages live under `skills/<skill-name>/`.
- The short-video skills (douyin-ai-creator-lab, short-video-storyboard,
  ai-video-prompt-director and the Douyin, Bilibili, YouTube and TikTok
  publishers) moved to the ClaudeMovie project (`.claude/skills/`) on
  2026-12-08, where video editing also lives. Change them there, and refer to
  them from this repository by name only.
- Each skill intended for Codex discovery must contain `SKILL.md`.
- Local Codex installs should expose skills by junction/symlink from `$CODEX_HOME/skills/<skill-name>` to this repo's `skills/<skill-name>`.
- Do not commit local runtime outputs, caches, API keys, or generated experiments unless they are intentionally promoted to durable assets/references.
