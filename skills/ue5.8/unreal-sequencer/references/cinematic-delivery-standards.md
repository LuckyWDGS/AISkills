# Cinematic delivery standards

A sequence can build, play and lint clean while still being an unreadable
cinematic. These rules cover the parts tools cannot check alone.

## Contents

- [1. Brief before keys](#1-brief-before-keys)
- [2. Naming and layout](#2-naming-and-layout)
- [3. Shot grammar](#3-shot-grammar)
- [4. Evidence](#4-evidence)
- [5. Gameplay integration](#5-gameplay-integration)
- [6. Handoff](#6-handoff)

## 1. Brief before keys

Write it and show it before building anything longer than one shot:

- **Purpose and length:** what the player must understand or feel; total
  seconds; skippable?
- **Beats:** 3-6 lines, each with a time range.
- **Shot list:** per shot - shot number, camera id, framing
  (wide/medium/close/insert), lens (mm), move (static, push in, pull out, orbit,
  track, crane), subject (actor label), start/end, and why the cut happens
  there.
- **Subjects and staging:** which level actors are used (possessable) and which
  exist only in the sequence (spawnable); where they start and end.
- **Trigger and exit:** how the game starts it (the player Blueprint placed in
  the level with auto play, or a trigger that calls `Play` on its
  `SequencePlayer`, or `Create Level Sequence Player` in code), whether it may
  be skipped, whether input, look and HUD are locked, whether it pauses with the
  game (clock), what happens on `OnStop` and `OnFinished` (return camera, resume
  input, gameplay calls), and what must be put back afterwards ("When
  Finished").
- **Verification plan:** which frames prove which beat (sample numbers), which visual
  questions need a render.

## 2. Naming and layout

Follow the project's own convention when it has one (look at existing cinematics
first and match them). Otherwise use this layout; `sequence_plan_apply.py` warns
(`naming`) when a sequence asset does not start with `LS_`.

```text
/Game/Cinematics/<SeqCode>_<Name>/                       SEQ010_Intro: one folder per sequence
    LS_<SeqCode>_<Name>_Master                           plays the shots; fade, audio, events only
    Shots/
        LS_<SeqCode>_<Name>_SH0010                       one Level Sequence per shot
        LS_<SeqCode>_<Name>_SH0020
    Blueprints/
        BP_<SeqCode>_<Name>_Player                       LevelSequenceActor that plays the master
    Animations/   Audio/                                 only what belongs to this sequence
```

- **Codes:** sequences `SEQ010`, `SEQ020`; shots `SH0010`, `SH0020`. Step by ten
  so a shot can be inserted (`SH0015`) without renaming its neighbours.
  Zero-pad; never reuse a retired number.
- **Assets:** `LS_` Level Sequence, `BP_` Blueprint (the player is
  `BP_<SeqCode>_<Name>_Player`; a separate trigger volume is
  `BP_<SeqCode>_<Name>_Trigger`), `AS_` animation sequence, `CR_` Control Rig.
  ASCII names without spaces; Chinese belongs in display labels and comments,
  not asset names.
- **Cameras** (binding display name): `CAM_<Shot>_<Letter>_<Framing>`, for
  example `CAM_SH0010_A_Wide`, `CAM_SH0010_B_Close`. The plan's camera `id`
  (`A_Wide`) becomes the binding tag, the stable handle for later edits.
- **Inside a sequence:** cameras in a `Cameras` folder, characters in
  `Characters`, props in `Props`, effects in `FX`. Spawnables for things that
  exist only for the shot; possessables only when the real level actor must
  move.
- **One shot, one sequence.** Cameras and their camera cuts live in the shot
  sequence. The master has a shot track and nothing that takes the view; a
  camera-cut track in the master overrides the shots' cameras.
- **Rates:** every shot uses the master's display rate. A shot's playback range
  starts at 0 and equals its length; the master places it with the shot
  section's range.
- **Tests and experiments:** a single temporary root such as
  `/Game/_Temp_<Purpose>/` that repeats this layout beneath it, never saved
  unless asked, deleted afterwards (assets first, then the folder), and checked
  against a baseline taken before the first write: asset list, folder list, map
  dirty state, open editors.

## 3. Shot grammar

- Establish, then move closer: open wide (18-28 mm) to show space, go medium
  (35-50 mm) for action, close (70-135 mm) for emphasis. Long lenses compress,
  short lenses exaggerate depth.
- Keep shots readable: 2-6 s for a normal shot; under 1.5 s only for a
  deliberate hit cut.
- Move with intent and ease in and out (cubic keys); a camera that drifts
  without motivation reads as a mistake. One primary move per shot.
- Respect the 180-degree line between two subjects across cuts; cut on action or
  on a look.
- Frame subjects off-centre on thirds unless symmetry is the point; leave look
  room in front of a moving subject. Keep the subject inside the frame for the
  whole shot (sample and render the first, middle and last frame).
- Focus on the subject (`"focus": "auto"` resolves a build-time distance, not
  live tracking), wide aperture (f/1.8-2.8) only for closes; f/4-8 for wides so
  the space stays readable.
- One lens per camera is the normal case and what a background build writes. A zoom or a
  focus pull is a deliberate move that needs the UI workflow.
- Fades: 0.3-0.7 s in from black at the start, out at the end if it returns to gameplay.

## 4. Evidence

- **State first:** the opt-in `sequence_sample.py` reports evaluated transforms,
  roll, lens, manual focus and aperture where checked. Sample boundary and
  intermediate frames as relevant; matching key endpoints alone cannot detect
  cubic overshoot. Cut labels come from structure, not runtime active-camera
  observation. Report actual coverage; no checks means collected, not passed.
- **Sample the shots, not the master.** The sampler reads the bindings of the
  sequence it is given; a master only plays the shots, so its sample is empty
  and names the shot sequences to sample.
- **Background builds** are verified by structure and readback (bindings, key
  counts, cut bindings, template lens values, shot sections). That is not an
  evaluated frame: say which of the two you have.
- **Rough framing without the UI:** `sequence_preview.py` captures the level
  from the camera key poses. It shows whether the camera faces the set and
  whether the level blocks the view; it has the viewport's field of view and
  none of the sequence's spawnables, so it is not the shot.
- **Lint:** `sequence_inspect.py --strict --recursive` on the master must pass
  or each remaining finding is explained, including `metadata_unavailable` when
  Remote Execution is off.
- **Renders only for named visual questions** (framing, readability against the
  background, subject in frame, cut continuity). Name the question, render the
  frames, look, answer.
- Gameplay triggers are verified in PIE with logs (`unreal-engine-mcp` Blueprint
  delivery standards): start, finish, stop, skip and abort, input state, event
  counts and camera restoration. See
  [runtime acceptance](runtime-acceptance.md). Preserve an existing user PIE
  session and do not open a timeline for background checks.

## 5. Gameplay integration

Details and the verified tool routes: [playback control](playback-control.md).

- The game plays the master through `BP_<SeqCode>_<Name>_Player`, a
  `LevelSequenceActor` Blueprint built from the master plan's `player{}` with
  its playback settings (auto play, loops, rate, input/look/HUD locks, finish
  override). It is a clearly named Blueprint module with a Chinese frame; log
  start, stop and finish through `DebugLog`.
- Start and end in its graph: a trigger or a custom event calls `Play` on its
  `SequencePlayer`; cleanup for every exit goes on `OnStop`, what belongs to a
  completed cutscene on `OnFinished`.
- Bind level actors as possessables only when the sequence must move the real
  actor; keep cameras and props that exist only for the shot as spawnables. A
  game swaps in its own actors at runtime by binding tag (`SetBindingbyTag`);
  the builder tags every camera and spawnable.
- Leave the level as it was: there is no sequence-level "Restore State" switch
  in UE 5.8. Each section's "When Finished" decides (`playback.completion`,
  Project Default = Restore State unless the project changed it), and the
  player's `finish: "restore_state"` forces it for whatever is still active at
  the end. Keep State on a fade, a spawn, a camera cut or a level actor outlives
  the sequence; `sequence_inspect.py` flags it.
- Use the `tick` clock so the cutscene pauses with the game, unless it must keep
  running.
- Event tracks call functions on the sequence's director Blueprint. MCP cannot
  key them or bind them, so they are authored in Sequencer by the user; name
  each event after its beat, log it, and check its count in PIE.

## 6. Handoff

- Master path, fps, length; the shot table (shot sequence, frames in the master,
  cameras, lens, subject).
- Build mode per sequence (background or UI), sample results (pass/fail per key)
  where sampled, lint result, render answers with image paths.
- How it plays: the player Blueprint and its settings, the clock, "When
  Finished" per sequence, what starts it and what `OnStop`/`OnFinished` do;
  which of these ran in PIE and which were only read back.
- Open issues and what the user should check in the editor.
- Save state: list unsaved assets; save only on the user's request.
