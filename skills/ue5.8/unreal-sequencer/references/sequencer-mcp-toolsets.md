# Sequencer MCP toolsets (UE 5.8.4, verified)

Epic's built-in MCP exposes Sequencer through the `AnimationAssistantToolset`
plugin (Python package `animation_toolset`; `AllToolsets` enables it). List or
describe the toolsets with `python ../unreal-engine-mcp/scripts/builtin_mcp.py`
(or `client.describe_toolset`). Counts are from the live inventory of CL
58902052 on 2026-11-25; the runtime schema wins.

| Toolset | Tools | Use for |
| --- | --- | --- |
| `SequencerTools` | 140 | sequences, bindings, tracks, sections, camera cuts, playback, folders, markers, tags, copy/paste |
| `SequencerKeyframingTools` | 22 | channel names, add/remove/get keys (float/int/bool/string), defaults, bake, curve editor |
| `SequencerControlRigTools` | 72 | Control Rig tracks, control transforms per frame, spaces, anim layers, FBX to/from rig, bake to rig |
| `SequencerOutlinerTools` | 18 | outliner tree, mute/solo/lock/pin/expand nodes |
| `SequencerConditionTools` | 9 | track/section/row conditions |
| `SequencerCustomBindingTools` | 8 | spawnable/possessable/custom binding conversion |
| `SequencerImportExportTools` | 6 | FBX import/export, linked anim sequences |

`SequencerAnimMixerToolset` (21 tools: mixer layers, transitions, decorations)
is a separate official plugin that `AllToolsets` does not enable.

References are passed as `{"refPath": "/Game/Path/LS.LS"}` for objects and
`{"bindingId": "<guid>", "sequence": {...}}` for bindings
(`MovieSceneBindingProxy`). Track classes are passed as class refs, e.g.
`{"refPath": "/Script/MovieSceneTracks.MovieScene3DTransformTrack"}`.

## Contents

- [What needs the timeline open](#what-needs-the-timeline-open)
- [Background recipe (default)](#background-recipe-default)
- [UI recipe (explicit UI workflow only)](#ui-recipe-explicit-ui-workflow-only)
- [Call cost](#call-cost)
- [Verified behaviour](#verified-behaviour)
- [Tools worth knowing that the helpers do not call](#tools-worth-knowing-that-the-helpers-do-not-call)
- [Gaps and workarounds](#gaps-and-workarounds)
- [Playback settings (verified 2026-11-30)](#playback-settings-verified-2026-11-30)
- [Crash: a property path through an object pointer (isolated 2026-11-25)](#crash-a-property-path-through-an-object-pointer-isolated-2026-11-25)
- [Editor-side side effects](#editor-side-side-effects)

## What needs the timeline open

In the installed source, a tool that takes no sequence/binding/track/section
argument, or that calls `LevelSequenceEditorSubsystem`, acts on the sequence
open in Sequencer. That covers playback and playhead, selection,
`create_camera`, `add_actors`, `add_actors_by_name`, `add_spawnable_from_class`,
`get_bound_objects`, `bake_transform`, the `copy_*`/`paste_*` tools, track
filters, sequence locking, sub-sequence focus, the whole outliner toolset and
the custom-binding toolset. An explicit sequence argument alone is not proof:
`add_spawnable_from_class` takes one and still needs the timeline.

Everything else works on an asset nobody has open. Verified live in the
background: `create_level_sequence`, display rate and playback range,
`add_spawnable_from_instance`, `get_bindings`, `set_binding_name`,
`remove_binding`, `add_track_to_binding`, `add_track_to_sequence`,
`add_section`, section range/bounds/pre-roll, all key tools, `add_root_folder`,
`add_binding_to_folder`, `get_folder_contents`, `add_marked_frame`,
`get_marked_frames`, `tag_binding`, `get_binding_tags`, `find_binding_by_tag`,
`set_track_display_name`, `get_binding_id`, `get_section_properties`,
`get/set_section_completion_mode`, `get_evaluation_type`, `get_clock_source`
(their setters only through the `Editor` wrappers), `add_event_trigger_section`,
`add_event_repeater_section`, `set/get/clear_track_condition`.

## Background recipe (default)

`sequence_plan_apply.py --execute` runs exactly this. Nothing opens a tab.

```text
ConfigSettingsToolset.GetSectionPropertyValues(Editor / General / EditorPerformanceSettings,
                                               ["bThrottleCPUWhenNotForeground"])   # see Call cost
create_level_sequence(package_path, asset_name)      # deletes an existing asset at that path
set_display_rate(sequence, 30, 1); set_playback_range(sequence, 0, 120)
add_spawnable_from_instance(sequence, {"refPath": "/Script/CinematicCamera.Default__CineCameraActor"}) -> binding
set_binding_name(binding, "CAM_SH0010_A_Wide"); tag_binding(binding, "A_Wide")
add_root_folder(sequence, "Cameras") -> folder; add_binding_to_folder(folder, binding)
add_track_to_binding(binding, MovieScene3DTransformTrack) -> add_section
  -> set_section_start_bounded(False); set_section_end_bounded(False)
ProgrammaticToolset.execute_tool_script: add_key_float(section, "Location.X", frame, value, "cubic") for every key
ObjectTools.set_properties(<sequence>:MovieScene_0.Default__CineCameraActor_0.CameraComponent,
  {"currentFocalLength": 24, "currentAperture": 4, "focusSettings": {"focusMethod": "Manual", "manualFocusDistance": 1059}})
add_track_to_sequence(sequence, MovieSceneCameraCutTrack) -> add_section -> set_section_range
get_binding_id(sequence, binding) -> ObjectTools.set_properties(cut, {"cameraBindingId": <full id>}) -> get_properties
```

Master sequence (after its shots exist):

```text
create_level_sequence(...); set_display_rate; set_playback_range
add_track_to_sequence(master, MovieSceneCinematicShotTrack) -> add_section -> set_section_range(0, 120)
ObjectTools.set_properties(shot_section, {"subSequence": {"refPath": "/Game/.../LS_..._SH0010.LS_..._SH0010"}})
ObjectTools.get_properties(shot_section, ["subSequence"])        # read it back
add_track_to_sequence(master, MovieSceneFadeTrack) -> add_section -> add_key_float(section, "None", frame, value, "linear")
```

`AssetTools.duplicate(shot, new_path)` copies a shot with its cameras, keys,
cuts, tags and folders in one call; edit only what differs.

## UI recipe (explicit UI workflow only)

The following recipe opens a tab. Do not add `--allow-editor-ui` to a helper
just because it otherwise refuses. The UI helper snapshots and restores an idle
root timeline, frame, speed and loop mode; it refuses playing/nested sessions
and preserves a user switch.

```text
open_sequence(sequence)                               # needed by create_camera / add_actors
create_camera(spawnable=True) -> binding              # + transform, spawn, camera-cut, 3 property tracks
get_child_possessables(camera) -> CameraComponent binding -> get_tracks_on_binding
  (display names CurrentFocalLength, ManualFocusDistance, CurrentAperture) -> add_key_float(section, "None", ...)
add_actors([actor]) -> binding; add_track_to_binding(binding, MovieScene3DTransformTrack) -> add_section
find_tracks_by_type(binding, MovieSceneSkeletalAnimationTrack)   # add_actors already made an empty one for a skeletal actor
  -> add_section -> set_section_animation -> set_section_range    # Editor.animation_section; a second track stays empty
set_playhead_frame(f); force_evaluate()               # evaluate, then read actors with ActorTools / ObjectTools
restore previous idle root sequence/frame/speed/loop (or close our own new tab)
```

## Call cost

- With the editor preference **Use Less CPU when in Background**
  (`bThrottleCPUWhenNotForeground`) on, an unfocused editor ticks at 3 fps and
  answers one tool call per tick: 0.333 s per call measured. With it off: 0.024
  s. Read it through `ConfigSettingsToolset` before a long build
  (`Editor.background_throttle`).
- `Editor.unthrottled(True)` (`--unthrottle`) sets it to false with
  `SetSectionProperties` and sets it back and re-reads it afterwards, also when
  the build fails. **The change is not in-memory:** `SetSectionProperties`
  rewrites the user's global
  `%LOCALAPPDATA%/UnrealEngine/<version>/Saved/Config/WindowsEditor/EditorSettings.ini`
  within a second, without `SaveSection` (measured). It is one preference for
  every project of that engine version, so use it only with the user's consent.
  An editor crash or a killed run leaves it off; the helper writes a marker
  (`throttle-restore.json` in the client state directory) before the change, and
  the next `unthrottled()` call, with or without the flag, turns the preference
  back on and reports `recovered`. Check the ini after a crash. Same plan, two
  cameras and 48 keys: 34.9 s throttled, 4.7 s unthrottled.
- ProgrammaticToolset scripts save HTTP round trips, not ticks. 30 keys took
  10.0 s as single calls and 8.0 s in one script while throttled; 0.86 s as
  single calls unthrottled; a whole camera (36 tool calls) in one unthrottled
  script took 0.33 s.
- A script that fails keeps the writes it already made (observed: a stray
  spawnable left by a script whose second call raised). Never replay a failed
  script; read the state back.

## Verified behaviour

- **Display-rate frames** apply to the audited `set_section_range`, `add_key_float`,
  `get_keys` and `set_playhead_frame`, regardless of the 24000 tick resolution.
  Check other domains' units separately. Keep `numerator/denominator` exact;
  30000/1001 and 29.97 are different rates.
- **Background spawnables:** `add_spawnable_from_class` calls
  `LevelSequenceEditorSubsystem` and, without the target timeline open, returns
  a zero GUID and `sequence: "None"` with the inventory unchanged;
  `set_binding_name` then returns true even for that invalid proxy, so
  `Editor.call` rejects invalid binding inputs.
  `add_spawnable_from_instance(sequence, obj)` calls the sequence extension
  directly: with the class default object
  (`/Script/CinematicCamera.Default__CineCameraActor`) it returns a valid
  binding and adds a spawn track (per engine source its section is infinite with
  default true). `Editor.add_spawnable_from_class` uses the class tool first,
  requires the known empty proxy, an unchanged inventory and an unfocused target
  before the instance tool, then requires exactly one new binding and no removed
  or duplicate IDs. Exceptions/timeouts, another malformed or wrong-sequence
  proxy, partial additions or an unknown editor state do not permit a retry.
  Both routes are official MCP; no Remote Python and no build allowlist are
  involved. Epic marks the underlying
  `MovieSceneSequenceExtensions.AddSpawnableFromInstance` deprecated since 5.5
  in favour of the editor subsystem, which needs an open timeline, so re-audit
  after an upgrade. The new binding is named after the default object
  (`Default  Cine Camera Actor`); rename it. A Blueprint class default object
  (`/Game/X/BP.Default__BP_C`) follows the same rule but was not run live.
- **Opened and closed safely:** background spawnables (camera and
  `SkeletalMeshActor` from class default objects), with template edits, cuts,
  animation, audio and event sections, were opened in Sequencer, evaluated,
  closed, reopened, closed and deleted in a disposable project without a crash.
  Evaluated values matched: camera transform at three frames, static lens (focal
  50, f/4, manual focus 500), character mesh and keyed transform.
- **End-to-end run (2026-11-26, disposable project, no crash):** two background
  shots (two cameras, a character, a prop and audio each) and a master with two
  shot sections, fade and audio; the recursive inspector passed and the sampler
  passed all 11 checks on a shot. The same shot plan took 7.4 s with
  `--unthrottle` and 47.3 s without. The preference went on -> off -> on and the
  ini and the marker file were checked afterwards.
- **UI builder, run live:** `--allow-editor-ui` with `create_camera`, a
  focal-length animation (24 -> 50 mm, 37 mm sampled at the midpoint) and a
  possessed level actor keyed by offset built in 78 calls; the sampler passed 6
  checks and the actor was back at its original location after the session
  closed. Afterwards the editor did not exit on a normal close request within 60
  s; the cause was not examined (an untitled level and a possible save prompt).
  Expect to check the level's dirty state after a UI build that possesses level
  actors.
- **Sampling a master samples nothing inside its shots.** `sequence_sample.py`
  reads the bindings of the sequence it is given; a master's cameras and actors
  live in the shot sequences. It prints the shot sequences and lists them under
  `coverage.not_verified`; sample each one.
- **Character as a spawnable:** `add_spawnable_from_instance` with
  `/Script/Engine.Default__SkeletalMeshActor`, `skeletalMeshAsset` written on
  the template's `SkeletalMeshComponent0` through `ObjectTools`, then a
  `MovieSceneSkeletalAnimationTrack` section with `set_section_animation`. On
  evaluation the actor spawned with the mesh, followed its transform keys and
  switched to `AnimationCustomMode`; the pose itself was not inspected.
- **Audio:** `add_track_to_sequence` with
  `/Script/MovieSceneTracks.MovieSceneAudioTrack`, `add_section`, and the
  section's `sound` property through `ObjectTools`, read back. An event trigger
  section can be created, but no tool binds its event to a function.
- `set_evaluation_type(sequence, "frame_locked")` returned true and
  `get_evaluation_type` still read `WITH_SUB_FRAMES`; do not rely on that setter
  without reading back.
- **Spawnable template and static lens:** the template of a background spawnable
  is `<sequence>:MovieScene_0.Default__<Class>_<N>` with N counting up per
  sequence, and its camera component is `.CameraComponent`
  (`CineCameraComponent`). `ObjectTools.set_properties` on the component wrote
  `currentFocalLength`, `currentAperture` and `focusSettings` (`focusMethod`,
  `manualFocusDistance`) and `get_properties` read them back. No tool returns a
  binding's template, so `Editor.spawnable_template` only accepts exactly one
  unclaimed object of the class. The values are the spawned camera's defaults;
  this is structural readback, not an evaluated frame.
- **`create_camera`** creates a spawnable `CineCameraActor` with a transform
  track (unbounded section), a spawn track, a camera-cut section bound to it,
  and on its `CameraComponent` child binding three float tracks:
  `CurrentFocalLength`, `ManualFocusDistance`, `CurrentAperture`. Key those; a
  second track for the same property is overridden and has no effect. The camera
  spawns with the editor viewport's transform, so key its location and rotation.
- **Channel names:** transform sections `Location.X/Y/Z`, `Rotation.X/Y/Z`,
  `Scale.X/Y/Z` with `Rotation.X` = roll, `Rotation.Y` = pitch, `Rotation.Z` =
  yaw. A float property section has one channel named `"None"` (not `Value`).
  `get_channel_names` tells you.
- **`set_property_name_and_path(track, display_name, property_path)`**:
  `display_name` becomes the property *name* the track binds to. Pass the FName
  (`CurrentFocalLength`); a spaced label leaves the track unbound.
- **Section range defaults vary by class.** Inspect `has_section_start_frame` /
  `has_section_end_frame` and bounded endpoints. A Fade section can default to
  an unbounded range; do not report it empty merely because no range was set.
  Set the intended range explicitly when needed. End-exclusive sections do
  not evaluate keys at the end frame; sample `end-1` for the last visible frame.
- **Possessable actor transforms:** a new transform section evaluates unkeyed
  channels at their defaults (rotation 0, scale 1), which rotates and rescales
  the actor. Set every channel's default (`set_default_value`) to the actor's
  current transform before keying.
- **`set_binding_name`** sets the display name (shown in Sequencer).
  **`find_binding_by_name`** then returns the zero proxy for that name; tag the
  binding (`tag_binding`) and resolve it with `find_binding_by_tag`, which
  returns a `MovieSceneObjectBindingID`.
- **Shot and sub sections:** `add_track_to_sequence` with
  `MovieSceneCinematicShotTrack` and `add_section` give a
  `MovieSceneCinematicShotSection`. There is no tool for its sequence; the
  reflected `subSequence` property is writable and readable through
  `ObjectTools` (`Editor.add_shot_section`). `parameters` (start offset, time
  scale) is readable the same way.
- **Markers:** `add_marked_frame(sequence, frame)` returns the index and labels
  them A, B, ...; no tool sets the label.
- **Camera inspection:** a spawnable CameraActor may have no separate
  CameraComponent binding. `sequence_inspect.py` reads its template/possessed
  class through the verified metadata gap as well as checking child bindings;
  names alone are not camera evidence. Without Python Remote Execution it treats
  a binding a camera cut selects as a camera and reports `metadata_unavailable`.
  Multiple custom-binding indices or runtime-created cameras need separate
  runtime checks.
- **Camera-cut binding, official MCP:** verified on
  `5.8.4-58902052+++UE5+Release-5.8`. The specialized `set_camera_cut_binding`
  still fails before writing (`call() takes at most 0 arguments (1 given)`), but
  its editable `cameraBindingId` is covered by `ObjectTools`. Get the complete
  ID using `SequencerTools.get_binding_id(sequence, binding)`, set it with
  `ObjectTools.set_properties(instance=section, values=<JSON>)`, and read it
  with `get_properties(instance=section, properties=["cameraBindingId"])`. The
  JSON value is
  `{"cameraBindingId":{"guid":"...","sequenceId":0,"resolveParentIndex":0}}`;
  take all values from the returned ID rather than hardcoding this local-binding
  example. `Editor.bind_camera_cuts` preflights the sequence inventory and full
  section paths, verifies every field after each write, and skips a binding
  already equal to the target. A failed or ambiguous write stops subsequent
  cuts; no Python retry is made. `sequence_inspect.py` also reads cut IDs
  through this MCP property route. When another typed tool fails or lacks a
  getter, inspect that object's official reflected property schema before
  declaring a transport gap; only supported editable properties qualify.
- **`SceneTools.find_actors(name, tag, collision_channels)`** needs all three
  arguments and matches labels by substring; filter on `ActorTools.get_label`
  for an exact match.
- **`get_section_properties` / `get_section_range`** fail on unbounded sections
  with "Section does not have a start frame"; that is the normal state of camera
  and property sections.
- `get_bound_objects` returns the spawned or possessed object only while the
  sequence is open and evaluated.
- `AssetTools.get_dependencies` / `get_referencers` fail on a never-saved asset
  (`'NoneType' object is not iterable`).

## Tools worth knowing that the helpers do not call

Discover the exact schema with `describe-tool` before the first use.

| Need | Tools | Timeline open? |
| --- | --- | --- |
| Tidy the outliner | `add_root_folder`, `add_binding_to_folder`, `add_track_to_folder`, `get_folder_contents`, `set_track_display_name` | no |
| Bookmarks and stable handles | `add_marked_frame`, `find_marked_frame_by_label`, `tag_binding`, `find_bindings_by_tag`, `get_all_binding_tags` | no |
| Remove work | `remove_binding`, `remove_track`, `remove_track_from_sequence`, `remove_section`, `remove_key_at_frame` | no |
| Section behaviour | `set_section_ease_in/out`, `set_section_blend_type`, `set_section_completion_mode`, `set_section_pre_roll_frames`, `set_section_post_roll_frames` | no (pre-roll and completion mode run live; the rest from source). Completion: `Editor.set_completion_mode` / `apply_completion` |
| Sequence settings | `set_evaluation_type`, `set_clock_source` (**wrong values, see below**), `set_tick_resolution`, `set_playback_range_locked`, `set_view_range`, `set_work_range` | no. Use `Editor.set_evaluation_type` / `set_clock_source`; the rest from source |
| Other key types and reads | `add_key_bool`, `add_key_integer`, `add_key_string`, `get_default_value`, `get_keys_by_index` | no |
| Bake | `bake_transform`, `bake_channel_keys` | yes |
| Reuse between sequences | `copy_bindings`/`paste_bindings`, `copy_tracks`/`paste_tracks`, `copy_sections`/`paste_sections`, `copy_folders`/`paste_folders` | yes; in the background use `AssetTools.duplicate` |
| Events | `add_event_trigger_section`, `add_event_repeater_section` on a `MovieSceneEventTrack`; track settings `eventPosition`, `bFireEventsWhenForwards/Backwards` through ObjectTools | no (run live). Keys and endpoints cannot be written ([events](playback-control.md#events)) |
| Possessable repair | `add_actors_to_binding`, `replace_binding_with_actors`, `remove_invalid_bindings`, `fix_actor_references`, `rebind_component` | yes |
| Spawnable/possessable conversion | `SequencerCustomBindingTools.convert_to_spawnable`, `convert_to_possessable`, `change_actor_template_class`, `save_default_spawnable_state` | yes |
| Conditions | `SequencerConditionTools.set_track_condition`, `set_section_condition`, `set_track_row_condition`; the condition's own properties through ObjectTools | no (track condition run live) |
| Game playback | none: a `LevelSequenceActor` Blueprint's `playbackSettings` through ObjectTools (`Editor.create_player`), its graph through `blueprint_build.py` | no (run live; [playback control](playback-control.md)) |
| Editor playback | `play`, `pause`, `play_to`, `set_playhead_frame`, `set_playback_speed`, `set_loop_mode`, `force_evaluate`, `set_camera_lock` | yes: the Sequencer tab only, never the game's player |
| Animation in and out | `SequencerImportExportTools.export_anim_sequence`, `link_anim_sequence`, `import_fbx`, `export_fbx` | takes a world; not run |
| Mute, solo, lock while reviewing | `SequencerOutlinerTools.set_node_muted`, `set_node_solo`, `set_node_locked` | yes |
| Control Rig animation | `SequencerControlRigTools` (72 tools) | not run |

"From source" means the installed toolset source takes explicit references and no editor
subsystem; treat it as a candidate until a live call confirms it.

## Gaps and workarounds

| Gap | Workaround |
| --- | --- |
| `add_spawnable_from_class` requires an active target timeline, returns an invalid proxy otherwise | official `add_spawnable_from_instance` with the class default object (`Editor.add_spawnable_from_class`); no `open_sequence` |
| No background route for level-actor (possessable) bindings: `add_actors` needs the open timeline | UI workflow on request; the background builder refuses `actors[]` before writing. A character or prop that only has to appear in the shot is a spawnable instead (`spawnables[]`) |
| No background route for animated lens values: the component binding and its property tracks come from `create_camera` | static lens on the spawnable template (`Editor.set_template_lens`); animation through the UI workflow. Do not reach the component with a dotted path from the actor binding: [it crashes the editor](#crash-a-property-path-through-an-object-pointer-isolated-2026-11-25) |
| `set_camera_cut_binding` raises the known pre-write "call() takes at most 0 arguments" | Stay on official MCP: `get_binding_id` + `ObjectTools.set_properties/get_properties` for the complete `cameraBindingId`; implemented by `Editor.bind_camera_cuts` |
| No specialized getter reads a camera cut's camera | Official MCP `ObjectTools.get_properties` reads `cameraBindingId`, including binding resolution space (`sequence_inspect.py`) |
| No setter for a shot/sub section's sequence | `ObjectTools.set_properties` on `subSequence` with readback (`Editor.add_shot_section`) |
| Missing binding internal name/parent/template class, skeletal animation or one-sided range getters in audited schema | `sequence_inspect.py` reads these metadata gaps with stock Python when Remote Execution is enabled; otherwise it reports `metadata_unavailable` and keeps the MCP structure. No timeline is opened |
| No general render tool in audited schema | `sequence_render.py` uses deprecated `unreal.SequencerTools.render_movie` only with explicit capture UI opt-in; MRQ/MRG is a separate pipeline requiring current official API/plugin discovery and its own acceptance |
| Legacy capture defaults to 24 fps and starts cold | set `settings.use_custom_frame_rate` / `custom_frame_rate` to the sequence rate; render pre-roll frames before the wanted frame (motion blur and TAA otherwise smear a single cold frame) |
| Render completion callback never fires | retain `OnRenderMovieStopped`; require a successful callback AND fresh, decoded expected-size PNGs under the run's unique token directory. Without a callback, report unknown completion and inspect activity before starting another capture |
| Python key times | `key.get_time(unreal.MovieSceneTimeUnit.DISPLAY_RATE)` for display-rate frames |
| `set_evaluation_type` sets the opposite value; `set_clock_source` sets RelativeTimecode for `TIMECODE`, Timecode for `CUSTOM`, Tick for anything unknown; both return true (verified 2026-11-30, the name tables in the toolset source are shifted) | `Editor.set_evaluation_type` / `set_clock_source`: documented name first, readback, working argument, old value restored on failure; `Editor.call` refuses the raw tools. PlayEveryFrame and Custom clocks have no route |
| No tool writes an event trigger's keys or binds an event to a director-Blueprint function; the director Blueprint and the event channel are not visible to ObjectTools | none over MCP: keyed events are authored in Sequencer by the user and checked in PIE; the inspector reports each event track |
| A shot section's `timeScale` (a time-warp variant) cannot be written through ObjectTools | set in Sequencer; `sequence_inspect.py` reports a non-1.0 scale |
| No tool sets a shot's start offset | ObjectTools `parameters.startFrameOffset` in the shot's tick resolution (`Editor.set_shot_offset`) |
| No tool creates or configures the game's sequence player | a `LevelSequenceActor` Blueprint with ObjectTools on its class defaults (`Editor.create_player`) |

## Playback settings (verified 2026-11-30)

Run in the disposable project without opening a timeline: two shots and a master
with a 15-frame offset on its second shot, `playback` (frame locked, tick,
restore state on 3 sections) and a player Blueprint, 58 calls for the master in
18.7 s throttled. Every value read back, the player's graph (custom event,
`SequencePlayer`, `BindEventtoOnFinished`, `Play`) built and compiled, and the
inspector flagged a Keep State fade only when no restoring player was given. Not
run in PIE. Details: [playback control](playback-control.md).

## Crash: a property path through an object pointer (isolated 2026-11-25)

A property track whose path steps through an object or component pointer
corrupts memory and crashes the editor. Never create one. Four crashes on UE
5.8.4 CL 58902052, three of them reproduced on purpose in a disposable project,
with a `MovieSceneFloatTrack` on a camera **actor** binding and
`set_property_name_and_path(track, "CurrentFocalLength", "CameraComponent.CurrentFocalLength")`.

- **Symptom:** the focal length never changes, and the editor dies with
  `EXCEPTION_ACCESS_VIOLATION reading address 0xffffffffffffffff` when the
  sequence closes. Opening the sequence is enough; no explicit evaluation is
  needed. Stack, resolved from the DLL export tables: `AActor::Modify` <-
  `UWorld::DestroyActor` <-
  `UMovieSceneSpawnableActorBindingBase::DestroySpawnedObjectInternal` <- ... <-
  `FMovieSceneSpawnRegister::CleanUp` <- `FSequenceInstance::Finish` <-
  `close_level_sequence`.
- **Cause (engine source):** `ResolvePropertyRecursive` in
  `TrackInstancePropertyBindings.cpp` follows a dotted path through struct and
  array properties only. At an object property it takes the final "probably a
  final float/integer" branch, records that property as the leaf and ignores the
  rest of the path. The track then writes its key values into the pointer field
  itself (here the actor's `CameraComponent`). Destroying the spawned actor
  reads the overwritten pointer through `GetDefaultAttachComponent()`.
- **Not the cause** (each opened, evaluated, closed, reopened, closed and
  deleted without a crash): cameras and `SkeletalMeshActor`s spawned from class
  default objects, camera cuts, lens and mesh written on spawnable templates, a
  skeletal animation section, audio and event sections, component reads on the
  spawned actor, a float track on the actor's own `CustomTimeDilation`, and all
  of these together. A camera made by `create_camera` crashes the same way once
  it has the dotted-path track.
- **Rule:** a property track goes on the binding that owns the property (the
  component binding for component properties), and a dotted path may pass
  through struct properties only (`FocusSettings.ManualFocusDistance`).
  `Editor.call` refuses any dotted `property_path`;
  `Editor.set_struct_property_path` is the explicit route for a verified struct
  path.
- A sequence that already contains such a track must not be opened: delete the
  track through the explicit-reference tools (`remove_track`) first.

Crash-prone experiments belong in a disposable project, never in the user's
project. A crash also leaves the editor's autosaved copies of unsaved test
assets under `Saved/Autosaves` and a restore entry in `PackageRestoreData.json`;
remove both while the editor is closed.

## Editor-side side effects

`open_sequence` opens the Sequencer tab in the user's editor and evaluating
moves possessed actors; restoration must be checked, especially after events or
custom completion modes. Closing a tab alone does not prove gameplay state
restoration.

- **A possessed skeletal actor keeps `AnimationCustomMode`.** After a UI build
  or any evaluation of a sequence with an animation track on a level
  `SkeletalMeshActor`, its `SkeletalMeshComponent0.animationMode` stayed
  `AnimationCustomMode` once the timeline was closed (4 of 4 times, 2026-11-30;
  transforms were restored). The level is not always marked dirty, so a later
  save keeps it. Read it with ObjectTools after the session, compare with the
  class default
  (`/Script/Engine.Default__SkeletalMeshActor.SkeletalMeshComponent0`,
  `AnimationBlueprint`) or the value read before, and write it back before
  saving the level.
- **Looking through the shot.** In a UI workflow, `set_camera_lock(true)` locks
  the level viewport to the camera cuts and gives it the cine camera's lens: a
  `CaptureViewport` after `set_playhead_frame` + `force_evaluate` returns the
  shot as framed (its `cameraFOV` matched every lens, 14 to 135 mm), with
  spawnables. It does not show the fade track, and editor-only camera meshes and
  sprites (PlayerStart) are visible. Unlock and restore the timeline afterwards.
  This is a framing check, not a render. `capture.py`/`capture_viewport` without
  a pose now read the current camera with `GetCameraTransform` first;
  `CaptureViewport` refuses a call without a pose. `create_level_sequence`
  deletes an existing asset at the path. Use a candidate; `--replace` requires a
  distinct saved backup (`--backup-path` plus `--save`) and refuses the
  currently open asset. Save only the intended packages under the task's
  authorization. Structural reads do not prove evaluated or runtime behavior;
  see [runtime acceptance](runtime-acceptance.md).
