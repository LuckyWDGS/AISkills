---
name: unreal-sequencer
description: Build, inspect, verify and render Unreal Engine 5.8+ Level Sequences (Sequencer) through Epic's built-in MCP Sequencer toolsets - cinematics, cutscenes, camera shots and moves, camera cuts, look-at framing, focal length/focus/aperture animation, actor transform and skeletal animation tracks, fades, event tracks, master sequences with shot subsequences and Control Rig keys. Use when the user wants a cinematic, intro/outro, cutscene, trailer shot, camera fly-through, in-game sequence or wants an existing sequence reviewed or fixed. Needs the sibling skill unreal-engine-mcp (shared MCP client).
---

# Unreal Sequencer

Drive Sequencer in a running UE 5.8+ editor through Epic's official MCP toolsets
(`SequencerTools` 140 tools, `SequencerKeyframingTools`, `SequencerControlRigTools`,
`SequencerOutlinerTools`, conditions, custom bindings, FBX import/export) via the shared client
in `unreal-engine-mcp/scripts/ue_mcp`. Read
[shared conventions](../unreal-engine-mcp/references/shared-conventions.md) for the editor
session, project guard and evidence rules; they apply here too.

Background operation is the default, and the builder and the inspector work that way: no
timeline is opened, focused or evaluated. A background build covers the sequence, spawnable
cine cameras (transform keys and one static lens each), characters and props that exist only in
the sequence (skeletal or static mesh, transform keys, an animation section), camera cuts,
audio, fades and a master's shot sections. Level-actor bindings, animated lens values, sampling
and the legacy render act on the timeline open in Sequencer; those helpers refuse to run without `--allow-editor-ui`, which
is only for a UI workflow the user asked for, never an automatic fallback. Run
`pip install -r requirements.txt` for Pillow-based render evidence checks.

## Workflow

1. **Shot brief first.** Before touching the editor, write the brief from
   [cinematic delivery standards](references/cinematic-delivery-standards.md): purpose, length,
   beats, shot list (camera, framing, lens, move, duration), subjects by actor label, and how the
   sequence is triggered in game. Show it to the user for anything longer than one shot.
2. **Lay it out to the standard.** One folder per sequence, one Level Sequence per shot, a
   master that only plays the shots; names and paths follow
   [naming and layout](references/cinematic-delivery-standards.md#2-naming-and-layout).
3. **Write a shot plan** per shot and one for the master
   ([shot plan format](references/shot-plan.md)) and validate offline:
   `python scripts/sequence_plan_apply.py plan.json`. Fix every error; read every warning.
4. **Check the editor's pace.** An unfocused editor with "Use Less CPU when in Background"
   on answers one tool call per ~0.33 s; off, ~0.02 s. The builder reports this as a `hint`.
   With the user's consent add `--unthrottle`: it turns the preference off for the build and
   back on afterwards. The preference is global and written to the user's settings file at
   once; a crashed or killed run is undone by the next run. Measured on the same plan: 35 s throttled, 4.7 s unthrottled.
5. **Build** in the background, shots first, then the master:
   `python scripts/sequence_plan_apply.py plan.json --execute --project <Project> --out <session>`.
   Prefer a new candidate path. Replacing an existing asset requires `--replace --backup-path
   /Game/.../LS_Backup --save`; it duplicates, saves and verifies the backup before rebuilding.
   A similar shot is cheaper as `AssetTools.duplicate` of a built one plus key edits.
   A plan with `actors[]` or animated lens values is refused before any write; build that part
   with `--allow-editor-ui` only when the user asked for the Sequencer UI workflow.
6. **Look before asking for the UI.** `python scripts/sequence_preview.py --apply-report <session>/apply-report.json --project <Project> --out <session>/preview`
   captures the level from each camera's first and last key pose without opening Sequencer or
   moving the user's viewport. It answers "is the camera pointed at the set, is something in the
   way"; it uses the viewport's field of view and shows nothing the sequence spawns.
7. **Lint the result:** `python scripts/sequence_inspect.py /Game/.../LS_..._Master --project <Project> --out <session>/inspect --strict --recursive`
   (shot gaps/overlaps and shots without a sequence, camera-cut gaps/overlaps, unbound cuts,
   unused cameras, empty tracks/sections, missing animations, keys outside the range). Without
   Python Remote Execution it still reports the MCP structure and says what it could not read.
8. **Verify with state:** for an explicitly requested UI evaluation,
   `python scripts/sequence_sample.py /Game/.../LS_Name --allow-editor-ui --project <Project> --apply-report <session>/apply-report.json --out <session>/sample`.
   It checks camera/actor location, pitch/yaw/roll, focal length, manual focus and aperture
   where planned. It restores its prior idle root timeline on success or failure, preserving
   a user-selected replacement session. Playing or nested sessions refuse evaluation.
   Empty checks are `collected`, not passed. Quote measured values and coverage gaps.
   It reads background-built cameras (lens from the spawned actor's component), checks
   spawnable keys and traces line of sight to a spawnable target. Sample each shot sequence:
   given a master it does not enter the shots and says so. Until it has run, a
   background build is verified by structure and readback only; say so.
9. **Answer visual questions with renders**, never behaviour:
   for an explicitly requested capture UI workflow,
   `python scripts/sequence_render.py /Game/.../LS_Name --allow-editor-ui --project <Project> --frames 30,100 --question "..." --out <session>/render`,
   then look at each image and report the answer (framing, readability, subject in frame).
10. **Check gameplay integration** with the relevant [runtime cases](references/runtime-acceptance.md).
   Timeline samples do not prove the game's active camera, event firing, skeletal playback,
   fades or Finish/Stop/Skip/Abort cleanup.
11. **Hand off:** sequence paths, shot table, verification numbers, render answers, open issues,
    and the save state. Nothing is saved unless the user asked (`--save`).

For edits to an existing sequence use the MCP tools directly (inspect first, change only the
named tracks/sections, re-run inspect and the permitted evaluation route). Find a camera by its
tag (`find_binding_by_tag`; the builder tags each camera with its plan `id`). Keyframing
details, verified tool behaviour and gaps: [Sequencer MCP toolsets](references/sequencer-mcp-toolsets.md).

## Rules that bite

- The audited general Sequencer/keyframing tools use **display-rate frames**. Verify the unit
  of each Control Rig, subsection, import/export or render API separately. Preserve rational
  rates: `"30000/1001"` is NTSC, while `29.97` means exactly `2997/100`.
- **Background spawnables:** without the target timeline open, `add_spawnable_from_class`
  returns a zero GUID plus `sequence: "None"` and writes nothing; a later setter returning true
  cannot validate it. `add_spawnable_from_instance(sequence, <class default object>)` does
  create the spawnable and its spawn track. `Editor.add_spawnable_from_class` tries the class
  tool, confirms the empty proxy and unchanged inventory, uses the instance tool and reads the
  inventory back; an exception or timeout is never retried. Epic's instance tool wraps a
  sequence extension deprecated since 5.5, so re-check both tools after an engine upgrade.
- **Background lens is static.** The camera's template is
  `<sequence>:MovieScene_0.Default__CineCameraActor_<N>`; focal length, aperture and manual
  focus are written to its `CameraComponent` through `ObjectTools` and read back
  (`Editor.set_template_lens`). No tool maps a binding to its template, so only the builder
  that creates the cameras one at a time may claim templates. Lens animation needs the
  component property tracks that `create_camera` builds in an open timeline.
- `create_camera` / `add_actors` act on the sequence open in Sequencer: `open_sequence` first
  and restore the previous idle timeline when done; use these only in an explicit UI workflow.
  `create_camera` also adds camera-cut sections and three camera property tracks; reuse them,
  never add duplicates.
- **Never route a property track through an object pointer.** A float track on an actor binding with the path
  `CameraComponent.CurrentFocalLength` does not animate the lens: UE 5.8.4 writes the key values over the actor's
  component pointer and the editor crashes when the sequence closes (isolated in a disposable project). Dotted
  paths may pass through struct properties only; `Editor.call` refuses the rest. Run crash-prone experiments in a
  disposable project, never in the user's.
- **Batch keys.** `Editor.add_float_keys` writes up to 300 keys per ProgrammaticToolset
  script. A failing call fails the script and keeps the keys already written; nothing is
  retried, so read the channels back before deciding. Batching alone saves little while the
  editor is throttled (30 keys: 10.0 s per call, 8.0 s in one script, 0.86 s per call
  unthrottled, and a whole camera with 36 calls in one unthrottled script took 0.33 s).
- Channel names: `Location.X/Y/Z`, `Rotation.X` = roll, `.Y` = pitch, `.Z` = yaw; a float
  property section has one channel named `"None"`.
- Inspect each new section's actual bounded range; defaults differ by section class (Fade
  can be unbounded). Set the intended range rather than assuming zero length. Before
  keying a level actor, set every transform channel's default to its current transform, or
  unkeyed rotation/scale snap to 0/1.
- `set_camera_cut_binding` has a known pre-write GUID TypeError in the audited 5.8.4 build.
  `Editor.bind_camera_cuts` uses official MCP `get_binding_id` plus
  `ObjectTools.set_properties/get_properties` on `cameraBindingId`, with no Remote Python.
  It preserves and verifies the complete ID (`guid`, `sequenceId`, `resolveParentIndex`);
  a matching GUID alone is insufficient. Unknown errors/timeouts stop further writes.
- **Shots are sub-sequences.** No tool sets a shot section's sequence; `Editor.add_shot_section`
  writes `subSequence` through `ObjectTools` and reads it back. Keep cameras and cuts inside
  the shot sequences; a camera-cut track in the master takes the view from them.
- `find_binding_by_name` returns the zero proxy for a binding renamed with `set_binding_name`.
  Use tags (`tag_binding`, `find_binding_by_tag`) as the stable handle.
- The legacy capture renders at 24 fps unless told otherwise and needs pre-roll frames;
  `sequence_render.py` handles both. Success requires its completion callback and decodable
  expected-size PNGs in a unique run directory. A timeout is unknown completion; old files
  and file-count growth cannot establish success. This helper is legacy preview capture,
  not a Movie Render Queue/Graph production pipeline.

## References

| Need | Read |
| --- | --- |
| Tool map, verified behaviour, background recipes, unused toolsets, gaps | [Sequencer MCP toolsets](references/sequencer-mcp-toolsets.md) |
| Plan JSON for `sequence_plan_apply.py` | [Shot plan format](references/shot-plan.md) |
| Brief, naming and folder layout, shot grammar, gameplay trigger, delivery checklist | [Cinematic delivery standards](references/cinematic-delivery-standards.md) |
| Gameplay lifecycle, events, bindings, time domains and render acceptance | [Runtime acceptance](references/runtime-acceptance.md) |
| Blueprint side (Level Sequence Actor, events, logging) | `unreal-engine-mcp` [Blueprint delivery standards](../unreal-engine-mcp/references/blueprint-delivery-standards.md) |
| VFX or materials inside a shot | `niagara-vfx-artist`, `unreal-material-artist` |

## Scripts

| Script | Does |
| --- | --- |
| `sequence_plan_apply.py` | validate a shot or master plan; with `--execute` build it in the background (`--unthrottle`, `--no-batch`), or with `--allow-editor-ui` in Sequencer |
| `sequence_inspect.py` | read-only structure report and lint; `--recursive` follows shot sections |
| `sequence_preview.py` | background viewport captures from each camera's key poses (rough framing, no lens, no spawnables) |
| `sequence_sample.py` | evaluate frames, record state, check against the plan (UI opt-in) |
| `sequence_render.py` | PNG frames for a named visual question (UI opt-in) |
| `test_*.py` | offline tests (`python -m unittest discover -s scripts -p "test_*.py"`) |
