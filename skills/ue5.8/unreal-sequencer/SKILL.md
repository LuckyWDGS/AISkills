---
name: unreal-sequencer
description: Build, inspect and verify Unreal Engine 5.8 Level Sequences through Epic's built-in Sequencer MCP toolsets, with preview frame capture. Use when the user wants a cinematic, cutscene, intro or outro, trailer shot, camera fly-through or in-game sequence - camera shots and moves, camera cuts, look-at framing, focal length, focus and aperture animation, actor transform and skeletal animation tracks, fades, event tracks, master sequences with shot subsequences and Control Rig keys - or how the game plays it (Level Sequence Actor and player settings, auto play, loops, play rate, input and HUD locks, Keep/Restore State, clock source, Blueprint triggers and OnFinished), or wants an existing sequence reviewed or fixed. Requires the sibling unreal-engine-mcp skill.
---

# Unreal Sequencer (UE 5.8)

> **Scope.** This skill targets UE 5.8 only (verified on UE 5.8.4). Read the
> live schema before each first call. For a UE 5.9 editor the user links
> `skills/ue5.9/` instead; the client refuses an editor of another engine line.

Drive Sequencer in a running UE 5.8 editor through Epic's official MCP toolsets
(`SequencerTools` 140 tools, `SequencerKeyframingTools`,
`SequencerControlRigTools`, `SequencerOutlinerTools`, conditions, custom
bindings, FBX import/export) via the shared client in
`unreal-engine-mcp/scripts/ue_mcp`.
Read [shared conventions](../unreal-engine-mcp/references/shared-conventions.md)
for the editor session, project guard and evidence rules; they apply here too.

Background operation is the default, and the builder and the inspector work that
way: no timeline is opened, focused or evaluated. A background build covers the
sequence, spawnable cine cameras (transform keys and one static lens each),
characters and props that exist only in the sequence (skeletal or static mesh,
transform keys, an animation section), camera cuts, audio, fades and a master's
shot sections. Level-actor bindings, animated lens values, sampling and the
legacy render act on the timeline open in Sequencer; those helpers refuse to run
without `--allow-editor-ui`, which is only for a UI workflow the user asked for,
never an automatic fallback. Run `pip install -r requirements.txt` for
Pillow-based render evidence checks.

## Workflow

1. **Shot brief first.** Before touching the editor, write the brief from
   [cinematic delivery standards](references/cinematic-delivery-standards.md):
   purpose, length, beats, shot list (camera, framing, lens, move, duration),
   subjects by actor label, and how the sequence is triggered in game. Show it
   to the user for anything longer than one shot.
2. **Lay it out to the standard.** One folder per sequence, one Level Sequence
   per shot, a master that only plays the shots; names and paths follow
   [naming and layout](references/cinematic-delivery-standards.md#2-naming-and-layout).
3. **Write a shot plan** per shot and one for the master
   ([shot plan format](references/shot-plan.md)) and validate offline:
   `python scripts/sequence_plan_apply.py plan.json`. Fix every error; read
   every warning. The master plan also says how the game plays it
   ([playback control](references/playback-control.md)): `playback` (clock,
   evaluation, every section's "When Finished") and `player` (a
   `BP_<SeqCode>_<Name>_Player` LevelSequenceActor Blueprint with auto play,
   loops, rate, input/HUD locks and the finish override), all written and read
   back in the background.
4. **Check the editor's pace.** An unfocused editor with "Use Less CPU when in
   Background" on answers one tool call per ~0.33 s; off, ~0.02 s. The builder
   reports this as a `hint`. With the user's consent add `--unthrottle`: it
   turns the preference off for the build and back on afterwards. The preference
   is global and written to the user's settings file at once; a crashed or
   killed run is undone by the next run. Measured on the same plan: 35 s
   throttled, 4.7 s unthrottled.
5. **Build** in the background, shots first, then the master:
   `python scripts/sequence_plan_apply.py plan.json --execute --project <Project> --out <session>`.
   Prefer a new candidate path. Replacing an existing asset requires
   `--replace --backup-path /Game/.../LS_Backup --save`; it duplicates, saves
   and verifies the backup before rebuilding. A similar shot is cheaper as
   `AssetTools.duplicate` of a built one plus key edits. A plan with `actors[]`
   or animated lens values is refused before any write; build that part with
   `--allow-editor-ui` only when the user asked for the Sequencer UI workflow.
6. **Look before asking for the UI.**
   `python scripts/sequence_preview.py --apply-report <session>/apply-report.json --project <Project> --out <session>/preview`
   captures the level from each camera's first and last key pose without opening
   Sequencer or moving the user's viewport. It answers "is the camera pointed at
   the set, is something in the way"; it uses the viewport's field of view and
   shows nothing the sequence spawns.
7. **Lint the result:**
   `python scripts/sequence_inspect.py /Game/.../LS_..._Master --project <Project> --out <session>/inspect --strict --recursive --player /Game/.../BP_..._Player`
   (shot gaps/overlaps and shots without a sequence, camera-cut gaps/overlaps,
   unbound cuts, unused cameras, empty tracks/sections, missing animations, keys
   outside the range; and how it plays and ends: a clock that ignores game
   pause, Keep State on a fade, spawn, camera cut or level actor that the player
   does not restore, a player that plays another sequence, conditions forced
   true in the editor, event tracks whose content MCP cannot read). Without
   Python Remote Execution it still reports the MCP structure and says what it
   could not read.
8. **Verify with state:** for an explicitly requested UI evaluation,
   `python scripts/sequence_sample.py /Game/.../LS_Name --allow-editor-ui --project <Project> --apply-report <session>/apply-report.json --out <session>/sample`.
   It checks camera/actor location, pitch/yaw/roll, focal length, manual focus
   and aperture where planned. It restores its prior idle root timeline on
   success or failure, preserving a user-selected replacement session. Playing
   or nested sessions refuse evaluation. Empty checks are `collected`, not
   passed. Quote measured values and coverage gaps. It reads background-built
   cameras (lens from the spawned actor's component), checks spawnable keys and
   traces line of sight to a spawnable target. Sample each shot sequence: given
   a master it does not enter the shots and says so. Until it has run, a
   background build is verified by structure and readback only; say so.
9. **Answer visual questions with renders**, never behaviour. Inside a UI
   workflow the quickest framing check is the viewport locked to the camera cuts
   (`set_camera_lock`) and captured per frame: it uses each cine camera's lens
   and shows the spawnables, not the fade
   ([looking through the shot](references/sequencer-mcp-toolsets.md#editor-side-side-effects)).
   For final frames: for an explicitly requested capture UI workflow,
   `python scripts/sequence_render.py /Game/.../LS_Name --allow-editor-ui --project <Project> --frames 30,100 --question "..." --out <session>/render`,
   then look at each image and report the answer (framing, readability, subject
   in frame).
10. **Check gameplay integration** with the relevant
    [runtime cases](references/runtime-acceptance.md). Wire the trigger and the
    `OnStop`/`OnFinished` handling on the player Blueprint with
    `unreal-engine-mcp`'s `blueprint_build.py`
    ([recipe](references/playback-control.md#starting-and-stopping-it-from-blueprint)).
    Timeline samples do not prove the game's active camera, event firing,
    skeletal playback, fades or Finish/Stop/Skip/Abort cleanup.
11. **Hand off:** sequence paths, shot table, verification numbers, render
    answers, open issues, and the save state. Nothing is saved unless the user
    asked (`--save`).

For edits to an existing sequence use the MCP tools directly (inspect first,
change only the named tracks/sections, re-run inspect and the permitted
evaluation route). Find a camera by its tag (`find_binding_by_tag`; the builder
tags each camera with its plan `id`). Keyframing details, verified tool
behaviour and gaps:
[Sequencer MCP toolsets](references/sequencer-mcp-toolsets.md).

## Rules that bite

- The audited general Sequencer/keyframing tools use **display-rate frames**.
  Verify the unit of each Control Rig, subsection, import/export or render API
  separately. Preserve rational rates: `"30000/1001"` is NTSC, while `29.97`
  means exactly `2997/100`.
- **Background spawnables:** without the target timeline open,
  `add_spawnable_from_class` returns a zero GUID plus `sequence: "None"` and
  writes nothing; a later setter returning true cannot validate it.
  `add_spawnable_from_instance(sequence, <class default object>)` does create
  the spawnable and its spawn track. `Editor.add_spawnable_from_class` tries the
  class tool, confirms the empty proxy and unchanged inventory, uses the
  instance tool and reads the inventory back; an exception or timeout is never
  retried. Epic's instance tool wraps a sequence extension deprecated since 5.5,
  so re-check both tools after an engine upgrade.
- **Background lens is static.** The camera's template is
  `<sequence>:MovieScene_0.Default__CineCameraActor_<N>`; focal length, aperture
  and manual focus are written to its `CameraComponent` through `ObjectTools`
  and read back (`Editor.set_template_lens`). No tool maps a binding to its
  template, so only the builder that creates the cameras one at a time may claim
  templates. Lens animation needs the component property tracks that
  `create_camera` builds in an open timeline.
- `create_camera` / `add_actors` act on the sequence open in Sequencer:
  `open_sequence` first and restore the previous idle timeline when done; use
  these only in an explicit UI workflow. `create_camera` also adds camera-cut
  sections and three camera property tracks, and `add_actors` gives a skeletal
  actor an empty animation track; reuse them, never add duplicates. After any UI
  evaluation, a possessed skeletal actor keeps
  `animationMode = AnimationCustomMode`: put it back before saving the level
  ([side effects](references/sequencer-mcp-toolsets.md#editor-side-side-effects)).
- **Never route a property track through an object pointer.** A float track on
  an actor binding with the path `CameraComponent.CurrentFocalLength` does not
  animate the lens: UE 5.8.4 writes the key values over the actor's component
  pointer and the editor crashes when the sequence closes (isolated in a
  disposable project). Dotted paths may pass through struct properties only;
  `Editor.call` refuses the rest. Run crash-prone experiments in a disposable
  project, never in the user's.
- **Never call `set_evaluation_type` or `set_clock_source` directly.** On UE
  5.8.4 they set the wrong value and return true: `FRAME_LOCKED` gives
  WithSubFrames and back, `TIMECODE` gives RelativeTimecode, `CUSTOM` gives
  Timecode, an unknown name gives Tick. `Editor.call` refuses them;
  `Editor.set_evaluation_type` / `set_clock_source` find the working argument
  and read back. Only the root sequence's clock is used, and only `Tick` pauses
  with the game.
- **A shot's start offset is in ticks.** `parameters.startFrameOffset` on a shot
  section counts the shot sequence's tick resolution (15 frames at 30 fps /
  24000 ticks = 12000); `Editor.set_shot_offset` converts and reads back.
  `timeScale` cannot be written over MCP.
- **Events cannot be authored over MCP.** An event track and its sections can be
  created, but no tool writes a trigger's key times or the director-Blueprint
  function it calls, so such a track fires nothing. Leave keyed events to the
  user in Sequencer, verify them in PIE, and say so.
- **Batch keys.** `Editor.add_float_keys` writes up to 300 keys per
  ProgrammaticToolset script. A failing call fails the script and keeps the keys
  already written; nothing is retried, so read the channels back before
  deciding. Batching alone saves little while the editor is throttled (30 keys:
  10.0 s per call, 8.0 s in one script, 0.86 s per call unthrottled, and a whole
  camera with 36 calls in one unthrottled script took 0.33 s).
- Channel names: `Location.X/Y/Z`, `Rotation.X` = roll, `.Y` = pitch, `.Z` =
  yaw; a float property section has one channel named `"None"`.
- Inspect each new section's actual bounded range; defaults differ by section
  class (Fade can be unbounded). Set the intended range rather than assuming
  zero length. Before keying a level actor, set every transform channel's
  default to its current transform, or unkeyed rotation/scale snap to 0/1.
- `set_camera_cut_binding` has a known pre-write GUID TypeError in the audited
  5.8.4 build. `Editor.bind_camera_cuts` uses official MCP `get_binding_id` plus
  `ObjectTools.set_properties/get_properties` on `cameraBindingId`, with no
  Remote Python. It preserves and verifies the complete ID (`guid`,
  `sequenceId`, `resolveParentIndex`); a matching GUID alone is insufficient.
  Unknown errors/timeouts stop further writes.
- **Shots are sub-sequences.** No tool sets a shot section's sequence;
  `Editor.add_shot_section` writes `subSequence` through `ObjectTools` and reads
  it back. Keep cameras and cuts inside the shot sequences; a camera-cut track
  in the master takes the view from them.
- `find_binding_by_name` returns the zero proxy for a binding renamed with
  `set_binding_name`. Use tags (`tag_binding`, `find_binding_by_tag`) as the
  stable handle.
- The legacy capture renders at 24 fps unless told otherwise and needs pre-roll
  frames; `sequence_render.py` handles both. Success requires its completion
  callback and decodable expected-size PNGs in a unique run directory. A timeout
  is unknown completion; old files and file-count growth cannot establish
  success. This helper is legacy preview capture, not a Movie Render Queue/Graph
  production pipeline.

## References

| Need | Read |
| --- | --- |
| Tool map, verified behaviour, background recipes, unused toolsets, gaps | [Sequencer MCP toolsets](references/sequencer-mcp-toolsets.md) |
| Plan JSON for `sequence_plan_apply.py` | [Shot plan format](references/shot-plan.md) |
| Brief, naming and folder layout, shot grammar, gameplay trigger, delivery checklist | [Cinematic delivery standards](references/cinematic-delivery-standards.md) |
| Player, trigger, clock, "When Finished", shot offsets, events, conditions, timeline controls | [Playback control](references/playback-control.md) |
| Gameplay lifecycle, events, bindings, time domains and render acceptance | [Runtime acceptance](references/runtime-acceptance.md) |
| Blueprint logging and graph authoring for the trigger | `unreal-engine-mcp` [Blueprint delivery standards](../unreal-engine-mcp/references/blueprint-delivery-standards.md), [graph builder](../unreal-engine-mcp/references/blueprint-programming-mcp.md#graph-builder) |
| VFX or materials inside a shot | `niagara-vfx-artist`, `unreal-material-artist` |

## Scripts

| Script | Does |
| --- | --- |
| `sequence_plan_apply.py` | validate a shot or master plan; with `--execute` build it in the background (`--unthrottle`, `--no-batch`), or with `--allow-editor-ui` in Sequencer; also the playback settings and the player Blueprint |
| `sequence_inspect.py` | read-only structure, playback-settings report and lint; `--recursive` follows shot sections, `--player` reads the player Blueprint |
| `sequence_preview.py` | background viewport captures from each camera's key poses (rough framing, no lens, no spawnables) |
| `sequence_sample.py` | evaluate frames, record state, check against the plan (UI opt-in) |
| `sequence_render.py` | PNG frames for a named visual question (UI opt-in) |
| `test_*.py` | offline tests (`python -m unittest discover -s scripts -p "test_*.py"`) |
