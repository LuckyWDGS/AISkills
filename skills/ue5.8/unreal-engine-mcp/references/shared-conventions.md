# Shared conventions for the UE 5.8 skills

`unreal-engine-mcp`, `unreal-sequencer`, `unreal-material-artist`,
`niagara-vfx-artist` and `vfx-flipbook-generator` follow these rules. Each skill
adds only its domain-specific details.

## Contents

- [Engine version and tool status](#engine-version-and-tool-status)
- [Requirements](#requirements)
- [Editor connection](#editor-connection)
- [Execution boundaries](#execution-boundaries)
- [Evidence and logs](#evidence-and-logs)
- [Chinese module annotations](#chinese-module-annotations)
- [Documentation conventions](#documentation-conventions)

## Engine version and tool status

This bundle (`skills/ue5.8/`) targets **UE 5.8 only** and was verified on UE
5.8.4. The live schema always wins over a name written here. The shared client
refuses an editor of another engine line before it sends a request. For a UE
5.9 editor the user links `skills/ue5.9/` with
`tools/install.ps1 -UEVersion 5.9`; never switch the linked bundle yourself and
never mix files from the two bundles.

Every script and tool in these skills is either `local` (runs without an
editor: planning, image QA, packing, manifests, reports) or `5.8`
(editor-connected through the UE 5.8 toolsets). Each skill lists its tools
with this label.

## Requirements

- Python 3.10 or newer. `unreal-engine-mcp` uses only the standard library; the
  Sequencer, material, Niagara and flipbook skills also need Pillow
  (`pip install -r <skill>/requirements.txt`). Flipbook extraction needs FFmpeg
  (installed, or the `imageio-ffmpeg` package). Entry modules stop with a clear
  message on older interpreters.
- `python skills/ue5.8/unreal-engine-mcp/scripts/run_offline_tests.py` runs all five
  offline suites with non-loopback networking blocked; CI runs it on Ubuntu and
  Windows with Python 3.10 and 3.12.
- A UE 5.8 editor with Epic's `ModelContextProtocol` plugin; Python Remote
  Execution enabled in the target project for MCP-gap operations.

## Editor connection

- Work through background connections only. Do not focus, move, minimize,
  maximize or resize UE windows, send console keystrokes, or drive the editor
  UI unless the user explicitly asks for that UI operation. Never fall back to
  UI automation after a failure.
- Route each operation through Epic's built-in MCP first; for a verified MCP
  gap use stock `unreal.*` APIs over
  [Epic Python Remote Execution](official-python-remote.md) for that one
  operation. Record the engine build, missing operation, inspected live tools,
  chosen public API and readback; return to MCP for the next covered operation.
  See [SKILL.md](../SKILL.md#transport-routing).
- Official API provenance and background operation are separate checks. MCP
  `open_sequence`, `OpenEditorForAsset`, camera/curve editors and legacy capture
  can activate UI. Do not use them as a background workaround. A helper's
  `--allow-editor-ui` flag is for a user-requested UI workflow only; never add
  it automatically after a refusal. Prefer explicit-asset/sequence MCP tools.
- Do not add a custom bridge or C++ plugin to fill an ordinary capability gap.
  Existing project extensions may remain; a new extension is a separate,
  explicitly requested implementation choice, not a prerequisite for delivery.
- Use the [developer workflow](developer-workflow.md) for scoped edits and
  acceptance, and [debugging and source navigation](debugging-and-source-navigation.md)
  to trace bindings, implementations and failure causes.

## Preflight for a session

Three facts decide how a task runs; read them once, before the first write, and
say what you found: `python scripts/builtin_mcp.py preflight` prints them
(read-only). None of them is a reason to change a setting without the user's
consent.

- **Is the MCP server up?** The plugin can be enabled while `bAutoStartServer`
  is false (its default): the editor then registers every toolset and listens on
  nothing. `builtin_mcp.py status` fails with "Nothing is listening". The user
  starts it without a restart by typing `ModelContextProtocol.StartServer` in
  the editor's Cmd box, or makes it permanent with `bAutoStartServer=True` under
  `[/Script/ModelContextProtocolEngine.ModelContextProtocolSettings]` in
  `Saved/Config/WindowsEditor/EditorPerProjectUserSettings.ini` (written while
  the editor is closed; the editor rewrites that file on exit). Do not type into
  the user's console yourself.
- **Is Python Remote Execution on?** `python_remote.py nodes` returns `[]` when
  it is not. Then only MCP is available: Blueprint comment frames cannot be read
  or written, `blueprint_lint.py` reports `annotations_unchecked`, and
  `sequence_inspect.py` reports `metadata_unavailable`. Say so at the start
  instead of discovering it at the final lint. Enabling it is a saved project
  setting ([Epic Python Remote Execution](official-python-remote.md)).
- **Is the editor throttled in the background?** `bThrottleCPUWhenNotForeground`
  makes every call take ~0.33 s instead of ~0.02 s
  ([call cost](builtin-mcp.md#schema-cache-and-call-cost)). Changing it through
  `ConfigSettingsToolset` is written to the user's global editor settings at
  once and survives a crash; every `SetSectionProperties` call is a saved
  change.

Epic ships its own agent skills inside the editor.
`AgentSkillToolset.ListSkills` / `GetSkills` return them (Blueprint basics,
material basics, eight Niagara skills, several PCG skills on UE 5.8.4; none for
Sequencer). Read the one for the domain before a first task there and prefer it
where it disagrees with an older note here; it assumes an English editor.

Also note the editor language. In a non-English editor the Blueprint node
catalog is localized, which disables Epic's graph DSL
([Blueprint programming](blueprint-programming-mcp.md#the-graph-dsl-needs-an-english-editor)).

## Naming, layout and test assets

- Match the project's existing naming and folder layout; look before creating.
  Without a project convention use the usual prefixes (`BP_`, `WBP_`, `M_`,
  `MI_`, `T_`, `NS_`, `LS_`, `AS_`, `DA_`, `DT_`) and a folder per feature or
  per sequence
  ([cinematic layout](../../unreal-sequencer/references/cinematic-delivery-standards.md#2-naming-and-layout)).
  ASCII asset names; Chinese belongs in display names, categories and comments.
- Tests and experiments get the same care as deliverables: one temporary root
  (`/Game/_Temp_<Purpose>/`) that repeats the production layout beneath it, with
  production style names. Never scatter test assets through real folders.
- Record a baseline before the first write (asset list and folder list under
  `/Game`, current level and its dirty state, actor count, open asset editors)
  and keep it in the session directory.
- **Anything that can crash the editor runs in a disposable project**, never in
  the user's: opening or evaluating a sequence with experimental tracks, new
  property paths, untested spawnables. A blank `.uproject` with the needed
  toolset plugins, started with
  `-ModelContextProtocolStartServer -ModelContextProtocolPort=8001` and reached
  through `UNREAL_MCP_URL`, is enough. Build and read in the user's project;
  experiment elsewhere.
- The editor autosaves unsaved assets to `Saved/Autosaves/Game/...` and lists
  them in `Saved/Autosaves/PackageRestoreData.json`. Cleanup includes those
  copies and entries (with the editor closed), or the next launch offers to
  restore deleted test assets.
- Do not save test assets unless the task needs them on disk. Delete assets
  first (a master before the sequences it plays), then the temporary root, then
  compare with the baseline in the editor and on disk. Report every other change
  made to the project: config edits, restarts, temporarily changed preferences,
  files the editor rewrote.

## Execution boundaries

- Resolve the expected project before writes (`--project`, `--expect-project`
  or `UE_MCP_PROJECT` as supported by the command). Read back the endpoint's
  project, target asset and required schemas. A successful MCP connection alone
  does not identify the intended editor. Use the full `.uproject` path for
  same-named checkouts; a saved session identity is not current process evidence.
- A query-shaped name does not guarantee no side effects. Blueprint node-type
  discovery can create temporary nodes, and MVVM widget binding/model listings
  can create a missing View. Use the domain's verified reads for an audit; see
  the [official capability map](official-capability-map.md).
- Structural edits require a confirmed idle editor; an unknown PIE/Simulate
  state refuses writes. Preserve a user's running session. Runtime verification
  owns and stops only the bounded session it started.
- Inspect first, state the affected graph/module/track, and edit that scope.
  Use a candidate for a destructive rebuild. A duplicate must be saved and
  verified before it counts as a durable backup; transactions are not backups.
- A write timeout has unknown completion. Inspect the affected objects/links
  before deciding whether to repair or retry. Preserve confirmed partial work
  and report it; do not replay a whole batch or hide dirty packages.
- Verify semantics as well as shape. Blueprint variable owner, Target and local
  scope must be proven before replacing a Getter or SET output. Layout-only
  edits must leave node types, defaults and connections unchanged. A lint
  warning alone never authorizes a logic rewrite.

## Evidence and logs

- Verify behavior with state and logs: read runtime values (ObjectTools, audits,
  sampled positions/velocities) and log lines, and report the numbers. Gameplay
  Blueprints carry a log path from the start
  ([Blueprint delivery standards](blueprint-delivery-standards.md#3-logging-is-part-of-the-implementation)).
- Capture a screenshot only to answer a named visual question, look at it, and
  report the answer. Material and VFX look reviews are visual questions; a logic
  change is not. Never capture the graph editor or an unrelated editor view as
  evidence, and do not retry a failing capture route in a loop.
- **Capturing a PIE frame.** A minimized editor (observed on UE 5.8.4,
  2026-11-29) does not render an in-viewport PIE session, and none of the usual
  capture tools return it:
  - SlateInspector `Snapshot` returns an empty string, and `Screenshot` returns
    empty data;
  - `CaptureEditorImage` reports that it failed to capture any editor window;
  - `CaptureViewport` (it needs `captureTransform` and a complete `annotations`
    object; zeros turn the overlay off) renders the editor world, so PIE-only
    content such as world-space widgets is missing.

  `StartPIE` with `playMode: PlayMode_InEditorFloating` (`PlayMode_InNewWindow`
  is not a valid value) opens a preview window that does render. Screenshot that
  window by the ref whose title holds `预览` / `Preview`. It pops up on the
  user's desktop, so keep these runs few and say so. To catch a moment, poll
  only the one log pattern that announces it, because querying every pattern
  made each capture land about a second late.
- **Background throttling changes runtime tests.** It also slows PIE itself, to
  about 3 fps (0.333 s frames). Frame-dependent logic behaves differently than
  at full rate: a linear `dt·speed` interpolation snaps in one frame. Log the
  frame interval with each sample and judge timings with that tolerance; leave
  the setting to the user.
- Debug drawing and on-screen prints are development aids; retain them when
  the user explicitly requests a debug/demo module.
- Keep compile, structural readback, sampled editor evaluation and runtime
  acceptance separate. Empty checks mean collected data, not a pass. Use the
  domain's runtime-acceptance reference only for cases relevant to the change;
  adding a case to a skill does not mean it was run in UE.

### Runtime result record

Record evidence in the project's ignored session directory. One row per case:
`case_id`, `module_id`, asset/graph and map, UE version/CL, network role (or
standalone), trigger, expected result and tolerance, observed values/timestamps,
evidence paths/log window, `pass|fail|not_run|blocked`, and cleanup performed.
Use game time for gameplay timers and state the time dilation; record the
sampling interval and tolerance instead of claiming sub-frame precision.
`blocked` names the unavailable operation; `not_run` means no runtime test was
attempted. Screenshots answer visual questions but do not establish event counts,
timer expiry, state restoration or object destruction.

## Chinese module annotations

- New or modified modules get Chinese comment frames or descriptions, a stable
  searchable module ID, and Chinese notes on non-obvious nodes, timing and
  conditions, using the domain's own metadata: Blueprint comment frames,
  material comment frames plus parameter groups/descriptions, Niagara
  emitter/module display descriptions.
- Preserve existing parameter identifiers, namespaces and bindings; textual
  labels never require runtime Gameplay Tags.
- Read-only audits and local-only work (for example atlas generation) never
  insert annotations into untouched assets.
- Blueprint functions get a Chinese function frame (purpose, inputs, outputs,
  side effects, caller); variables get Chinese category paths. Hover
  descriptions and function categories use official metadata writes when
  discovered. Where unavailable, use comment frames plus a description table
  keyed by asset/graph/module ID as the complete default delivery. The bundled
  MCPBlueprintMetadata plugin is an optional project extension for explicitly
  requested hover metadata; do not install or require it automatically.
- Details and naming:
  [Chinese module annotations](blueprint-programming-mcp.md#chinese-module-annotations)
  and
  [Blueprint delivery standards](blueprint-delivery-standards.md#5-chinese-explanations-for-functions-variables-and-modules).

## Documentation conventions

These rules keep the five skills consistent. `tools/ue_docs_lint.py` checks the
mechanical ones.

- **Language.** `SKILL.md`, tool documentation and rules are written in
  English. Verification records are written in Chinese under a final
  `## 验证记录` heading. A reference file uses one language for its prose.
- **Rules and records are separate.** A reference states rules and known
  limits first, in the present tense. Dated observations, measured numbers and
  the list of what was not run go under `## 验证记录`.
- **Contents.** A reference longer than 150 lines starts with a `## Contents`
  list.
- **Line width.** Prose wraps at 80 columns (CJK characters count as two).
  Tables, code blocks, headings and link targets are exempt.
- **Descriptions.** A skill's `description` says what the skill does and then
  when to use it ("Use when ..."), names the trigger words a user would type,
  and does not name an assistant.
- **One home per fact.** `SKILL.md` routes to references and does not repeat
  them. Tool commands live in the skill's tool reference.
