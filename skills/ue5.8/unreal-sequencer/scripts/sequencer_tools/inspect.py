"""Read a Level Sequence's structure (MCP first, read-only) and lint it (pure Python)."""

from __future__ import annotations

import json
from collections import Counter
from fractions import Fraction
from typing import Any


SUB_SECTIONS = ("MovieSceneCinematicShotSection", "MovieSceneSubSection")
SHOT_TRACK = "MovieSceneCinematicShotTrack"
EVENT_TRACK = "MovieSceneEventTrack"
EVENT_PROPERTIES = ["eventPosition", "bFireEventsWhenForwards", "bFireEventsWhenBackwards"]
# Tracks whose "Keep State" outlives the sequence in a way the player notices.
KEEP_STATE_EFFECTS = {"MovieSceneFadeTrack": "the screen stays faded at the fade's last value",
                      "MovieSceneSpawnTrack": "the spawned object stays in the level",
                      "MovieSceneCameraCutTrack": "the view can stay on the sequence's camera"}
NORMAL_TIME_SCALE = "FixedPlayRate(PlayRate=1.000000)"


def decoded(value: Any) -> Any:
    return json.loads(value) if isinstance(value, str) else value


def reference(value: Any) -> str | None:
    path = value.get("refPath") if isinstance(value, dict) else value
    return path if isinstance(path, str) and path not in ("", "None") else None


def optional(read: Any) -> Any:
    """A scheduling read that may be missing on another build or a stripped-down editor: unknown, not a failure."""
    try:
        return read()
    except Exception:
        return None


def mcp_dump(editor: Any, asset: str) -> dict[str, Any]:
    """Read covered structure/keys through MCP; Python reads only missing binding/section metadata."""
    from .editor import enum_name, object_ref, short
    seq = object_ref(asset)
    rate = decoded(editor.seq("get_display_rate", sequence=seq))
    tick = decoded(editor.seq("get_tick_resolution", sequence=seq))
    playback = decoded(editor.seq("get_playback_range", sequence=seq))
    gaps: list[dict[str, Any]] = []

    def props(instance, names):
        data = optional(lambda: decoded(editor.call("ObjectTools", "get_properties", instance=instance, properties=names)))
        return data if isinstance(data, dict) else {}

    def condition(container):
        """The runtime condition on a track or section, with the flags that change what it does."""
        ref = reference((container or {}).get("condition") if isinstance(container, dict) else None)
        if not ref:
            return None
        flags = props({"refPath": ref}, ["bEditorForceTrue", "bInvert"])
        cls = optional(lambda: editor.call("ObjectTools", "get_class", instance={"refPath": ref}))
        return {"class": short(cls) if reference(cls) else ref.rsplit(".", 1)[-1].rsplit("_", 1)[0],
                "editor_force_true": flags.get("bEditorForceTrue"), "invert": flags.get("bInvert")}

    def section_row(section):
        cls = short(editor.call("ObjectTools", "get_class", instance=section))
        has_start = editor.seq("has_section_start_frame", section=section)
        has_end = editor.seq("has_section_end_frame", section=section)
        bounds = decoded(editor.seq("get_section_range", section=section)) if has_start and has_end else {}
        row = {"name": short(section), "class": cls, "start": bounds.get("start"), "end": bounds.get("end"),
               "channels": [], "ref": section}
        options = props(section, ["evalOptions", "conditionContainer"]) or props(section, ["evalOptions"])
        completion = (options.get("evalOptions") or {}).get("completionMode") if isinstance(options.get("evalOptions"), dict) else None
        row["completion"] = completion if isinstance(completion, str) else None
        row["condition"] = condition(options.get("conditionContainer"))
        if cls == "MovieSceneCameraCutSection":
            row["camera_binding"] = editor.camera_binding_id(section)
            row["camera"] = row["camera_binding"]["guid"].replace("-", "").upper()
        if cls in SUB_SECTIONS:
            # Shot and sub sections reference another sequence; official ObjectTools reads it without Python.
            data = props(section, ["subSequence", "parameters"]) or \
                decoded(editor.call("ObjectTools", "get_properties", instance=section, properties=["subSequence"]))
            target = reference(data.get("subSequence") if isinstance(data, dict) else None)
            row["sub_sequence"] = target
            params = data.get("parameters") if isinstance(data, dict) else None
            if isinstance(params, dict):
                ticks = (params.get("startFrameOffset") or {}).get("value") or 0
                row.update(offset_ticks=ticks, loop=params.get("bCanLoop"), time_scale=params.get("timeScale"))
                if ticks and target:
                    # startFrameOffset counts the shot sequence's ticks; show it in that sequence's display frames.
                    inner = object_ref(target.split(".")[0])
                    t, r = (optional(lambda tool=tool: decoded(editor.seq(tool, sequence=inner)))
                            for tool in ("get_tick_resolution", "get_display_rate"))
                    if isinstance(t, dict) and isinstance(r, dict):
                        frames = Fraction(ticks) * Fraction(r["numerator"], r["denominator"]) / Fraction(t["numerator"], t["denominator"])
                        row["offset_frames"] = round(float(frames), 3)
        if has_start != has_end or cls == "MovieSceneSkeletalAnimationSection":
            gaps.append({"path": section["refPath"], "class": cls, "partial_range": has_start != has_end})
        for channel in editor.key("get_channel_names", section=section) or []:
            keys = decoded(editor.key("get_keys", section=section, channel_name=channel))
            row["channels"].append({"name": channel, "keys": [[key["frame"], key["value"]] for key in keys]})
        return row

    def track_row(track):
        cls = short(editor.call("ObjectTools", "get_class", instance=track))
        row = {"name": short(track), "class": cls, "display": editor.seq("get_track_display_name", track=track),
               "sections": [section_row(s) for s in editor.seq("get_sections", track=track) or []]}
        options = props(track, ["conditionContainer"] + (EVENT_PROPERTIES if cls == EVENT_TRACK else []))
        row["condition"] = condition(options.get("conditionContainer"))
        if cls == EVENT_TRACK:
            row["events"] = {"position": options.get("eventPosition"), "fire_forwards": options.get("bFireEventsWhenForwards"),
                             "fire_backwards": options.get("bFireEventsWhenBackwards")}
        return row

    bindings = []
    for binding in editor.seq("get_bindings", sequence=seq) or []:
        bid = binding["bindingId"].replace("-", "").upper()
        display = editor.seq("get_binding_name", binding=binding)
        children = [child["bindingId"].replace("-", "").upper()
                    for child in editor.seq("get_child_possessables", binding=binding) or []]
        binding_tracks = [track_row(t) for t in editor.seq("get_tracks_on_binding", binding=binding) or []]
        bindings.append({"id": bid, "name": display, "display": display, "parent": None, "children": children,
                         "spawnable": any(t["class"] == "MovieSceneSpawnTrack" for t in binding_tracks),
                         "tracks": binding_tracks})
    tracks = [track_row(t) for t in editor.seq("get_tracks_on_sequence", sequence=seq) or []]
    evaluation = optional(lambda: enum_name(editor.seq("get_evaluation_type", sequence=seq)))
    clock = optional(lambda: enum_name(editor.seq("get_clock_source", sequence=seq)))
    # MCP ObjectTools covers cut IDs; Python supplies only the remaining metadata gaps.
    script = r'''
import json, unreal
def _codex_metadata():
    seq = unreal.load_asset(__SEQ__)
    guid = lambda g: unreal.GuidLibrary.conv_guid_to_string(g).upper()
    names = {}
    for b in seq.get_bindings():
        parent = b.get_parent()
        template = b.get_object_template()
        cls = template.get_class() if template else b.get_possessed_object_class()
        names[guid(b.get_id())] = {"name": str(b.get_name()), "parent": guid(parent.get_id()) if parent and parent.is_valid() else None,
                                 "object_class": cls.get_path_name() if cls else None,
                                 "is_camera": isinstance(unreal.get_default_object(cls), unreal.CameraActor) if cls else None}
    sections = {}
    for request in json.loads(__REQUESTS__):
        obj = unreal.find_object(None, request["path"])
        if obj is None:
            raise RuntimeError("Section no longer resolves: " + request["path"])
        row = {}
        if request["partial_range"]:
            row["start"] = obj.get_start_frame() if obj.has_start_frame() else None
            row["end"] = obj.get_end_frame() if obj.has_end_frame() else None
        if request["class"] == "MovieSceneSkeletalAnimationSection":
            anim = obj.get_editor_property("params").get_editor_property("animation")
            row["animation"] = anim.get_path_name() if anim else None
        sections[request["path"]] = row
    print("CODEX_SEQ " + json.dumps({"bindings": names, "sections": sections}))
_codex_metadata()
'''
    metadata = {"bindings": {}, "sections": {}}
    unavailable = None
    if bindings or gaps:
        script = script.replace("__SEQ__", json.dumps(asset.split(".")[0])).replace("__REQUESTS__", repr(json.dumps(gaps)))
        # A failed discovery costs its full timeout, so a recursive run asks only once per editor session.
        unavailable = vars(editor).get("remote_unavailable")
        if unavailable is None:
            try:
                metadata = editor.python(script, gap="No MCP getters for binding internal name/parent/template class, animation and one-sided section ranges (UE 5.8.4 source).")
            except Exception as exc:  # Remote Execution is off in many projects; the MCP structure above still stands.
                unavailable = vars(editor)["remote_unavailable"] = str(exc)[:300]
    gap_paths = {gap["path"] for gap in gaps}
    for binding in bindings:
        binding.update(metadata["bindings"][binding["id"]] if unavailable is None else
                       {"object_class": None, "is_camera": None})
    for track in tracks + [t for b in bindings for t in b["tracks"]]:
        for section in track["sections"]:
            path = section.pop("ref")["refPath"]
            section.update(metadata["sections"].get(path, {}))
            if unavailable is not None and path in gap_paths:
                section["metadata_unavailable"] = True
    return {"sequence": seq["refPath"], "display_rate": [rate["numerator"], rate["denominator"]],
            "tick_resolution": [tick["numerator"], tick["denominator"]],
            "playback": [playback["start"], playback["end"]], "evaluation": evaluation, "clock": clock,
            "tracks": tracks, "bindings": bindings,
            "metadata_unavailable": unavailable,
            "transport": "Epic MCP only; binding/animation metadata unread" if unavailable is not None else
                         "Epic MCP; stock Python only for identified metadata gaps"}

CAMERA_HINTS = ("CameraComponent",)


def camera_ids(dump: dict[str, Any]) -> set[str]:
    """Camera actor classes and bindings that own a camera component child.

    When the class metadata could not be read (is_camera is None), a binding that a camera cut selects
    is a camera; a camera nobody cuts to is then not detectable, which lint reports.
    """
    by_id = {b["id"]: b for b in dump["bindings"]}
    cut_targets = {s.get("camera") for t in dump["tracks"] if t["class"] == "MovieSceneCameraCutTrack" for s in t["sections"]}
    found = set()
    for binding in dump["bindings"]:
        if binding.get("is_camera") is True or any(by_id.get(c, {}).get("name") in CAMERA_HINTS for c in binding["children"]):
            found.add(binding["id"])
        elif binding.get("is_camera") is None and "is_camera" in binding and binding["id"] in cut_targets:
            found.add(binding["id"])
    return found


def shot_sections(dump: dict[str, Any]) -> list[dict[str, Any]]:
    """Sections of the cinematic shot track(s), in time order."""
    rows = [s for t in dump["tracks"] if t["class"] == SHOT_TRACK for s in t["sections"]]
    return sorted(rows, key=lambda s: (s["start"] is None, s["start"] or 0))


def lint(dump: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []

    def add(severity: str, rule: str, message: str) -> None:
        out.append({"severity": severity, "rule": rule, "message": message})

    start, end = dump["playback"]
    ids = {b["id"]: b for b in dump["bindings"]}
    cameras = camera_ids(dump)
    if dump.get("metadata_unavailable"):
        add("info", "metadata_unavailable", "binding classes, skeletal animation assets and one-sided ranges were not read "
            f"(Python Remote Execution): {dump['metadata_unavailable']}. Cameras nobody cuts to and missing animations "
            "cannot be detected in this run")
    cursor = start
    for shot in shot_sections(dump):
        if not shot.get("sub_sequence"):
            add("error", "shot_without_sequence", f"shot section {shot['name']} ({shot['start']}-{shot['end']}) plays no sequence")
        if shot["start"] is None or shot["end"] is None:
            add("warning", "shot_unbounded", f"shot section {shot['name']} has an open range")
            continue
        if shot["start"] > cursor:
            add("warning", "shot_gap", f"no shot between frames {cursor} and {shot['start']}")
        elif shot["start"] < cursor:
            add("warning", "shot_overlap", f"shot {shot['name']} starts at {shot['start']} before the previous shot ends at {cursor}")
        cursor = max(cursor, shot["end"])
    if shot_sections(dump) and cursor < end:
        add("warning", "shot_gap", f"no shot between frames {cursor} and {end}")
    cut_tracks = [t for t in dump["tracks"] if t["class"] == "MovieSceneCameraCutTrack"]
    if cameras and not cut_tracks:
        add("warning", "no_camera_cuts", "cameras exist but there is no camera cut track; the sequence never takes the view")
    cuts = sorted((s for t in cut_tracks for s in t["sections"]), key=lambda s: (s["start"] is None, s["start"] or 0))
    used = set()
    cursor = start
    for cut in cuts:
        camera = cut.get("camera") or ""
        if camera.strip("0") == "" or camera not in ids:
            add("error", "cut_without_camera", f"camera cut {cut['name']} ({cut['start']}-{cut['end']}) is not bound to a camera in this sequence")
        used.add(camera)
        if cut["start"] is None or cut["end"] is None:
            add("warning", "cut_unbounded", f"camera cut {cut['name']} has an open range")
            continue
        if cut["start"] > cursor:
            add("warning", "cut_gap", f"no camera cut between frames {cursor} and {cut['start']}")
        elif cut["start"] < cursor:
            add("error", "cut_overlap", f"camera cut {cut['name']} starts at {cut['start']} before the previous cut ends at {cursor}")
        cursor = max(cursor, cut["end"])
    if cuts and cursor < end:
        add("warning", "cut_gap", f"no camera cut between frames {cursor} and {end}")
    for camera in sorted(cameras - used):
        add("warning", "unused_camera", f"camera {ids[camera]['display'] or ids[camera]['name']} is never cut to")
    for owner, tracks in [("sequence", dump["tracks"])] + [(b["display"] or b["name"], b["tracks"]) for b in dump["bindings"]]:
        for track in tracks:
            if track["class"] == "MovieSceneSpawnTrack":
                continue
            if not track["sections"]:
                add("warning", "empty_track", f"{owner}: track {track['display'] or track['class']} has no sections")
            for section in track["sections"]:
                if section["start"] is not None and section["end"] is not None and section["end"] <= section["start"]:
                    add("warning", "empty_section", f"{owner}: section {section['name']} has no length")
                if section["class"] == "MovieSceneSkeletalAnimationSection" and not section.get("animation") \
                        and not section.get("metadata_unavailable"):
                    add("error", "animation_missing", f"{owner}: skeletal animation section {section['name']} has no animation")
                for channel in section["channels"]:
                    outside = [k[0] for k in channel["keys"] if not start <= k[0] <= end]
                    if outside:
                        add("info", "key_outside_range", f"{owner}: {track['display'] or track['class']}.{channel['name']} "
                            f"has keys outside {start}-{end}: {outside[:4]}")
    out += lint_scheduling(dump)
    return out


def all_tracks(dump: dict[str, Any]) -> list[tuple[str, dict[str, Any] | None, dict[str, Any]]]:
    """(owner label, binding or None, track) for the sequence's own tracks and every binding's tracks."""
    return [("sequence", None, t) for t in dump["tracks"]] + \
           [(b["display"] or b["name"], b, t) for b in dump["bindings"] for t in b["tracks"]]


def lint_scheduling(dump: dict[str, Any]) -> list[dict[str, Any]]:
    """How the sequence plays and ends: clock, "When Finished", the player, conditions, events."""
    out: list[dict[str, Any]] = []

    def add(severity: str, rule: str, message: str) -> None:
        out.append({"severity": severity, "rule": rule, "message": message})

    root = not dump.get("played_by")        # a shot's clock and the player's finish override belong to the master
    end = dump["playback"][1]
    clock = dump.get("clock")
    if root and clock and clock != "TICK":
        add("warning", "clock_ignores_pause", f"clock source is {clock}: playback ignores game pause and time dilation. "
            "Use Tick unless the sequence must keep running while the game is paused")
    player = dump.get("player")
    finish = None
    if player is not None:
        if player.get("error"):
            add("error", "player_unreadable", f"player {player.get('path')}: {player['error']}")
        else:
            finish = (player.get("settings") or {}).get("finishCompletionStateOverride")
            target = reference(player.get("sequence"))
            if not target or target.split(".")[0] != dump["sequence"].split(".")[0]:
                add("error", "player_sequence_mismatch", f"player {player.get('path')} plays {target}, not this sequence")
    spawned = {b["id"] for b in dump["bindings"] if b.get("spawnable")}
    owned = spawned | {child for b in dump["bindings"] if b["id"] in spawned for child in b["children"]}
    for owner, binding, track in all_tracks(dump):
        label = track["display"] or track["class"]
        if track.get("condition", {}) and track["condition"].get("editor_force_true"):
            add("warning", "condition_forced_in_editor", f"{owner}: track {label} has a {track['condition']['class']} with "
                "'editor force true': it always passes in the editor and may not at runtime")
        if track["class"] == EVENT_TRACK:
            settings = track.get("events") or {}
            add("info", "event_track", f"{owner}: event track {label} ({len(track['sections'])} sections, fires "
                f"{settings.get('position')}, when skipping backwards: {settings.get('fire_backwards')}). Its keys and "
                "endpoints cannot be read over MCP on UE 5.8.4; check what it fires in PIE (SEQ.Events.Once)")
        for section in track["sections"]:
            if section.get("condition") and section["condition"].get("editor_force_true"):
                add("warning", "condition_forced_in_editor", f"{owner}: section {section['name']} has a "
                    f"{section['condition']['class']} with 'editor force true'")
            if section.get("completion") != "KeepState":
                continue
            effect = KEEP_STATE_EFFECTS.get(track["class"])
            if effect is None and binding is not None and binding["id"] not in owned:
                effect = "the level actor keeps the sequence's last values"
            if effect is None:
                continue
            reaches_end = section["end"] is None or section["end"] >= end
            if root and finish == "ForceRestoreState" and reaches_end:
                continue                     # the player restores sections still active at the end
            add("warning", "keep_state", f"{owner}: {label} section {section['name']} is Keep State: {effect} after the "
                "sequence ends. Use Restore State, or give the player 'finish': 'restore_state' for sections that run to the end")
    for shot in shot_sections(dump):
        scale = shot.get("time_scale")
        if isinstance(scale, str) and scale.replace("EMovieSceneTimeWarpType::", "") != NORMAL_TIME_SCALE:
            add("info", "shot_time_scale", f"shot section {shot['name']} plays at {scale}; MCP cannot write it")
    return out


def summarize(dump: dict[str, Any]) -> dict[str, Any]:
    cuts = [s for t in dump["tracks"] if t["class"] == "MovieSceneCameraCutTrack" for s in t["sections"]]
    names = {b["id"]: b["display"] or b["name"] for b in dump["bindings"]}
    rate = dump["display_rate"][0] / dump["display_rate"][1]
    shots = []
    for s in shot_sections(dump):
        row = {"sequence": s.get("sub_sequence"), "start": s["start"], "end": s["end"]}
        row.update({key: s[key] for key in ("offset_frames", "loop") if s.get(key)})
        shots.append(row)
    sections = [s for _, _, t in all_tracks(dump) for s in t["sections"]]
    summary = {
        "fps": rate, "playback": dump["playback"],
        "seconds": round((dump["playback"][1] - dump["playback"][0]) / rate, 3),
        "cameras": sorted(names[c] for c in camera_ids(dump)),
        "cuts": [{"camera": names.get(c.get("camera"), c.get("camera")), "start": c["start"], "end": c["end"]} for c in cuts],
        "shots": shots,
        "bindings": [{"name": b["name"], "tracks": [t["display"] or t["class"] for t in b["tracks"]]} for b in dump["bindings"]],
    }
    scheduling = {
        "evaluation": dump.get("evaluation"), "clock": dump.get("clock"),
        "completion": dict(Counter(s.get("completion") for s in sections if s.get("completion"))),
        "events": [{"owner": owner, "track": t["display"] or t["name"], "sections": len(t["sections"]), **(t.get("events") or {})}
                   for owner, _, t in all_tracks(dump) if t["class"] == EVENT_TRACK],
        "conditions": [{"owner": owner, "on": item["name"], **item["condition"]} for owner, _, t in all_tracks(dump)
                       for item in [t] + t["sections"] if item.get("condition")],
    }
    summary.update({key: value for key, value in scheduling.items() if value})
    if dump.get("player"):
        summary["player"] = dump["player"]
    return summary
