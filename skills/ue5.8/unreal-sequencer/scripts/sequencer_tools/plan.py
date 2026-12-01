"""Shot plans: normalization, validation and camera math. Pure Python, no editor needed.

A plan (JSON) describes one Level Sequence:

    {"sequence": {"path": "/Game/Cinematics/LS_Intro", "fps": 30, "seconds": 8},
     "cameras": [{"id": "Wide", "label": "建立镜头", "aperture": 2.8, "interpolation": "cubic",
                  "keys": [{"time": 0, "location": [-800, 0, 300], "look_at": "Hero", "focal": 24},
                           {"time": 4, "location": [-500, 200, 250], "look_at": [0, 0, 120], "focal": 35}]}],
     "shots": [{"camera": "Wide", "start": 0, "end": 4}, {"camera": "Close", "start": 4, "end": 8}],
     "actors": [{"actor": "Hero", "keys": [{"time": 0, "offset": [0, 0, 0]}, {"time": 2, "offset": [300, 0, 0]}],
                 "animation": {"asset": "/Game/Anims/AS_Wave", "start": 1, "end": 3}}],
     "fade": [{"time": 0, "value": 1}, {"time": 0.5, "value": 0}]}

Times are seconds ("time", "start", "end") or display-rate frames ("frame", "start_frame",
"end_frame"); everything is normalized to display-rate frames, which is what the Sequencer MCP
tools take. Camera rotation is explicit ("rotation": [pitch, yaw, roll]) or aimed with "look_at"
(an actor label or a world point); a label aims at the actor's bounds centre, or at its pivot with
"aim": "pivot" on the camera. "focus": "auto" focuses on the look-at point.

A master sequence lists its shots as sub-sequences instead of (or besides) cameras:

    {"sequence": {"path": "/Game/Cinematics/SEQ010_Intro/LS_SEQ010_Intro_Master", "fps": 30},
     "subsequences": [{"sequence": "/Game/Cinematics/SEQ010_Intro/Shots/LS_SEQ010_Intro_SH0010", "start": 0, "end": 4},
                      {"sequence": "/Game/Cinematics/SEQ010_Intro/Shots/LS_SEQ010_Intro_SH0020", "start": 4, "end": 8,
                       "offset": 0.5, "loop": false}],
     "fade": [{"time": 0, "value": 1}, {"time": 0.5, "value": 0}],
     "playback": {"evaluation": "with_sub_frames", "clock": "tick", "completion": "restore_state"},
     "player": {"path": "/Game/Cinematics/SEQ010_Intro/Blueprints/BP_SEQ010_Intro_Player", "disable_movement": true,
                "disable_look": true, "hide_hud": true, "finish": "restore_state"}}

"offset" starts a shot that far into its own sequence. "playback" sets the sequence's evaluation type and clock
(only the root sequence's clock is used) and gives every section the same "When Finished". "player" creates a
LevelSequenceActor Blueprint that plays this sequence with those playback settings (PLAYER_FIELDS).
"""

from __future__ import annotations

import copy
import math
from fractions import Fraction
from typing import Any

INTERPOLATIONS = {"cubic", "linear", "constant", "break", ""}
DEFAULT_FPS = 30
LENS_FIELDS = ("focal", "focus", "aperture")
SEQUENCE_PREFIX = "LS_"
# Spawnables that exist only in the sequence: actor class, template component, mesh property, outliner folder.
SPAWNABLE_KINDS = {
    "skeletal_mesh": ("/Script/Engine.SkeletalMeshActor", "SkeletalMeshComponent0", "skeletalMeshAsset", "Characters"),
    "static_mesh": ("/Script/Engine.StaticMeshActor", "StaticMeshComponent0", "staticMesh", "Props"),
}
# playback{}: allowed values. PLAY_EVERY_FRAME and CUSTOM clocks have no MCP route on UE 5.8.4.
PLAYBACK_CHOICES = {
    "evaluation": ("frame_locked", "with_sub_frames"),
    "clock": ("tick", "platform", "audio", "relative_timecode", "timecode"),
    "completion": ("keep_state", "restore_state", "project_default"),
}
# player{}: plan key -> LevelSequenceActor playbackSettings field.
PLAYER_FLAGS = {"auto_play": "bAutoPlay", "random_start": "bRandomStartTime", "disable_movement": "bDisableMovementInput",
                "disable_look": "bDisableLookAtInput", "hide_player": "bHidePlayer", "hide_hud": "bHideHud",
                "disable_camera_cuts": "bDisableCameraCuts", "pause_at_end": "bPauseAtEnd"}
PLAYER_FINISH = {"none": "None", "keep_state": "ForceKeepState", "restore_state": "ForceRestoreState"}
PLAYER_FIELDS = {"path", "loop", "play_rate", "start_offset", "finish", "replicate", *PLAYER_FLAGS}
BLUEPRINT_PREFIX = "BP_"


def finding(severity: str, rule: str, message: str, **detail: Any) -> dict[str, Any]:
    return {"severity": severity, "rule": rule, "message": message, **detail}


def frame_rate(value: Any = DEFAULT_FPS) -> Fraction:
    """Exact positive rate: integer/decimal, '30000/1001', or numerator/denominator object.

    Decimal 29.97 means exactly 2997/100; use 30000/1001 for the NTSC rate.
    """
    if isinstance(value, bool):
        raise ValueError("fps must be a positive frame rate")
    if isinstance(value, dict):
        n, d = value.get("numerator"), value.get("denominator")
        if type(n) is not int or type(d) is not int or n <= 0 or d <= 0:
            raise ValueError("fps numerator and denominator must be positive integers")
        rate = Fraction(n, d)
    else:
        rate = Fraction(str(value))
    if rate <= 0 or rate.numerator > 2147483647 or rate.denominator > 2147483647:
        raise ValueError("fps must be positive and fit UE's int32 numerator/denominator")
    return rate


def to_frame(item: dict[str, Any], fps: Fraction, seconds_key: str, frame_key: str) -> int | None:
    if item.get(frame_key) is not None:
        return int(item[frame_key])
    if item.get(seconds_key) is not None:
        return round(Fraction(str(item[seconds_key])) * fps)
    return None


def look_at_rotation(origin: list[float], target: list[float]) -> list[float]:
    """[pitch, yaw, roll] in degrees that points an actor's +X axis from origin at target."""
    dx, dy, dz = (target[i] - origin[i] for i in range(3))
    yaw = math.degrees(math.atan2(dy, dx))
    pitch = math.degrees(math.atan2(dz, math.hypot(dx, dy)))
    return [round(pitch, 4), round(yaw, 4), 0.0]


def unwrap_yaws(values: list[float]) -> list[float]:
    """Keep consecutive yaw keys within 180 degrees so cubic keys never spin the long way round."""
    out: list[float] = []
    for value in values:
        if out:
            while value - out[-1] > 180:
                value -= 360
            while value - out[-1] < -180:
                value += 360
        out.append(value)
    return out


def normalize(plan: dict[str, Any]) -> dict[str, Any]:
    """Deep copy with every time converted to frames ("frame", "start_frame", "end_frame")."""
    plan = copy.deepcopy(plan)
    seq = plan.setdefault("sequence", {})
    fps = frame_rate(seq.get("fps", DEFAULT_FPS))
    seq["fps"] = fps.numerator if fps.denominator == 1 else {"numerator": fps.numerator, "denominator": fps.denominator}
    start = to_frame(seq, fps, "start", "start_frame") or 0
    end = to_frame(seq, fps, "seconds", "end_frame")
    if end is None and seq.get("seconds") is None:
        ends = [to_frame(s, fps, "end", "end_frame") for s in plan.get("shots", []) + plan.get("subsequences", [])]
        end = max([e for e in ends if e is not None], default=None)
    seq["start_frame"], seq["end_frame"] = start, end
    for camera in plan.get("cameras", []):
        for key in camera.get("keys", []):
            key["frame"] = to_frame(key, fps, "time", "frame")
    for shot in plan.get("shots", []):
        shot["start_frame"] = to_frame(shot, fps, "start", "start_frame")
        shot["end_frame"] = to_frame(shot, fps, "end", "end_frame")
    for actor in plan.get("actors", []):
        for key in actor.get("keys", []):
            key["frame"] = to_frame(key, fps, "time", "frame")
        anim = actor.get("animation")
        if anim:
            anim["start_frame"] = to_frame(anim, fps, "start", "start_frame") or 0
            anim["end_frame"] = to_frame(anim, fps, "end", "end_frame")
    for key in plan.get("fade", []):
        key["frame"] = to_frame(key, fps, "time", "frame")
    for spawnable in plan.get("spawnables", []):
        for key in spawnable.get("keys", []):
            key["frame"] = to_frame(key, fps, "time", "frame")
        anim = spawnable.get("animation")
        if anim:
            anim["start_frame"] = to_frame(anim, fps, "start", "start_frame") or 0
            anim["end_frame"] = to_frame(anim, fps, "end", "end_frame")
    for clip in plan.get("audio", []):
        clip["start_frame"] = to_frame(clip, fps, "start", "start_frame") or 0
        clip["end_frame"] = to_frame(clip, fps, "end", "end_frame")
    for sub in plan.get("subsequences", []):
        sub["start_frame"] = to_frame(sub, fps, "start", "start_frame")
        sub["end_frame"] = to_frame(sub, fps, "end", "end_frame")
        if sub.get("offset") is not None or sub.get("offset_frame") is not None:
            sub["offset_frame"] = to_frame(sub, fps, "offset", "offset_frame")   # shots share the master's display rate
    if isinstance(plan.get("playback"), dict):
        plan["playback"] = {key: str(value).strip().lower() if isinstance(value, str) else value
                            for key, value in plan["playback"].items()}
    if isinstance(plan.get("player"), dict) and isinstance(plan["player"].get("finish"), str):
        plan["player"]["finish"] = plan["player"]["finish"].strip().lower()
    return plan


def player_settings(player: dict[str, Any]) -> tuple[dict[str, Any], bool | None]:
    """(playbackSettings written on the player Blueprint, bReplicatePlayback or None) from a validated player{}."""
    settings: dict[str, Any] = {field: bool(player[key]) for key, field in PLAYER_FLAGS.items() if key in player}
    if "loop" in player:
        settings["loopCount"] = {"value": int(player["loop"])}
    if "play_rate" in player:
        settings["playRate"] = float(player["play_rate"])
    if "start_offset" in player:
        settings["startTime"] = float(player["start_offset"])
    if "finish" in player:
        settings["finishCompletionStateOverride"] = PLAYER_FINISH[player["finish"]]
    return settings, (bool(player["replicate"]) if "replicate" in player else None)


def validate_playback(plan: dict[str, Any]) -> list[dict[str, Any]]:
    """playback{}, player{} and shot offsets of a normalized plan."""
    out: list[dict[str, Any]] = []
    playback = plan.get("playback")
    if playback is not None:
        if not isinstance(playback, dict):
            out.append(finding("error", "playback", "playback is an object: evaluation, clock, completion"))
            playback = {}
        for key, value in playback.items():
            if key not in PLAYBACK_CHOICES:
                out.append(finding("error", "playback", f"playback.{key} is not a setting; use {', '.join(PLAYBACK_CHOICES)}"))
            elif value not in PLAYBACK_CHOICES[key]:
                out.append(finding("error", "playback", f"playback.{key} must be one of {', '.join(PLAYBACK_CHOICES[key])}, got {value!r}"))
        if playback.get("clock") not in (None, "tick"):
            out.append(finding("warning", "clock_ignores_pause", f"clock {playback['clock']!r} does not honour game pause or "
                               "time dilation; use 'tick' unless the sequence must keep running while the game is paused"))
        if playback.get("clock") and "/Shots/" in str(plan.get("sequence", {}).get("path") or ""):
            out.append(finding("warning", "clock_on_shot", "only the root sequence's clock is used; set it on the master"))
    player = plan.get("player")
    if player is not None:
        if not isinstance(player, dict):
            return out + [finding("error", "player", "player is an object with a path and playback settings")]
        path = str(player.get("path") or "")
        if not path.startswith("/Game/") or path.endswith("/") or "." in path.rsplit("/", 1)[-1]:
            out.append(finding("error", "player_path", f"player.path must be a /Game/... asset path, got {path!r}"))
        elif not path.rsplit("/", 1)[-1].startswith(BLUEPRINT_PREFIX):
            out.append(finding("warning", "naming", f"the player is a Blueprint: name it {BLUEPRINT_PREFIX}<SeqCode>_<Name>_Player"))
        if path.split(".")[0] == str(plan.get("sequence", {}).get("path", "")).split(".")[0]:
            out.append(finding("error", "player_path", "player.path must differ from the sequence path"))
        for key in sorted(set(player) - PLAYER_FIELDS):
            out.append(finding("error", "player_field", f"player.{key} is not a setting; use {', '.join(sorted(PLAYER_FIELDS))}"))
        for key in [k for k in (*PLAYER_FLAGS, "replicate") if k in player and not isinstance(player[k], bool)]:
            out.append(finding("error", "player_field", f"player.{key} must be true or false"))
        loop = player.get("loop", 0)
        if isinstance(loop, bool) or not isinstance(loop, int) or loop < -1:
            out.append(finding("error", "player_field", "player.loop is a whole number: 0 plays once, n repeats n times, -1 forever"))
        rate = player.get("play_rate", 1.0)
        if isinstance(rate, bool) or not isinstance(rate, (int, float)) or rate <= 0:
            out.append(finding("error", "player_field", "player.play_rate must be a positive number"))
        offset = player.get("start_offset", 0.0)
        if isinstance(offset, bool) or not isinstance(offset, (int, float)) or offset < 0:
            out.append(finding("error", "player_field", "player.start_offset is seconds from the start, not negative"))
        elif offset and player.get("random_start"):
            out.append(finding("warning", "player_field", "player.start_offset is ignored when random_start is on"))
        if player.get("finish", "none") not in PLAYER_FINISH:
            out.append(finding("error", "player_field", f"player.finish must be one of {', '.join(PLAYER_FINISH)}"))
        if "/Shots/" in str(plan.get("sequence", {}).get("path", "")):
            out.append(finding("warning", "player_on_shot", "the game plays the master; give the player to the master plan"))
    for sub in plan.get("subsequences", []):
        offset = sub.get("offset_frame")
        if offset is not None and (isinstance(offset, bool) or not isinstance(offset, int) or offset < 0):
            out.append(finding("error", "subsequence_offset", f"subsequence {sub.get('sequence')}: offset must not be negative"))
        if "loop" in sub and not isinstance(sub["loop"], bool):
            out.append(finding("error", "subsequence_offset", f"subsequence {sub.get('sequence')}: loop must be true or false"))
    return out


def validate(plan: dict[str, Any]) -> list[dict[str, Any]]:
    """Problems in a normalized plan; any "error" blocks execution."""
    out: list[dict[str, Any]] = []
    seq = plan.get("sequence", {})
    path = str(seq.get("path") or "")
    if not path.startswith("/Game/") or path.endswith("/"):
        out.append(finding("error", "sequence_path", f"sequence.path must be a /Game/... asset path, got {path!r}"))
    elif not path.rsplit("/", 1)[-1].startswith(SEQUENCE_PREFIX):
        out.append(finding("warning", "naming", f"Level Sequence assets are named {SEQUENCE_PREFIX}<Name> "
                           f"(see cinematic-delivery-standards.md), got {path.rsplit('/', 1)[-1]!r}"))
    start, end = seq.get("start_frame"), seq.get("end_frame")
    if end is None or end <= (start or 0):
        out.append(finding("error", "sequence_range", "sequence needs seconds/end_frame (or shots) after its start"))
        end = None
    cameras = {c.get("id"): c for c in plan.get("cameras", [])}
    if None in cameras or len(cameras) != len(plan.get("cameras", [])):
        out.append(finding("error", "camera_id", "every camera needs a unique id"))
    for cid, camera in cameras.items():
        keys = camera.get("keys", [])
        if not keys:
            out.append(finding("error", "camera_keys", f"camera {cid} has no keys"))
        frames = [k.get("frame") for k in keys]
        if any(f is None for f in frames):
            out.append(finding("error", "key_time", f"camera {cid} has a key without time/frame"))
        elif frames != sorted(set(frames)):
            out.append(finding("error", "key_order", f"camera {cid} keys must be in increasing time without duplicates"))
        if camera.get("aim", "bounds") not in ("bounds", "pivot"):
            out.append(finding("error", "aim", f"camera {cid}: aim must be 'bounds' or 'pivot'"))
        if camera.get("interpolation", "cubic") not in INTERPOLATIONS:
            out.append(finding("error", "interpolation", f"camera {cid}: interpolation must be one of {sorted(INTERPOLATIONS)}"))
        for key in keys:
            if "location" in key and len(key["location"]) != 3:
                out.append(finding("error", "location", f"camera {cid} key {key.get('frame')}: location needs 3 numbers"))
            if "rotation" in key and "look_at" in key:
                out.append(finding("error", "rotation", f"camera {cid} key {key.get('frame')}: give rotation or look_at, not both"))
            if key.get("focus") == "auto" and "look_at" not in key:
                out.append(finding("error", "focus", f"camera {cid} key {key.get('frame')}: focus 'auto' needs look_at"))
            if end is not None and key.get("frame") is not None and not (start or 0) <= key["frame"] <= end:
                out.append(finding("warning", "key_outside_range", f"camera {cid} key at frame {key['frame']} is outside the playback range"))
        if "keys" in camera and "location" not in (keys[0] if keys else {}):
            out.append(finding("warning", "camera_start", f"camera {cid}: first key has no location; the camera starts where it spawns"))
    shots = sorted(plan.get("shots", []), key=lambda s: (s.get("start_frame") is None, s.get("start_frame") or 0))
    subs = plan.get("subsequences", [])
    if not shots and not subs:
        out.append(finding("warning", "no_shots", "no shots: the sequence will have no camera cuts"))
    if shots and subs:
        out.append(finding("warning", "mixed_master", "camera cuts and sub-sequence shots in one sequence: the master's "
                           "own cuts take the view from the shots' cameras; keep cameras inside the shot sequences"))
    previous_end = start or 0
    for shot in shots:
        cid, s, e = shot.get("camera"), shot.get("start_frame"), shot.get("end_frame")
        if cid not in cameras:
            out.append(finding("error", "shot_camera", f"shot uses unknown camera {cid!r}"))
        if s is None or e is None or e <= s:
            out.append(finding("error", "shot_range", f"shot {cid} needs start < end"))
            continue
        if s > previous_end:
            out.append(finding("warning", "cut_gap", f"no camera between frames {previous_end} and {s}"))
        elif s < previous_end:
            out.append(finding("error", "cut_overlap", f"shot {cid} starts at {s} before the previous shot ends at {previous_end}"))
        previous_end = e
    if shots and end is not None and previous_end < end:
        out.append(finding("warning", "cut_gap", f"no camera between frames {previous_end} and {end}"))
    used = {s.get("camera") for s in shots}
    for cid in cameras:
        if cid not in used:
            out.append(finding("warning", "unused_camera", f"camera {cid} is never cut to"))
    for actor in plan.get("actors", []):
        if not actor.get("actor"):
            out.append(finding("error", "actor_label", "actor entries need the actor's label"))
        for key in actor.get("keys", []):
            if key.get("frame") is None:
                out.append(finding("error", "key_time", f"actor {actor.get('actor')} has a key without time/frame"))
            if "location" in key and "offset" in key:
                out.append(finding("error", "location", f"actor {actor.get('actor')} key {key.get('frame')}: give location or offset, not both"))
        anim = actor.get("animation")
        if anim and (not str(anim.get("asset", "")).startswith("/Game/") or anim.get("end_frame") is None):
            out.append(finding("error", "animation", f"actor {actor.get('actor')}: animation needs a /Game asset and an end"))
    seen_ids = set(cameras)
    for spawnable in plan.get("spawnables", []):
        sid = spawnable.get("id")
        if not sid or sid in seen_ids:
            out.append(finding("error", "spawnable_id", f"spawnables need an id that no camera or other spawnable uses, got {sid!r}"))
        seen_ids.add(sid)
        kinds = [kind for kind in SPAWNABLE_KINDS if spawnable.get(kind)]
        if len(kinds) != 1 or not str(spawnable[kinds[0]]).startswith("/"):
            out.append(finding("error", "spawnable_mesh", f"spawnable {sid}: give exactly one of {sorted(SPAWNABLE_KINDS)} as an asset path"))
        frames = [k.get("frame") for k in spawnable.get("keys", [])]
        if not frames or any(f is None for f in frames) or frames != sorted(set(frames)):
            out.append(finding("error", "key_order", f"spawnable {sid} needs keys in increasing time (at least one, with a location)"))
        elif any(len(k.get("location") or []) != 3 for k in spawnable["keys"]):
            out.append(finding("error", "location", f"spawnable {sid}: every key needs a location of 3 numbers"))
        anim = spawnable.get("animation")
        if anim and (kinds != ["skeletal_mesh"] or not str(anim.get("asset", "")).startswith("/") or anim.get("end_frame") is None):
            out.append(finding("error", "animation", f"spawnable {sid}: animation needs a skeletal_mesh, an asset path and an end"))
    for clip in plan.get("audio", []):
        if not str(clip.get("asset", "")).startswith("/"):
            out.append(finding("error", "audio", "audio entries need a sound asset path"))
        if clip.get("end_frame") is not None and clip["end_frame"] <= clip["start_frame"]:
            out.append(finding("error", "audio", f"audio {clip.get('asset')} needs start < end"))
    if plan.get("spawnables") and plan.get("actors"):
        out.append(finding("error", "mode_conflict", "spawnables[] are built in the background and actors[] in the Sequencer "
                           "UI; one plan cannot use both"))
    previous_end = start or 0
    ordered = sorted(subs, key=lambda item: (item.get("start_frame") is None, item.get("start_frame") or 0))
    for sub in ordered:
        target, s_frame, e_frame = str(sub.get("sequence") or ""), sub.get("start_frame"), sub.get("end_frame")
        if not target.startswith("/Game/") or target.endswith("/") or target.split(".")[0] == path.split(".")[0]:
            out.append(finding("error", "subsequence_path", f"subsequence needs another /Game/... Level Sequence, got {target!r}"))
        if s_frame is None or e_frame is None or e_frame <= s_frame:
            out.append(finding("error", "subsequence_range", f"subsequence {target} needs start < end"))
            continue
        if s_frame > previous_end:
            out.append(finding("warning", "shot_gap", f"no shot between frames {previous_end} and {s_frame}"))
        elif s_frame < previous_end:
            out.append(finding("error", "shot_overlap", f"shot {target} starts at {s_frame} before the previous shot ends at {previous_end}"))
        previous_end = e_frame
    if ordered and end is not None and previous_end < end:
        out.append(finding("warning", "shot_gap", f"no shot between frames {previous_end} and {end}"))
    return out + validate_playback(plan)


def background_blockers(plan: dict[str, Any]) -> list[dict[str, Any]]:
    """Plan features without a verified background (no open timeline) MCP route on UE 5.8.4.

    Level-actor bindings need add_actors, and animated lens values need the camera component's property
    tracks that create_camera builds; both act on the sequence open in Sequencer.
    """
    out: list[dict[str, Any]] = []
    if plan.get("actors"):
        out.append(finding("error", "background_unsupported", "actors[] binds level actors as possessables; "
                           "that needs the timeline open (add_actors)", feature="actors"))
    for camera in plan.get("cameras", []):
        keys = camera.get("keys", [])
        first = {field: (keys[0].get(field, camera.get(field)) if keys else camera.get(field)) for field in LENS_FIELDS}
        for key in keys[1:]:
            changed = [field for field in LENS_FIELDS if key.get(field) is not None
                       and (key[field] == "auto" or key[field] != first[field])]
            if changed:
                out.append(finding("error", "background_unsupported",
                                   f"camera {camera.get('id')} animates {', '.join(changed)} at frame {key.get('frame')}; "
                                   "a background camera has one static lens (its first key)", feature="animated_lens"))
                break
    return out


def static_lens(camera: dict[str, Any], resolved_keys: list[dict[str, Any]]) -> dict[str, float]:
    """Lens of a background camera: the resolved first key (camera-level values already folded in)."""
    first = resolved_keys[0] if resolved_keys else {}
    return {field: float(first[field]) for field in LENS_FIELDS
            if isinstance(first.get(field), (int, float)) and not isinstance(first.get(field), bool)}


def resolve_camera_keys(camera: dict[str, Any], positions: dict[str, list[float]]) -> list[dict[str, Any]]:
    """Camera keys with rotation and focus filled in from look_at targets (labels resolved via positions)."""
    keys = []
    last_location = None
    for index, key in enumerate(camera.get("keys", [])):
        key = dict(key)
        if index == 0:
            for prop in ("focal", "focus", "aperture"):
                if camera.get(prop) is not None:
                    key.setdefault(prop, camera[prop])
        location = key.get("location") or last_location
        last_location = location
        target = key.get("look_at")
        if target is not None:
            point = positions.get(target) if isinstance(target, str) else target
            if callable(point):                      # a spawnable of this plan: where it is at this key's frame
                point = point(key.get("frame") or 0)
            if point is None:
                raise KeyError(f"look_at target {target!r} was not found in the level")
            if location is None:
                raise ValueError(f"camera {camera.get('id')}: look_at needs a location on the same or an earlier key")
            key["rotation"] = look_at_rotation(location, point)
            key["aim_point"] = [round(v, 3) for v in point]
            if key.get("focus") == "auto":
                key["focus"] = round(math.dist(location, point), 2)
        keys.append(key)
    yaws = unwrap_yaws([k["rotation"][1] for k in keys if "rotation" in k])
    for key in (k for k in keys if "rotation" in k):
        key["rotation"] = [key["rotation"][0], yaws.pop(0), key["rotation"][2] if len(key["rotation"]) > 2 else 0.0]
    return keys


def look_at_targets(plan: dict[str, Any]) -> set[str]:
    """Level-actor labels cameras aim at; a spawnable id is resolved from the plan, not from the level."""
    own = {s.get("id") for s in plan.get("spawnables", [])}
    return {k["look_at"] for c in plan.get("cameras", []) for k in c.get("keys", [])
            if isinstance(k.get("look_at"), str) and k["look_at"] not in own}


def spawnable_positions(plan: dict[str, Any]) -> dict[str, Any]:
    """{spawnable id: frame -> aim point}: its keyed location, linearly interpolated, plus aim_height on Z."""
    def track(spawnable):
        keys = sorted(spawnable.get("keys", []), key=lambda k: k["frame"])
        lift = float(spawnable.get("aim_height", 0.0))

        def at(frame):
            before = [k for k in keys if k["frame"] <= frame]
            after = [k for k in keys if k["frame"] > frame]
            if not before or not after:
                point = (before[-1] if before else after[0])["location"]
            else:
                a, b = before[-1], after[0]
                t = (frame - a["frame"]) / (b["frame"] - a["frame"])
                point = [a["location"][i] + (b["location"][i] - a["location"][i]) * t for i in range(3)]
            return [point[0], point[1], point[2] + lift]
        return at
    return {s["id"]: track(s) for s in plan.get("spawnables", []) if s.get("keys")}


def spawnable_kind(spawnable: dict[str, Any]) -> str:
    return next(kind for kind in SPAWNABLE_KINDS if spawnable.get(kind))


def ray_box_entry(origin: list[float], target: list[float], box_min: list[float], box_max: list[float]) -> float | None:
    """Distance along origin->target where the ray enters the box (0 if origin is inside), None if it misses."""
    direction = [target[i] - origin[i] for i in range(3)]
    length = math.sqrt(sum(d * d for d in direction)) or 1.0
    direction = [d / length for d in direction]
    near, far = 0.0, float("inf")
    for i in range(3):
        if abs(direction[i]) < 1e-9:
            if not box_min[i] <= origin[i] <= box_max[i]:
                return None
            continue
        t1, t2 = (box_min[i] - origin[i]) / direction[i], (box_max[i] - origin[i]) / direction[i]
        near, far = max(near, min(t1, t2)), min(far, max(t1, t2))
        if near > far:
            return None
    return near
