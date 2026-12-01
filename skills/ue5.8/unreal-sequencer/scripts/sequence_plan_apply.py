#!/usr/bin/env python3
"""Build a Level Sequence from a shot plan (JSON) through Epic's Sequencer MCP toolsets.

    python scripts/sequence_plan_apply.py plan.json                              # validate and print the frame-normalized plan
    python scripts/sequence_plan_apply.py plan.json --execute --project MyGame --out <dir>            # background build
    python scripts/sequence_plan_apply.py plan.json --execute --allow-editor-ui --project MyGame --out <dir>

The plan format is in references/shot-plan.md. The default build is a background build: no timeline is
opened. It creates the sequence, spawnable cine cameras (transform keys, one static lens each, a tag and a
"Cameras" folder), camera cuts, an optional fade track and, for a master, shot sections that play other
sequences (optionally starting partway in). Keys are written in one ProgrammaticToolset script per 300 keys.
playback{} sets the evaluation type, the clock and every section's "When Finished"; player{} creates a
LevelSequenceActor Blueprint with the playback settings the game plays the sequence with. Both are read back.

Level-actor bindings (actors[]) and animated lens values act on the sequence open in Sequencer; a plan that
needs them is refused before any write unless --allow-editor-ui selects the UI builder, which only the user
may ask for. It refuses to overwrite an existing asset unless --replace, --backup-path and --save are given;
the backup is saved and checked before rebuilding. Nothing is saved unless --save is passed, which only the
user may ask for.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from sequencer_tools.plan import (  # noqa: E402
    SPAWNABLE_KINDS, background_blockers, frame_rate, look_at_targets, normalize, player_settings, resolve_camera_keys,
    spawnable_kind, spawnable_positions, static_lens, validate,
)

SCHEMA_VERSION = "sequence_plan_apply/4"
CAMERA_FOLDER = "Cameras"


def build(plan: dict[str, Any], editor: Any, *, replace: bool = False, keep_open: bool = False,
          save: bool = False, allow_editor_ui: bool = False, backup_path: str | None = None,
          unthrottle: bool = False, batch: bool = True) -> dict[str, Any]:
    from sequencer_tools.editor import object_ref

    seq_info = plan["sequence"]
    path = seq_info["path"].split(".")[0]
    rate = frame_rate(seq_info["fps"])
    report: dict[str, Any] = {"sequence": path, "mode": "editor_ui" if allow_editor_ui else "background",
                              "cameras": {}, "shots": [], "actors": {}, "spawnables": {}, "audio": [], "targets": {},
                              "subsequences": [], "fade": None, "playback": None, "player": None, "saved": False}
    if editor.call("EditorAppToolset", "IsPIERunning") is not False:
        raise RuntimeError("stop PIE before editing sequences")
    # Check the UI boundary before any asset write (including an optional backup).
    if allow_editor_ui:
        if plan.get("spawnables"):
            raise RuntimeError("spawnables[] are built in the background mode; drop --allow-editor-ui for this plan")
        state = editor.sequence_state(allow_editor_ui=True)
        opened = state.get("sequence") or {}
    else:
        blockers = background_blockers(plan)
        if blockers:
            raise RuntimeError("No verified background route for this plan: " + "; ".join(b["message"] for b in blockers)
                               + ". Change the plan, or use --allow-editor-ui when the user asked for the Sequencer UI workflow.")
        state = {}
        opened = editor.seq("get_current_sequence")          # a read: nothing is opened or focused
        opened = opened if isinstance(opened, dict) else {}
    exists = editor.asset_exists(path)
    if exists and not replace:
        raise RuntimeError(f"{path} already exists; pass --replace to rebuild it (the old asset is deleted)")
    for sub in plan.get("subsequences", []):
        if not editor.asset_exists(sub["sequence"].split(".")[0]):
            raise RuntimeError(f"sub-sequence {sub['sequence']} does not exist; build the shot sequences first")
        if sub.get("offset_frame") and not sub.get("loop"):
            inner = editor.seq("get_playback_range", sequence=object_ref(sub["sequence"].split(".")[0]))
            inner = json.loads(inner) if isinstance(inner, str) else inner
            if isinstance(inner, dict) and sub["offset_frame"] >= inner["end"] - inner["start"]:
                raise RuntimeError(f"offset {sub['offset_frame']} skips the whole of {sub['sequence']} "
                                   f"({inner['end'] - inner['start']} frames); shorten it or set loop")
    player = plan.get("player")
    if player and editor.asset_exists(player["path"]):
        raise RuntimeError(f"player {player['path']} already exists; it is never overwritten (it may be placed in a "
                           "level). Edit its playbackSettings with ObjectTools or choose a new path")
    if exists:
        if opened.get("refPath", "").split(".")[0] == path:
            raise RuntimeError("Cannot replace the currently open sequence; use a new candidate path to preserve its UI state.")
        if not backup_path or not save:
            raise RuntimeError("--replace requires a distinct --backup-path and --save for a durable backup; prefer a new candidate path.")
        editor.backup_asset(path, backup_path)
        report["backup"] = backup_path

    # look_at aims at an actor's bounds centre ("aim": "bounds", default) or its pivot ("aim": "pivot").
    positions: dict[str, dict[str, list[float]]] = {"bounds": {}, "pivot": {}}
    actors: dict[str, dict[str, str]] = {}
    for label in sorted(look_at_targets(plan) | {a["actor"] for a in plan.get("actors", [])}):
        actor = editor.find_actor(label)
        if actor is None:
            raise RuntimeError(f"no actor labelled {label!r} in the current level")
        actors[label] = actor
        positions["pivot"][label] = editor.actor_location(actor)
        positions["bounds"][label] = editor.actor_bounds_center(actor)
        report["targets"][label] = {"pivot": positions["pivot"][label], "bounds": editor.actor_bounds(actor)}
    for sid, at in spawnable_positions(plan).items():      # cameras may aim at a spawnable of the same plan
        positions["pivot"][sid] = positions["bounds"][sid] = at

    package, name = path.rsplit("/", 1)
    seq = editor.seq("create_level_sequence", package_path=package, asset_name=name)
    editor.seq("set_display_rate", sequence=seq, numerator=rate.numerator, denominator=rate.denominator)
    editor.seq("set_playback_range", sequence=seq, start_frame=seq_info["start_frame"], end_frame=seq_info["end_frame"])
    if allow_editor_ui:
        with editor.sequence_session(seq, state, keep_open=keep_open):
            populate(plan, editor, seq, positions, actors, report)
            apply_subsequences(plan, editor, seq, report, object_ref)
            editor.seq("set_playhead_frame", frame=seq_info["start_frame"])
            editor.seq("force_evaluate")
        finish(plan, editor, seq, report)
    else:
        with editor.unthrottled(unthrottle) as throttle:
            report["throttle"] = throttle
            populate_background(plan, editor, seq, positions, report, batch=batch)
            apply_subsequences(plan, editor, seq, report, object_ref)
            finish(plan, editor, seq, report)
    if save:
        report["saved"] = editor.save_asset(path)
        if report["player"]:
            report["player"]["saved"] = editor.save_asset(plan["player"]["path"])
    return report


def finish(plan: dict[str, Any], editor: Any, seq: dict, report: dict[str, Any]) -> None:
    """Everything after the tracks exist: audio, then playback settings over all sections, then the player."""
    apply_audio(plan, editor, seq, report)
    apply_playback(plan, editor, seq, report)
    apply_player(plan, editor, seq, report)


def apply_playback(plan: dict[str, Any], editor: Any, seq: dict, report: dict[str, Any]) -> None:
    """Evaluation type and clock through the read-back wrappers; one "When Finished" on every section."""
    playback = plan.get("playback") or {}
    if not playback:
        return
    result: dict[str, Any] = {}
    if playback.get("evaluation"):
        result["evaluation"] = editor.set_evaluation_type(seq, playback["evaluation"])
    if playback.get("clock"):
        result["clock"] = editor.set_clock_source(seq, playback["clock"])
    if playback.get("completion"):
        result["completion"] = editor.apply_completion(seq, playback["completion"])
    report["playback"] = result


def apply_player(plan: dict[str, Any], editor: Any, seq: dict, report: dict[str, Any]) -> None:
    """The LevelSequenceActor Blueprint the game plays this sequence with (class defaults, read back)."""
    player = plan.get("player")
    if not player:
        return
    settings, replicate = player_settings(player)
    report["player"] = editor.create_player(player["path"], seq, settings, replicate)


def apply_cuts(plan: dict[str, Any], editor: Any, seq: dict, cameras: dict[str, dict[str, Any]],
               report: dict[str, Any]) -> None:
    from sequencer_tools.editor import TRACK, short

    shots = sorted(plan.get("shots", []), key=lambda s: s["start_frame"])
    # create_camera also adds a camera cut track with one cut per new camera; replace those with the plan's shots.
    cut_track = next((t for t in editor.seq("get_tracks_on_sequence", sequence=seq) or []
                      if "MovieSceneCameraCutTrack" in t["refPath"].rsplit(".", 1)[-1]), None)
    if cut_track:
        for section in editor.seq("get_sections", track=cut_track) or []:
            editor.seq("remove_section", track=cut_track, section=section)
    if not shots:
        return
    cut_track = cut_track or editor.seq("add_track_to_sequence", sequence=seq, track_type={"refPath": TRACK["camera_cut"]})
    cuts = []
    for shot in shots:
        section = editor.seq("add_section", track=cut_track)
        editor.seq("set_section_range", section=section, start_frame=shot["start_frame"], end_frame=shot["end_frame"])
        cuts.append((section, cameras[shot["camera"]]["bindingId"]))
        report["shots"].append({"camera": shot["camera"], "start_frame": shot["start_frame"],
                                "end_frame": shot["end_frame"], "section": short(section)})
    bound = editor.bind_camera_cuts(report["sequence"], cuts)
    for shot, result in zip(report["shots"], bound):
        shot["bound"] = bool(result.get("ok"))
    if len(bound) != len(cuts) or not all(shot.get("bound") for shot in report["shots"]):
        raise RuntimeError("Camera-cut binding readback failed; candidate remains unsaved.")


def apply_fade(plan: dict[str, Any], editor: Any, seq: dict, report: dict[str, Any]) -> None:
    from sequencer_tools.editor import TRACK

    if not plan.get("fade"):
        return
    track = editor.seq("add_track_to_sequence", sequence=seq, track_type={"refPath": TRACK["fade"]})
    section = editor.seq("add_section", track=track)
    channel = (editor.key("get_channel_names", section=section) or ["None"])[0]
    for key in plan["fade"]:
        editor.add_float_key(section, channel, key["frame"], key["value"], key.get("interpolation", "linear"))
    report["fade"] = {"channel": channel, "keys": len(plan["fade"])}


def apply_audio(plan: dict[str, Any], editor: Any, seq: dict, report: dict[str, Any]) -> None:
    """Sound sections on one audio track of the sequence (explicit-sequence tools; no timeline needed)."""
    from sequencer_tools.editor import TRACK, short

    clips = sorted(plan.get("audio", []), key=lambda c: c["start_frame"])
    if not clips:
        return
    track = editor.seq("add_track_to_sequence", sequence=seq, track_type={"refPath": TRACK["audio"]})
    for clip in clips:
        end = clip["end_frame"] if clip["end_frame"] is not None else plan["sequence"]["end_frame"]
        section = editor.add_audio_section(track, clip["asset"], clip["start_frame"], end)
        report["audio"].append({"asset": clip["asset"], "start_frame": clip["start_frame"], "end_frame": end,
                                "section": short(section)})


def apply_spawnables(plan: dict[str, Any], editor: Any, seq: dict, report: dict[str, Any], rows: list[list[Any]],
                     claimed: set[str]) -> None:
    """Characters and props that exist only in the sequence: mesh on the template, transform keys, animation section."""
    from sequencer_tools.editor import TRACK, short

    folders: dict[str, Any] = {}
    for spawnable in plan.get("spawnables", []):
        kind = spawnable_kind(spawnable)
        actor_class, component, mesh_property, folder_name = SPAWNABLE_KINDS[kind]
        binding = editor.add_spawnable_from_class(seq, actor_class)
        editor.seq("set_binding_name", binding=binding, name=spawnable.get("label") or spawnable["id"])
        editor.seq("tag_binding", binding=binding, tag_name=spawnable["id"])
        if folder_name not in folders:
            folders[folder_name] = editor.seq("add_root_folder", sequence=seq, name=folder_name)
        editor.seq("add_binding_to_folder", folder=folders[folder_name], binding=binding)
        template = editor.spawnable_template(seq, actor_class, claimed)
        info = {"binding": binding["bindingId"], "tag": spawnable["id"], "kind": kind, "template": short(template),
                "mesh": editor.set_template_asset(template, component, mesh_property, spawnable[kind]),
                "folder": folder_name, "aim_height": float(spawnable.get("aim_height", 0.0)), "keys": []}
        section = editor.transform_section(binding)
        interpolation = spawnable.get("interpolation", "linear")
        for key in spawnable["keys"]:
            rotation = key.get("rotation") or [0.0, 0.0, 0.0]
            rows += editor.transform_rows(section, key["frame"], key["location"], rotation, interpolation)
            info["keys"].append({"frame": key["frame"], "location": key["location"], "rotation": rotation})
        anim = spawnable.get("animation")
        if anim:
            track = editor.seq("add_track_to_binding", binding=binding, track_type={"refPath": TRACK["skeletal"]})
            anim_section = editor.seq("add_section", track=track)
            editor.seq("set_section_animation", section=anim_section, anim_sequence_path=anim["asset"])
            editor.seq("set_section_range", section=anim_section, start_frame=anim["start_frame"], end_frame=anim["end_frame"])
            info["animation"] = {"asset": anim["asset"], "section": short(anim_section),
                                 "start_frame": anim["start_frame"], "end_frame": anim["end_frame"]}
        report["spawnables"][spawnable["id"]] = info


def apply_subsequences(plan: dict[str, Any], editor: Any, seq: dict, report: dict[str, Any], object_ref: Any) -> None:
    """Master layout: one shot track whose sections play the shot sequences (works without an open timeline)."""
    from sequencer_tools.editor import TRACK, short

    subs = sorted(plan.get("subsequences", []), key=lambda s: s["start_frame"])
    if not subs:
        return
    track = editor.seq("add_track_to_sequence", sequence=seq, track_type={"refPath": TRACK["shot"]})
    for sub in subs:
        target = object_ref(sub["sequence"].split(".")[0])
        section = editor.add_shot_section(track, target, sub["start_frame"], sub["end_frame"])
        row = {"sequence": sub["sequence"].split(".")[0], "start_frame": sub["start_frame"],
               "end_frame": sub["end_frame"], "section": short(section)}
        if sub.get("offset_frame") or "loop" in sub:
            row.update(editor.set_shot_offset(section, target, sub.get("offset_frame") or 0, sub.get("loop")))
        report["subsequences"].append(row)


def populate_background(plan: dict[str, Any], editor: Any, seq: dict, positions: dict, report: dict[str, Any], *,
                        batch: bool = True) -> None:
    """Explicit-sequence MCP tools only: nothing here opens, focuses or evaluates a timeline."""
    from sequencer_tools.editor import CINE_CAMERA, short

    cameras: dict[str, dict[str, Any]] = {}
    rows: list[list[Any]] = []
    claimed: set[str] = set()
    folder = None
    for camera in plan.get("cameras", []):
        binding = editor.add_spawnable_from_class(seq, CINE_CAMERA)
        editor.seq("set_binding_name", binding=binding, name=camera.get("label") or camera["id"])
        # find_binding_by_name misses renamed bindings; the tag is the stable handle for later edits.
        editor.seq("tag_binding", binding=binding, tag_name=camera["id"])
        folder = folder or editor.seq("add_root_folder", sequence=seq, name=CAMERA_FOLDER)
        editor.seq("add_binding_to_folder", folder=folder, binding=binding)
        interpolation = camera.get("interpolation", "cubic")
        section = editor.transform_section(binding)
        keys = resolve_camera_keys(camera, positions[camera.get("aim", "bounds")])
        for key in keys:
            rows += editor.transform_rows(section, key["frame"], key.get("location"), key.get("rotation"), interpolation)
        info = {"binding": binding["bindingId"], "aim": camera.get("aim", "bounds"), "look_at_mode": "snapshot",
                "keys": keys, "tag": camera["id"], "property_tracks": [], "lens_mode": "static_template"}
        # Claim the template even without lens values so the next camera's lookup stays unambiguous.
        template = editor.spawnable_template(seq, CINE_CAMERA, claimed)
        info["template"] = short(template)
        lens = static_lens(camera, keys)
        if lens:
            info["lens"] = editor.set_template_lens(template, **lens)
        cameras[camera["id"]] = binding
        report["cameras"][camera["id"]] = info
    apply_spawnables(plan, editor, seq, report, rows, claimed)
    report["keys"] = editor.add_float_keys(rows, batch=batch)
    if cameras:
        report["folder"] = CAMERA_FOLDER
    apply_cuts(plan, editor, seq, cameras, report)
    apply_fade(plan, editor, seq, report)


def populate(plan: dict[str, Any], editor: Any, seq: dict, positions: dict, actors: dict,
             report: dict[str, Any]) -> None:
    """UI builder: create_camera / add_actors act on the sequence open in Sequencer."""
    from sequencer_tools.editor import TRACK, short

    cameras: dict[str, dict[str, Any]] = {}
    for camera in plan.get("cameras", []):
        binding = editor.seq("create_camera", spawnable=True)
        editor.seq("set_binding_name", binding=binding, name=camera.get("label") or camera["id"])
        interpolation = camera.get("interpolation", "cubic")
        section = editor.transform_section(binding)
        props = editor.camera_property_sections(binding)
        keys = resolve_camera_keys(camera, positions[camera.get("aim", "bounds")])
        for prop in ("focal", "focus", "aperture"):
            if camera.get(prop) is not None:
                keys[0].setdefault(prop, camera[prop])
        for index, key in enumerate(keys):
            editor.key_transform(section, key["frame"], key.get("location"), key.get("rotation"), interpolation)
            for prop in ("focal", "focus", "aperture"):
                value = key.get(prop, camera.get(prop) if index == 0 else None)
                if value is not None and prop in props:
                    editor.add_float_key(props[prop], "None", key["frame"], value, interpolation)
        cameras[camera["id"]] = binding
        report["cameras"][camera["id"]] = {"binding": binding["bindingId"], "aim": camera.get("aim", "bounds"),
                                           "look_at_mode": "snapshot", "keys": keys, "property_tracks": sorted(props)}

    apply_cuts(plan, editor, seq, cameras, report)

    for entry in plan.get("actors", []):
        label = entry["actor"]
        binding = (editor.seq("add_actors", actors=[actors[label]]) or [None])[0]
        if binding is None:
            raise RuntimeError(f"could not bind {label}")
        info: dict[str, Any] = {"binding": binding["bindingId"]}
        if entry.get("keys"):
            current = editor.call("ActorTools", "get_actor_transform", actor=actors[label])
            section = editor.transform_section(binding, current)
            origin = [current["location"][a] for a in "xyz"]
            resolved = []
            for key in entry["keys"]:
                location = key.get("location")
                if key.get("offset") is not None:
                    location = [origin[i] + key["offset"][i] for i in range(3)]
                editor.key_transform(section, key["frame"], location, key.get("rotation"),
                                     entry.get("interpolation", "cubic"))
                resolved.append({"frame": key["frame"], "location": location, "rotation": key.get("rotation")})
            info["keys"] = resolved
            info["start_transform"] = current
        anim = entry.get("animation")
        if anim:
            track = editor.seq("add_track_to_binding", binding=binding, track_type={"refPath": TRACK["skeletal"]})
            section = editor.seq("add_section", track=track)
            editor.seq("set_section_animation", section=section, anim_sequence_path=anim["asset"])
            editor.seq("set_section_range", section=section, start_frame=anim["start_frame"], end_frame=anim["end_frame"])
            info["animation"] = short(section)
        report["actors"][label] = info

    apply_fade(plan, editor, seq, report)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--execute", action="store_true", help="Build in the running editor (default: validate only)")
    parser.add_argument("--replace", action="store_true", help="Rebuild an existing asset only after --backup-path and --save verify a durable backup")
    parser.add_argument("--keep-open", action="store_true", help="Leave the sequence open in Sequencer")
    parser.add_argument("--allow-editor-ui", action="store_true", help="Use the Sequencer UI builder (actors, animated lens); only when the user asked for that UI workflow")
    parser.add_argument("--unthrottle", action="store_true",
                        help="Background build only: turn the editor's 'Use Less CPU when in Background' preference off for this "
                             "build and back on afterwards (about 14x faster calls). It is written to the user's global editor "
                             "settings at once, so use it only with the user's consent; an interrupted run is undone by the next run")
    parser.add_argument("--no-batch", action="store_true", help="Write keys one call at a time instead of in ProgrammaticToolset scripts")
    parser.add_argument("--backup-path", help="Unused /Game/... path for a saved backup when replacing an asset")
    parser.add_argument("--save", action="store_true", help="Save the sequence asset (only when the user asked)")
    parser.add_argument("--out", type=Path, help="Directory for apply-report.json")
    parser.add_argument("--project", default=os.environ.get("UE_MCP_PROJECT"))
    args = parser.parse_args(argv)
    if args.execute and not args.project:
        parser.error("--execute requires --project or UE_MCP_PROJECT")
    if args.keep_open and not args.allow_editor_ui:
        parser.error("--keep-open requires --allow-editor-ui")
    if args.unthrottle and args.allow_editor_ui:
        parser.error("--unthrottle applies to the background build; a focused editor is not throttled")
    try:
        plan = normalize(json.loads(args.plan.read_text(encoding="utf-8")))
    except (TypeError, ValueError, ZeroDivisionError) as exc:
        parser.error(str(exc))
    findings = validate(plan)
    if not args.allow_editor_ui:
        # Shown at validation time too, so a plan is fixed before the editor is touched.
        findings += [{**blocker, "severity": "error" if args.execute else "warning"} for blocker in background_blockers(plan)]
    report: dict[str, Any] = {"tool": "sequence_plan_apply", "schema_version": SCHEMA_VERSION, "plan": str(args.plan),
                              "findings": findings, "executed": False}
    errors = [f for f in findings if f["severity"] == "error"]
    if args.execute and not errors:
        from sequencer_tools.editor import Editor

        editor = Editor(args.project)
        started = time.monotonic()
        try:
            report["result"] = build(plan, editor, replace=args.replace, keep_open=args.keep_open, save=args.save,
                                     allow_editor_ui=args.allow_editor_ui, backup_path=args.backup_path,
                                     unthrottle=args.unthrottle, batch=not args.no_batch)
            report["executed"] = True
            throttle = report["result"].get("throttle") or {}
            if throttle.get("before") is True and not throttle.get("changed"):
                report["hint"] = ("The editor throttles itself in the background (about 0.33 s per tool call). "
                                  "With the user's consent, --unthrottle turns that off for the build and back on afterwards.")
        except Exception as exc:
            report["error"] = str(exc)
            report["target_sequence"] = plan["sequence"]["path"]
            report["partial_asset_possible"] = any(c.get("tool", "").endswith((".create_level_sequence", "BlueprintTools.create"))
                                                   and "error" not in c for c in editor.calls)
        finally:
            report["seconds"] = round(time.monotonic() - started, 2)
            report["calls"] = len(editor.calls)
            report["remote_fallbacks"] = [c for c in editor.calls if c.get("transport") == "Epic Python Remote Execution"]
            editor.close()
    else:
        report["normalized_plan"] = plan
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "apply-report.json").write_text(text + "\n", encoding="utf-8")
    print(text)
    if errors:
        return 2
    return 1 if report.get("error") else 0


if __name__ == "__main__":
    raise SystemExit(main())
