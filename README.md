# AISkills

Personal Codex skills managed as a single repository.

## Quick skill picker

This repository contains 23 Codex skill packages; the five Unreal Engine skills
exist in a UE 5.8 and a UE 5.9 version, and the seven short-video skills are
grouped under `skills/short-video/`. You can simply describe the
task in natural language; Codex selects a matching skill when available. For
an explicit request, write `$<skill-name>` in the prompt, for example
`$unreal-engine-mcp inspect the open UE 5.8 editor and report PIE state`.

Choose by intent:

- Plan a product feature or UI flow: `feature-experience` first; use
  `ui-from-design` when an accepted design image already exists.
- Generate/edit images or request native GIF/SVG: [cm-imagegen](skills/cm-imagegen/README.md) (GPT Image 2.6, single-provider Sub2API support; format access depends on the upstream); use `image-generation-director` for
  prompt direction, image-post trends and topics, carousels and static story boards.
- Use [portrait-recipe-studio](skills/portrait-recipe-studio/SKILL.md) when explicitly
  requesting its portrait and clothing prompt recipes.
- Short video for Douyin, Bilibili, YouTube and TikTok lives in
  `skills/short-video/`, one skill per step of the chain:
  [douyin-ai-creator-lab](skills/short-video/douyin-ai-creator-lab/SKILL.md) for
  research, original direction, `pilot_brief`, low-play and account review, Muse
  production and vertical-to-landscape adaptation;
  [short-video-storyboard](skills/short-video/short-video-storyboard/SKILL.md) for
  human-review boards and clean start/end keyframes;
  [ai-video-prompt-director](skills/short-video/ai-video-prompt-director/SKILL.md)
  as the only video-prompt compiler (including still-to-motion and Live Photo);
  and one publisher per platform —
  [douyin-ai-publisher](skills/short-video/douyin-ai-publisher/README.md),
  [bilibili-video-publisher](skills/short-video/bilibili-video-publisher/SKILL.md),
  [youtube-video-publisher](skills/short-video/youtube-video-publisher/SKILL.md) and
  [tiktok-video-publisher](skills/short-video/tiktok-video-publisher/SKILL.md).
  Publishers stop before the final publish click unless the user authorizes that
  specific video; because TikTok's terms restrict automated scripts, the TikTok
  publisher prepares the package and checklist and the user uploads by default.
  See the [短视频技能总览](docs/zh/short-video-overview.md).
- Create WeChat illustrated stories with [wechat-story-publisher](skills/wechat-story-publisher/SKILL.md): recent research, complete stories, compelling titles, coherent images and reload-verified drafts; publish when the current request authorizes it.
- Build characters or VFX assets: combine `fantasy-character-design`,
  `niagara-vfx-artist`, and `vfx-flipbook-generator` as appropriate; hand a
  locked character to `short-video-storyboard` for video boards.
- Work in Unreal Engine: start with `unreal-engine-mcp`; use
  `unreal-material-artist` for materials/shaders, `niagara-vfx-artist` for
  Niagara systems, and `unreal-sequencer` for Level Sequences, cameras and
  cinematics. The five UE skills live in `skills/ue5.8/` and `skills/ue5.9/`
  with the same names; link one set with `install.ps1 -UEVersion`. See the
  [UE 技能总览与安装](docs/zh/ue-skills-overview.md) for the bundle,
  dependencies, shared rules, version switching and setup.
- Deploy or troubleshoot an owned VPS proxy and subscription with
  [vps-proxy-deploy](skills/vps-proxy-deploy/SKILL.md).
- Prepare and publish a specifically authorized Xiaohongshu note, or review
  note performance read-only, with
  [xiaohongshu-content-publisher](skills/xiaohongshu-content-publisher/SKILL.md).
- Prepare and publish a specifically authorized Toutiao image article (body
  images plus independent three-image cover), archive it, or review it
  read-only with [toutiao-content-publisher](skills/toutiao-content-publisher/SKILL.md).

See the [中文技能目录](docs/zh/README.md) for a per-skill purpose, use case,
recommended combination, and copyable example prompt.

## Layout

```text
skills/
  <skill-name>/
    SKILL.md
    agents/
    references/
    scripts/
  short-video/            # category group: short-video research, boards, prompts, publishers
    douyin-ai-creator-lab/
    short-video-storyboard/
    ai-video-prompt-director/
    douyin-ai-publisher/
    bilibili-video-publisher/
    youtube-video-publisher/
    tiktok-video-publisher/
  ue5.8/                  # UE 5.8 bundle: the five UE skills as siblings
    unreal-engine-mcp/
    unreal-material-artist/
    niagara-vfx-artist/
    unreal-sequencer/
    vfx-flipbook-generator/
  ue5.9/                  # UE 5.9 bundle, same skill names
    ...
tools/
  install.ps1
  update.ps1
```

Use one branch for the stable collection, and feature branches for edits or experiments. Do not use long-lived branches as separate skill packages.

## Install On A Machine

Clone this repository, then expose the skills to Codex with junctions:

```powershell
powershell -ExecutionPolicy Bypass -File .\tools\install.ps1
```

By default this links every `skills/<name>/SKILL.md` package, every skill in a
category group such as `skills/short-video/<name>/`, plus the five UE skills
from one `skills/ue<version>/` bundle, into:

```text
$HOME\.codex\skills\<name>
```

The UE bundles share skill names, so only one is linked at a time. Choose it
with `-UEVersion`; without it the script keeps the currently linked version
(first install: 5.8). Restart Codex after switching.

```powershell
powershell -ExecutionPolicy Bypass -File .\tools\install.ps1 -UEVersion 5.9
```

To refresh a machine after pulling updates:

```powershell
powershell -ExecutionPolicy Bypass -File .\tools\update.ps1
```

Restart Codex after adding, removing, or renaming skills so the skill list is refreshed.

## Notes

- Keep generated experiments and local outputs out of Git.
- Promote only durable references, scripts, templates, and docs into a skill directory.
- Skill names stay unique across groups. Inside a group, link siblings with
  `../<skill>/...`; refer to a skill outside the group by name only, because the
  installed links are flat and a cross-group relative path would not resolve.
- `C:\Users\<you>\.codex\skills\<skill-name>` may be a real directory, junction, or symlink; Codex only needs to read the `SKILL.md` through that path.

## 中文说明

仓库里有一组面向中文阅读的技能说明：

- [docs/zh/README.md](docs/zh/README.md)
