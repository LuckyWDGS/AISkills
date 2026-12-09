# Shot plan format

`scripts/sequence_plan_apply.py` builds one Level Sequence from a JSON plan.
Validate first (no flag). `--execute --project <Project>` builds in the
background: no timeline is opened. Times are seconds (`time`, `start`, `end`,
`seconds`) or display-rate frames (`frame`, `start_frame`, `end_frame`); the
tool converts seconds with the sequence fps.

Use a new candidate path for builds. Replacing a saved asset requires
`--replace --backup-path /Game/.../LS_Backup --save`; a backup must be duplicated,
saved and verified before the original is deleted. Rebuilding the currently
open sequence is refused to preserve the user's session.

One plan per shot, then one for the master
([naming and layout](cinematic-delivery-standards.md#2-naming-and-layout)).

```json
{
  "sequence": {"path": "/Game/Cinematics/SEQ010_Intro/Shots/LS_SEQ010_Intro_SH0010", "fps": 30, "seconds": 8},
  "cameras": [
    {"id": "A_Wide", "label": "CAM_SH0010_A_Wide", "focal": 24, "aperture": 4.0, "interpolation": "cubic",
     "keys": [{"time": 0, "location": [-800, -600, 450], "look_at": "Hero", "focus": "auto"},
              {"time": 4, "location": [-500, -700, 380], "look_at": "Hero"}]},
    {"id": "B_Close", "label": "CAM_SH0010_B_Close", "aim": "pivot", "focal": 85, "focus": 160,
     "keys": [{"time": 3, "location": [200, -150, 180], "look_at": "Hero"},
              {"time": 8, "location": [120, -90, 170], "rotation": [-8, 140, 0]}]}
  ],
  "shots": [
    {"camera": "A_Wide", "start": 0, "end": 3},
    {"camera": "B_Close", "start": 3, "end": 8}
  ],
  "spawnables": [
    {"id": "Hero", "label": "CHAR_SH0010_Hero", "aim_height": 120,
     "skeletal_mesh": "/Game/Characters/Hero/SK_Hero",
     "keys": [{"time": 0, "location": [0, 0, 0], "rotation": [0, 90, 0]}, {"time": 8, "location": [300, 0, 0]}],
     "animation": {"asset": "/Game/Characters/Hero/Anims/AS_Walk", "start": 0, "end": 8}},
    {"id": "Crate", "label": "PROP_SH0010_Crate", "static_mesh": "/Game/Props/SM_Crate",
     "keys": [{"time": 0, "location": [300, 150, 50]}]}
  ],
  "audio": [{"asset": "/Game/Audio/SW_Sting", "start": 3, "end": 5}]
}
```

```json
{
  "sequence": {"path": "/Game/Cinematics/SEQ010_Intro/LS_SEQ010_Intro_Master", "fps": 30},
  "subsequences": [
    {"sequence": "/Game/Cinematics/SEQ010_Intro/Shots/LS_SEQ010_Intro_SH0010", "start": 0, "end": 8},
    {"sequence": "/Game/Cinematics/SEQ010_Intro/Shots/LS_SEQ010_Intro_SH0020", "start": 8, "end": 14, "offset": 0.5}
  ],
  "fade": [{"time": 0, "value": 1.0}, {"time": 0.5, "value": 0.0}],
  "playback": {"evaluation": "with_sub_frames", "clock": "tick", "completion": "restore_state"},
  "player": {"path": "/Game/Cinematics/SEQ010_Intro/Blueprints/BP_SEQ010_Intro_Player",
             "disable_movement": true, "disable_look": true, "hide_hud": true, "loop": 0,
             "finish": "restore_state"}
}
```

## Contents

- [Fields](#fields)
- [Build modes](#build-modes)
- [Output](#output)
- [Not in the plan (use MCP tools directly)](#not-in-the-plan-use-mcp-tools-directly)

## Fields

**sequence** - `path` (`/Game/...`; a name without the `LS_` prefix is a
`naming` warning), `fps` (default 30), `seconds` or `end_frame` (playback end,
exclusive); without them the last shot's or sub-sequence's end is used. Rates
accept integers, decimals, `"30000/1001"`, or
`{"numerator":24000,"denominator":1001}`. Decimals remain exact decimals;
`29.97` is `2997/100`, not NTSC. Seconds use rational conversion to frames.
Boundary keys may sit at `end_frame` for interpolation, but runtime samples of
spawnables must remain inside the playback range (`end_frame-1` is visible).

**cameras[]** - each becomes a spawnable cine camera.
- `id` (required, unique; also the binding tag), `label` (Sequencer display name).
- `interpolation`: `cubic` (default), `linear`, `constant`, `break`, or `""`
  (smart auto).
- `aim`: where a `look_at` label points: `bounds` (default, the actor's bounds
  centre) or `pivot`.
- `focal`, `focus`, `aperture` on the camera are the lens of the first key
  unless that key overrides them.
- `keys[]`: `time`/`frame`, `location` [x, y, z] cm, and either `rotation`
  [pitch, yaw, roll] deg or `look_at` (actor label or [x, y, z]); `focal` mm,
  `focus` cm or `"auto"` (distance to the look-at point), `aperture` f-stop.
  Consecutive yaws are unwrapped so cubic keys never spin the long way round.
- `look_at` / `focus: "auto"` resolve from the target's build-time bounds/pivot
  snapshot. They do not create a live tracking constraint. For moving subjects,
  animate the camera/focus or use a separately verified tracking route. Sampling
  traces from the actual camera to the target's current evaluated bounds/pivot.

**spawnables[]** - characters and props that exist only in the sequence
(background build).
- `id` (required, unique among cameras and spawnables; also the binding tag), `label`.
- Exactly one of `skeletal_mesh` (a `SkeletalMeshActor`, in a `Characters`
  folder) or `static_mesh` (a `StaticMeshActor`, in a `Props` folder): the mesh
  asset path, written on the spawnable's template and read back.
- `keys[]`: `time`/`frame`, `location` [x, y, z] (required on every key),
  optional `rotation` [pitch, yaw, roll]; `interpolation` defaults to `linear`.
- `animation` (skeletal only): `asset`, `start`, `end`. The asset must suit the
  mesh's skeleton; nothing checks that.
- `aim_height`: cm added to Z when a camera's `look_at` names this spawnable (a
  character's pivot is at its feet). A camera `look_at` with a spawnable `id`
  aims at where the plan puts it at that key's frame, so a camera can follow a
  moving character; the same snapshot rule applies.

**audio[]** - sound sections on one audio track: `asset`, `start`, optional
`end` (default: the sequence end).

**shots[]** - camera cuts inside this sequence: `camera` (id), `start`, `end`.
Shots must not overlap; gaps are warnings (the game camera shows through).

**subsequences[]** - a master's shot track: `sequence` (`/Game/...` Level
Sequence that already exists), `start`, `end` in the master's time. Overlaps are
errors, gaps warnings. A plan with both `shots` and `subsequences` gets a
`mixed_master` warning: the master's own cuts take the view from the shots'
cameras.
- `offset` (seconds) or `offset_frame`: start the shot that far into its own
  sequence (a trim at the head). The builder converts it to the shot's tick
  resolution, which is the unit of the section's `startFrameOffset`, and reads
  it back. An offset that skips the whole shot is refused before any write
  unless `loop` is true.
- `loop`: let the shot section loop its sequence when the section is longer than
  the shot.

**playback** - how the sequence plays and ends; every value is written and read back.
- `evaluation`: `with_sub_frames` (engine default) or `frame_locked`.
- `clock`: `tick` (honours game pause and time dilation), `platform`, `audio`,
  `relative_timecode`, `timecode`. Anything but `tick` is a
  `clock_ignores_pause` warning. Only the root sequence's clock is used: set it
  on the master (`clock_on_shot` warning otherwise). `play_every_frame` and
  `custom` have no MCP route.
- `completion`: one "When Finished" for every section of this sequence, the
  spawn sections included: `restore_state` puts animated properties back and
  removes spawned objects at the end, `keep_state` leaves them (a faded screen
  stays faded, a spawned camera stays), `project_default` defers to the
  sequence's default (Restore State in `BaseEngine.ini` unless the project
  changed it).

**player** - a Blueprint subclass of `LevelSequenceActor` that plays this
sequence with these settings. The game places it in a level or spawns it, and
starts it (auto play, or a trigger that calls `Play` on its `SequencePlayer`).
Nothing is placed in a level; an existing asset is never overwritten. Give it to
the master plan (`player_on_shot` warning otherwise).
- `path` (`/Game/...`, named `BP_<SeqCode>_<Name>_Player`, in the sequence's
  `Blueprints` folder).
- `auto_play`, `random_start`, `disable_movement`, `disable_look`,
  `hide_player`, `hide_hud`, `disable_camera_cuts`, `pause_at_end`, `replicate`:
  true or false.
- `loop`: 0 plays once, n repeats n more times, -1 loops forever. `play_rate`:
  speed multiplier. `start_offset`: seconds into the playback range.
- `finish`: `restore_state` or `keep_state` forces that mode on every section
  still active when the sequence ends (sections that end earlier keep their
  own); `none` leaves them alone. Unset fields keep the engine defaults (no auto
  play, play once, rate 1, nothing disabled).

**actors[]** - level actors bound as possessables, by exact label (UI builder
only; a plan cannot combine `actors` with `spawnables`).
- `keys[]`: `time`/`frame` with `location` (world) or `offset` (from the actor's
  current location) and optional `rotation`. Unkeyed channels hold the actor's
  current transform.
- `animation`: skeletal actors only: `asset` (`/Game/...` AnimSequence), `start`, `end`.

**fade[]** - sequence fade track keys: `time`/`frame`, `value` (1 = black, 0 = clear).

## Build modes

| | Background (default) | `--allow-editor-ui` |
| --- | --- | --- |
| Opens Sequencer | never | yes, and restores the previous idle timeline |
| Cameras | `add_spawnable_from_instance`, renamed, tagged with `id`, in a `Cameras` folder | `create_camera` |
| Camera keys | all transform keys in ProgrammaticToolset scripts (300 keys each) | one call per key |
| Lens | static: the first key's `focal`/`focus`/`aperture` on the spawnable template, read back | keyed on the component's property tracks |
| `spawnables[]` | `add_spawnable_from_instance`, mesh on the template, tag, folder, batched keys, animation section | refused before any write |
| `actors[]` | refused before any write (`background_unsupported`) | bound and keyed |
| Lens values that change between keys | refused before any write (`background_unsupported`) | keyed |
| `shots`, `fade`, `audio`, `subsequences` | yes | yes |
| `playback`, `player` | yes, after every track exists | yes, after the timeline is closed again |

Validation without `--execute` lists the `background_unsupported` items as
warnings so the plan can be changed, or the UI workflow requested from the user,
before the editor is touched. `--unthrottle` (background only) turns the
editor's background CPU throttle off for the build and back on afterwards; the
preference is global and written to disk at once, so use it with the user's
consent ([call cost](sequencer-mcp-toolsets.md#call-cost)). `--no-batch` writes
keys one call at a time.

## Output

`--out <dir>` writes `apply-report.json`: `mode`, binding GUIDs per camera and
actor, resolved keys (rotation and focus filled in), per camera its `tag`,
`template` and read-back `lens` in a background build, per spawnable its `tag`,
`template`, read-back `mesh`, keys and animation section, `audio` sections,
camera-cut sections and whether each is bound, `subsequences` (with
`offset_frames`, `offset_ticks` and `loop` where set), fade channel, `playback`
(each setting's value, whether it changed and which argument produced it; how
many sections got the completion mode), `player` (its Blueprint, sequence and
read-back settings), `keys` (count and scripts), `throttle`
(before/changed/restored), `seconds` and the number of MCP calls.
`sequence_sample.py --apply-report` checks the built sequence against those
resolved keys with UI opt-in. Focus checks require Manual focus mode, not merely
a stored ManualFocusDistance value. Empty checks are collected data, not
success. Fade values, animation/event execution and game camera/input
restoration need the [runtime cases](runtime-acceptance.md).

## Not in the plan (use MCP tools directly)

Event tracks (an event track and its sections can be created, but neither their
key times nor the director-Blueprint function they call can be written over MCP:
see [playback control](playback-control.md#events)), Control Rig animation
(`SequencerControlRigTools`), FBX import (`SequencerImportExportTools`),
conditions, markers and extra folders. See
[tools the helpers do not call](sequencer-mcp-toolsets.md#tools-worth-knowing-that-the-helpers-do-not-call).
Inspect the result the same way. The player's Blueprint logic (a trigger,
`OnFinished`) is built with `unreal-engine-mcp`'s `blueprint_build.py`
([recipe](playback-control.md#starting-and-stopping-it-from-blueprint)).
