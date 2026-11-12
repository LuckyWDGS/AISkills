# Sequencer in UE 5.9 Preview

Live checked on 5.9.0 Preview, CL 60351404. These are background asset-editing
results from an isolated test project; no timeline was opened and no PIE,
gameplay camera, event or Movie Render Queue acceptance test was run.

The second pass added read-only rig hierarchy, native reference keys, four
Sequence Validator rules, and official Python MRQ queue / MRG topology reads.
Read the shared [audio / media / rig / MRQ reference](../../unreal-engine-mcp/references/ue-5.9-audio-media-tools.md)
and [validator boundaries](../../unreal-engine-mcp/references/ue-5.9-dataflow-data-tools.md)
for those operations. No rig keying, playback or rendering was validated.

## Discover the new owners

The 5.8 `SequencerTools` / keyframing namespaces are not the 5.9 API contract.
Discover these live toolsets and describe each called tool:

| Task | 5.9 owner and useful tools |
|---|---|
| Create an asset, inspect the active timeline | `LevelSequenceEditorBlueprintLibrary.CreateLevelSequence`, `GetCurrentLevelSequence` |
| Rates, ranges, tracks and bindings on an explicit sequence | `MovieSceneSequenceExtensions` |
| Sections on an explicit track | `MovieSceneTrackExtensions` |
| Numeric channel/key identity, key values and curve evaluation | `MovieSceneSectionExtensions` |
| Binding tracks and names | `MovieSceneBindingExtensions` |
| Camera-cut binding | `MovieSceneSectionExtensions.SetCameraCutBinding` (schema found; not tested in this pass) |
| Active timeline, playback and UI | `LevelSequenceEditorSubsystem`; many methods still require an open Sequencer |
| Control Rig | Discover `ControlRigSequencerEditorLibrary` and `ControlRigTools`; presence does not validate a particular rig operation |

Use the sibling MCP client's plural discovery support. Native names use PascalCase
and arguments use names such as `sequence`, `startFrame`, `trackType` and `inTime`.
Do not mechanically capitalize old arguments or pass an old helper's schema.

## Verified background chain

The following native MCP operations succeeded without an open timeline:

1. `CreateLevelSequence(packagePath, assetName)` created a candidate at a new
   path; collision behavior was not tested. Asset metadata stored a Chinese
   description and stable module ID through `AssetToolset.UpdateMetadataTags`.
2. `SetDisplayRate` and `GetDisplayRate` round-tripped `30000/1001` exactly.
   `SetPlaybackRange(startFrame=0, endFrame=120)` read back an exclusive end of 120.
3. `AddTrack` created a `MovieSceneFadeTrack`, then `AddSection` created a section
   owned by that track. `SetRange` explicitly bounded it to `[0,120)`.
4. `GetNumericChannels` returned the float channel named `None` and its complete
   identity: section reference, channel type, physical index and name.
5. `AddFloatKey` authored linear keys at display frames 0→0 and 60→1.
   `GetKeys` returned two live key identities; `GetFloatKeyValue` read 0 and 1.
   `EvaluateChannelKeys` sampled frames 0 through 60; frame 30 evaluated to 0.5.
6. `GetCurrentLevelSequence` was null before and after. `AssetToolset.SaveAsset`
   saved only the candidate, then `IsDirty` returned false.

Pass returned numeric channel/key descriptors back unchanged. A key handle is a
live opaque identity, not a stable index. Reacquire descriptors after destructive
edits, reloading or restarting. `GetKeys` includes keys outside the section range;
range checks remain necessary. `AddFloatKey.inTime` defaults to display-rate
frames; use the discovered `timeUnit` when tick-resolution frames are intended.

Curve evaluation proves authored curve data. It does not prove runtime fades,
the active game camera, spawned actors or cleanup after Stop/Skip/Abort.

## Background spawnable gap remains

On this build, `LevelSequenceEditorSubsystem.AddSpawnableFromClass` with an
explicit sequence and `CineCameraActor` while no timeline was open returned:

```json
{"bindingId":"00000000-0000-0000-0000-000000000000","sequence":null}
```

`MovieSceneSequenceExtensions.GetBindings` then returned an empty array. Treat
this as a failed write, even though MCP did not set `isError`. Do not build tracks
on that proxy, retry by opening UI, or claim that 5.9 fixes the 5.8 limitation.
Inspect a public background API via 5.9 `PythonScriptingTools` for this exact gap
if the task needs it. The existing `background_compat.py` 5.8.4 build allowlist
was not broadened by this test.

## Existing helper scope

The bundled plan builder, inspector, sampler and render helpers retain their
5.8 tool contracts unless individually ported and exercised. The shared transport's
5.9 discovery support does not make every high-level helper compatible. For a
5.9 task use the native explicit-asset route above and the official Python toolset
for verified gaps. Keep the existing UI authorization gates in place.

No 5.8 editor regression was performed by this 5.9 pass. Save/compile, curve data,
PIE runtime and final rendered image acceptance are separate results.
