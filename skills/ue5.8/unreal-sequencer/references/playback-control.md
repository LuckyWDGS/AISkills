# Playback control and scheduling (UE 5.8.4, verified 2026-11-30)

Building a sequence is half the job. The game also needs something that plays
it, a moment to start it, settings for how it plays, and a defined state when it
ends. This page covers those parts and what Epic's MCP tools can and cannot do
for each. Everything marked "live" was run in a disposable UE 5.8.4 project (CL 58902052)
without opening a timeline.

| Layer | What it decides | Route | Status |
| --- | --- | --- | --- |
| Player | which sequence, auto play, loops, rate, start offset, input/HUD, finish override, replication | plan `player{}` -> `Editor.create_player` (a `LevelSequenceActor` Blueprint, ObjectTools on its class defaults) | live |
| Trigger | when it starts, what happens when it stops | Blueprint graph on the player through `blueprint_build.py` | live (built and compiled; not run in PIE) |
| Sequence | evaluation type, clock | plan `playback{}` -> `Editor.set_evaluation_type` / `set_clock_source` | live; Epic's setters are wrong, the wrappers are not |
| Sections | "When Finished" (Keep / Restore State) | plan `playback.completion` -> `Editor.apply_completion` | live |
| Shots | start offset into the shot, loop | `subsequences[].offset` / `loop` -> `Editor.set_shot_offset` | live; time scale is not writable |
| Events | gameplay calls at given frames | track and sections only | **gap**: keys and endpoints cannot be written |
| Conditions | whether a track/section evaluates at runtime | `SequencerConditionTools` + ObjectTools on the condition | live |
| Editor timeline | play, pause, scrub, speed, loop in Sequencer | `SequencerTools` playback tools | UI only (needs the open timeline) |

`sequence_inspect.py --player <BP>` reads all of it back and lints it.

## Contents

- [The player](#the-player)
- [Starting and stopping it from Blueprint](#starting-and-stopping-it-from-blueprint)
- [Sequence settings: evaluation type and clock](#sequence-settings-evaluation-type-and-clock)
- [How it ends](#how-it-ends)
- [Shots inside a master](#shots-inside-a-master)
- [Events](#events)
- [Conditions](#conditions)
- [Editor timeline controls](#editor-timeline-controls)
- [Checking it](#checking-it)
- [Running it](#running-it)

## The player

A Blueprint subclass of `LevelSequenceActor` carries the playback settings as
class defaults. It needs no level edit:
`BlueprintTools.create(asset_type=/Script/LevelSequence.LevelSequenceActor)`,
then `ObjectTools.set_properties` on the Blueprint (which resolves to its class
default object), `compile_blueprint`, `get_properties`. The plan's `player{}`
does exactly that ([fields](shot-plan.md#fields)); an existing player is never
overwritten, because it may already be placed and referenced.

Properties that matter (the full list comes from `ObjectTools.list_properties` on
`/Script/LevelSequence.Default__LevelSequenceActor`):

- `levelSequenceAsset`: the master, never a single shot.
- `playbackSettings`: `bAutoPlay`, `loopCount.value` (-1 forever, 0 once),
  `playRate`, `startTime` (seconds), `bRandomStartTime`,
  `bDisableMovementInput`, `bDisableLookAtInput`, `bHidePlayer`, `bHideHud`,
  `bDisableCameraCuts`, `bPauseAtEnd`, `finishCompletionStateOverride` (`None` /
  `ForceKeepState` / `ForceRestoreState`), `tickInterval`. A partial struct is
  fine: the rest keeps its values.
- `cameraSettings` (aspect ratio constraint), `bReplicatePlayback`, `bindingOverrides`.

There is no `bRestoreState` in UE 5.8: restoring the level after a cutscene is
the sections' "When Finished" plus `finishCompletionStateOverride`
([how it ends](#how-it-ends)).

Placing the player in a level (`SceneTools.add_to_scene_from_class` with the
Blueprint's generated class) dirties that level. Do it only when the user asks,
in the level they name.

## Starting and stopping it from Blueprint

The node catalog has the whole player API under `Sequencer|播放器|...` in a
Chinese editor (`Sequencer|Player|...` style ids in English; list them with
`blueprint_build.py find <BP> --graph EventGraph --filter <name>`):

- Control: `Play`, `PlayReverse`, `PlayLooping`, `PlayTo`, `Pause`, `Stop`,
  `StopatCurrentTime`, `GotoEndandStop`, `Scrub`, `SetPlaybackPosition`,
  `SetPlayRate`, `SetPlayRange(Frames)`, `ChangePlaybackDirection`, `IsPlaying`,
  `IsPaused`, `GetCurrentTime`, `GetDuration`.
- Events: `BindEventtoOnFinished`, `...OnStop`, `...OnPlay`, `...OnPause`,
  `...OnPlayReverse`, `...OnCameraCut` (and `Assign` / `Unbind` variants).
- Bindings at runtime: `SetBindingbyTag`, `AddBindingbyTag`, `FindBindingbyTag`,
  `ResetBindings`. The builder tags every camera and spawnable with its plan
  `id`, so a tag is the handle a game uses to swap in its own actor.
- Spawning a player in code: `CreateLevelSequencePlayer`. The actor's own player
  is the variable getter `变量|回放|获取SequencePlayer` on a
  `LevelSequenceActor` Blueprint.

Built and compiled live on the player Blueprint (wires read back on both ends):

```json
{"blueprint": "/Game/Cinematics/SEQ010_Intro/Blueprints/BP_SEQ010_Intro_Player", "graph": "EventGraph",
 "nodes": [{"id": "start", "event": "PlayCinematic", "pos": [0, 0]},
           {"id": "player", "type_id": "变量|回放|获取SequencePlayer", "pos": [0, 200]},
           {"id": "bind", "type_id": "Sequencer|播放器|BindEventtoOnFinished", "pos": [320, 0]},
           {"id": "play", "type_id": "Sequencer|播放器|Play", "pos": [680, 0]},
           {"id": "finished", "event": "OnCinematicFinished", "pos": [0, 420]},
           {"id": "log", "type": "PrintString", "pos": [320, 420], "values": {"InString": "SEQ010 finished", "bPrintToScreen": "false"}}],
 "wires": [["start.then", "bind.execute"], ["player.SequencePlayer", "bind.self"],
           ["finished.OutputDelegate", "bind.Delegate"], ["bind.then", "play.execute"],
           ["player.SequencePlayer", "play.self"], ["finished.then", "log.execute"]]}
```

The bind node's delegate input is `Delegate`, not `Event`. In a real feature the
finished handler restores what the gameplay side changed and logs through the
`DebugLog` path of the
[Blueprint delivery standards](../../unreal-engine-mcp/references/blueprint-delivery-standards.md).
At the natural end the player stops (`OnStop`) and then broadcasts `OnFinished`;
with `pause_at_end` it pauses instead (`OnPause`, then `OnFinished`); an
explicit `Stop` fires `OnStop` only (`MovieSceneSequencePlayer.cpp`). Put
cleanup that must run on every exit in `OnStop` (and in `OnFinished` too when
`pause_at_end` is on, since no stop happens then), and what belongs to a
completed cutscene in `OnFinished`. That the graph compiles is not proof that it
plays: run
[SEQ.Gameplay.Exit](runtime-acceptance.md#seqgameplayexit--play-finish-stop-skip-and-abort).

## Sequence settings: evaluation type and clock

Epic's `set_evaluation_type` and `set_clock_source` map names to the wrong enum
values and return `true` whatever happens (measured, and visible in the
toolset's source):

| Argument | `set_evaluation_type` sets | | Argument | `set_clock_source` sets |
| --- | --- | --- | --- | --- |
| `FRAME_LOCKED` | WithSubFrames | | `TICK`, `PLATFORM`, `AUDIO` | as named |
| `WITH_SUB_FRAMES` | FrameLocked | | `TIMECODE` | RelativeTimecode |
| anything else | FrameLocked | | `CUSTOM` | Timecode |
| | | | `RELATIVE_TIMECODE`, anything else | Tick |

PlayEveryFrame and Custom cannot be set at all. `Editor.call` refuses the raw
tools; `Editor.set_evaluation_type` / `set_clock_source` try the documented name
first (so a fixed engine still works), read the value back, try the working
argument, and put the old value back if neither works. The getters are correct.
`ObjectTools` cannot reach `evaluationType` / `clockSource` (they are not
editable properties), so there is no second route.

- **Clock:** `Tick` follows the world clock, so it pauses with the game and
  honours time dilation; `Platform`, `Audio` and the timecode clocks keep
  running while the game is paused. Only the root sequence's clock is used; a
  shot's clock is ignored inside a master. New sequences take the project
  setting Level Sequence > Default Clock Source (engine default Tick), but
  sequences created in the disposable project came out as Platform: read it, do
  not assume it.
- **Evaluation:** `WithSubFrames` (default) evaluates between frames;
  `FrameLocked` snaps to whole display frames, which matters for frame-accurate
  effects and some network setups.

## How it ends

Each section has a "When Finished" (`completionMode` in `evalOptions`): **Keep
State** leaves what it animated as it was on the last frame, **Restore State**
puts it back, **Project Default** uses the sequence's `DefaultCompletionMode`
(`RestoreState` for Level Sequences in `BaseEngine.ini`). The player's
`finishCompletionStateOverride` forces one mode on the sections **still active
when the sequence ends**; a section that ended earlier keeps its own. Keep State
is a problem where it outlives the sequence:

- a fade track: the screen stays black;
- a spawn track: the spawned camera or character stays in the level;
- a camera cut track: the view can stay on the sequence's camera;
- a level actor (possessable): the door stays open, the character stays where
  the sequence left it.

`sequence_inspect.py` reports each of these as `keep_state` unless the player
given with `--player` forces Restore State on a section that runs to the end.
`playback.completion` sets one mode on every section of a sequence (spawn
sections included); set individual sections with `Editor.set_completion_mode`
when they need different modes.

## Shots inside a master

A shot section's `parameters` hold `startFrameOffset`, `endFrameOffset`, `bCanLoop`,
`firstLoopStartFrameOffset`, `timeScale` and `hierarchicalBias`.

- `startFrameOffset` is counted in the **shot sequence's tick resolution**, not
  in frames: 15 frames at 30 fps and 24000 ticks is 12000.
  `Editor.set_shot_offset` converts and reads back; the plan's
  `subsequences[].offset` uses it.
- `timeScale` is a time-warp variant
  (`EMovieSceneTimeWarpType::FixedPlayRate(PlayRate=1.000000)`); writing it
  through ObjectTools fails. A shot that plays at another speed is set in the
  UI; the inspector reports it (`shot_time_scale`).

## Events

An event track and its trigger or repeater sections can be created, and the
track's settings can be read and written through ObjectTools: `eventPosition`
(`AtStartOfEvaluation`, `AtEndOfEvaluation`, `AfterSpawn`),
`bFireEventsWhenForwards`, `bFireEventsWhenBackwards` (whether skipping over a
key fires it). That is all:

- A trigger section's keys live in its event channel, which ObjectTools cannot
  see and the keyframing tools do not handle (its only channel is reported as
  `None`). No key time can be set.
- An event calls a function on the sequence's director Blueprint through
  `weakEndpoint` (a function entry or custom event node). The director Blueprint
  is not reachable over MCP.

So an event track built over MCP fires nothing. Keyed events are a Sequencer UI
task for the user; the inspector reports every event track (`event_track`)
because its content cannot be checked, and
[SEQ.Events.Once](runtime-acceptance.md#seqeventsonce--director-events-and-scrub-behavior)
checks it in PIE. When a beat must reach gameplay without the UI, end a shot on
that beat and react to its player's `OnFinished`, or drive it from the player
Blueprint.

## Conditions

`SequencerConditionTools.set_track_condition` / `set_section_condition` /
`set_track_row_condition` take a condition class path, for example
`/Script/MovieSceneTracks.MovieScenePlatformCondition`. The condition object
then appears in the track's or section's `conditionContainer`, and its own
properties are written with ObjectTools (`validPlatforms`, `bInvert`,
`bEditorForceTrue`). With `bEditorForceTrue` the condition always passes in the
editor, so an editor check proves nothing about the runtime: the inspector warns
(`condition_forced_in_editor`). `get_track_condition` returns an empty string
when there is none.

## Editor timeline controls

`play`, `pause`, `play_to`, `set_playhead_frame`, `set_playback_speed`,
`set_loop_mode`, `force_evaluate`, `set_camera_lock` drive the Sequencer tab of
the sequence open in the editor. They need the open timeline, so they belong to
a UI workflow the user asked for; they do not touch the runtime player and prove
nothing about the game. `sequence_sample.py` uses the playhead and restores the
user's speed and loop mode afterwards.

## Checking it

```powershell
python scripts/sequence_inspect.py /Game/Cinematics/SEQ010_Intro/LS_SEQ010_Intro_Master --recursive --strict --player /Game/Cinematics/SEQ010_Intro/Blueprints/BP_SEQ010_Intro_Player --project <Project> --out <session>/inspect
```

It prints the evaluation type and clock (marked ignored for shots), the "When
Finished" counts, the player's settings, shot offsets and loops, event-track
settings and conditions, and adds `clock_ignores_pause`, `keep_state`,
`player_sequence_mismatch`, `player_unreadable`, `condition_forced_in_editor`,
`event_track` and `shot_time_scale` to the lint. None of this replaces running
the sequence in the game.

## Running it

With the player placed in a saved level and its graph logging through
`PrintString` (print to log):
`EditorAppToolset.StartPIE({"bSimulate": false, "playMode": "PlayMode_InViewPort", "warmupSeconds": 1})`,
poll `LogsToolset.GetLogEntries` for the player's lines, then `StopPIE`.
Measured on a 58 s master (2026-11-30, disposable project, editor throttled so
PIE ran at 3 fps): the BeginPlay line, then `OnStop` and `OnFinished` in the
same frame 57.6 s later, in that order. The `Tick` clock keeps real time at a
low frame rate. Calling a custom event such as a skip from outside needs a
gameplay input or another actor; MCP has no tool that calls a Blueprint function
in the PIE world.
