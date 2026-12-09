"""Playback control: the read-back wrappers for Epic's shifted setters, "When Finished", shot offsets, the player
Blueprint, plan validation, the build order, and the inspector's scheduling report and lint."""

import json
import unittest
from unittest.mock import Mock

import sequence_plan_apply as apply
from sequencer_tools.editor import CLOCK_SOURCES, EVALUATION_TYPES, Editor, canonical, enum_name, settings_mismatches
from sequencer_tools.inspect import lint, mcp_dump, summarize
from sequencer_tools.plan import normalize, player_settings, validate
from test_background_build import SEQ, fake_editor

SEQ_PATH = SEQ["refPath"]
SHOT = {"refPath": "/Game/Cine/SEQ010_Intro/Shots/LS_SEQ010_Intro_SH0020.LS_SEQ010_Intro_SH0020"}
PLAYER = "/Game/Cine/SEQ010_Intro/Blueprints/BP_SEQ010_Intro_Player"


def mcp(value):
    """What the MCP transport returns for a tool's return value."""
    return {"content": [{"type": "text", "text": json.dumps({"returnValue": value})}]}


def rules(findings):
    return {f["rule"] for f in findings}


class FakeClient:
    """Sequence settings with UE 5.8.4's shifted name tables (or a fixed engine's), sections, and a Blueprint CDO."""

    SHIFTED_EVAL = {"WITH_SUB_FRAMES": 0, "FRAME_LOCKED": 1}
    SHIFTED_CLOCK = {"TICK": 0, "PLATFORM": 1, "AUDIO": 2, "TIMECODE": 3, "CUSTOM": 4}

    def __init__(self, fixed=False, stuck_clock=None):
        self.fixed, self.stuck_clock = fixed, stuck_clock
        self.eval, self.clock = 1, 1                       # WithSubFrames, Platform: what a new sequence read here
        self.completion = {}
        self.objects = {}
        self.assets = set()
        self.log = []

    def call_resolved_tool(self, toolset, tool, args):
        self.log.append((tool, args))
        if tool == "get_evaluation_type":
            return mcp(f"<MovieSceneEvaluationType.{EVALUATION_TYPES[self.eval]}: {self.eval}>")
        if tool == "get_clock_source":
            return mcp(f"<UpdateClockSource.{CLOCK_SOURCES[self.clock]}: {self.clock}>")
        if tool == "set_evaluation_type":
            name = args["eval_type"].upper()
            self.eval = EVALUATION_TYPES.index(name) if self.fixed else self.SHIFTED_EVAL.get(name, 0)
            return mcp(True)
        if tool == "set_clock_source":
            name = args["clock_source"].upper()
            if self.stuck_clock is not None:
                self.clock = self.stuck_clock
            else:
                self.clock = CLOCK_SOURCES.index(name) if self.fixed else self.SHIFTED_CLOCK.get(name, 0)
            return mcp(True)
        if tool == "get_section_completion_mode":
            name = self.completion.get(args["section"]["refPath"], "PROJECT_DEFAULT")
            return mcp(f"<MovieSceneCompletionMode.{name}: 2>")
        if tool == "set_section_completion_mode":
            self.completion[args["section"]["refPath"]] = {"KeepState": "KEEP_STATE", "RestoreState": "RESTORE_STATE",
                                                           "ProjectDefault": "PROJECT_DEFAULT"}[args["completion_mode"]]
            return mcp(True)
        if tool == "get_tick_resolution":
            return mcp({"numerator": 24000, "denominator": 1})
        if tool == "get_display_rate":
            return mcp(self.objects.get("rate", {"numerator": 30, "denominator": 1}))
        if tool == "exists":
            return mcp(args["path"] in self.assets)
        if tool == "create":
            path = f"{args['folder_path']}/{args['asset_name']}"
            self.assets.add(path)
            return mcp({"refPath": f"{path}.{args['asset_name']}"})
        if tool == "compile_blueprint":
            return mcp(None)
        if tool == "set_properties":
            assert isinstance(args["values"], str), "ObjectTools values must be a JSON string"
            target = self.objects.setdefault(args["instance"]["refPath"], {})
            for key, value in json.loads(args["values"]).items():
                if isinstance(value, dict) and isinstance(target.get(key), dict):
                    target[key].update(value)
                else:
                    target[key] = value
            return mcp(True)
        if tool == "get_properties":
            have = self.objects.get(args["instance"]["refPath"], {})
            return mcp(json.dumps({name: have.get(name) for name in args["properties"]}))
        raise AssertionError(tool)


def editor(client):
    e = Editor.__new__(Editor)
    e.client, e.project, e.calls = client, None, []
    return e


def writes(client, tool):
    return [args for name, args in client.log if name == tool]


class SequenceSettingTests(unittest.TestCase):
    def test_raw_setters_are_refused(self):
        e = editor(FakeClient())
        for tool, arg in (("set_evaluation_type", {"eval_type": "FRAME_LOCKED"}), ("set_clock_source", {"clock_source": "TICK"})):
            with self.subTest(tool=tool), self.assertRaisesRegex(RuntimeError, "Refusing raw"):
                e.seq(tool, sequence=SEQ, **arg)
        self.assertEqual(e.client.log, [])

    def test_evaluation_type_reaches_both_values_through_the_shifted_tool(self):
        client = FakeClient()
        e = editor(client)
        result = e.set_evaluation_type(SEQ, "frame_locked")
        self.assertEqual((result["value"], result["argument"], e.evaluation_type(SEQ)), ("FRAME_LOCKED", "WITH_SUB_FRAMES", "FRAME_LOCKED"))
        result = e.set_evaluation_type(SEQ, "WithSubFrames")
        self.assertEqual((result["argument"], e.evaluation_type(SEQ)), ("FRAME_LOCKED", "WITH_SUB_FRAMES"))

    def test_a_fixed_engine_takes_the_documented_name_in_one_write(self):
        client = FakeClient(fixed=True)
        result = editor(client).set_evaluation_type(SEQ, "FRAME_LOCKED")
        self.assertEqual(result["argument"], "FRAME_LOCKED")
        self.assertEqual(len(writes(client, "set_evaluation_type")), 1)

    def test_clock_routes(self):
        for want, argument in (("TICK", "TICK"), ("AUDIO", "AUDIO"), ("TIMECODE", "CUSTOM"), ("RELATIVE_TIMECODE", "TIMECODE")):
            client = FakeClient()
            with self.subTest(want=want):
                result = editor(client).set_clock_source(SEQ, want)
                self.assertEqual((result["value"], result["argument"]), (want, argument))
                self.assertEqual(CLOCK_SOURCES[client.clock], want)

    def test_unreachable_or_unknown_values_are_refused_before_writing(self):
        client = FakeClient()
        e = editor(client)
        with self.assertRaisesRegex(RuntimeError, "No MCP route"):
            e.set_clock_source(SEQ, "PLAY_EVERY_FRAME")
        with self.assertRaisesRegex(ValueError, "not one of"):
            e.set_clock_source(SEQ, "realtime")
        with self.assertRaisesRegex(ValueError, "not one of"):
            e.set_evaluation_type(SEQ, "locked")
        self.assertEqual(writes(client, "set_clock_source") + writes(client, "set_evaluation_type"), [])

    def test_an_unchanged_value_is_not_written(self):
        client = FakeClient()
        self.assertEqual(editor(client).set_clock_source(SEQ, "platform"), {"value": "PLATFORM", "changed": False})
        self.assertEqual(writes(client, "set_clock_source"), [])

    def test_a_route_that_fails_puts_the_old_value_back_and_raises(self):
        client = FakeClient(stuck_clock=0)            # every write lands on Tick
        with self.assertRaisesRegex(RuntimeError, "no argument produced AUDIO"):
            editor(client).set_clock_source(SEQ, "AUDIO")
        self.assertEqual([a["clock_source"] for a in writes(client, "set_clock_source")], ["AUDIO", "PLATFORM"])

    def test_names_and_enum_strings(self):
        self.assertEqual(enum_name("<UpdateClockSource.RELATIVE_TIMECODE: 3>"), "RELATIVE_TIMECODE")
        self.assertEqual(enum_name("MovieSceneCompletionMode.KEEP_STATE"), "KEEP_STATE")
        self.assertIsNone(enum_name([]))
        self.assertEqual(canonical("restore_state", ("KeepState", "RestoreState")), "RestoreState")


class SectionAndPlayerTests(unittest.TestCase):
    def test_completion_is_written_only_when_different_and_read_back(self):
        client = FakeClient()
        e = editor(client)
        section = {"refPath": f"{SEQ_PATH}:MovieScene_0.Fade.Section_0"}
        self.assertTrue(e.set_completion_mode(section, "keep_state"))
        self.assertFalse(e.set_completion_mode(section, "KeepState"))
        self.assertEqual(e.completion_mode(section), "KeepState")
        self.assertEqual(len(writes(client, "set_section_completion_mode")), 1)

    def test_shot_offset_is_written_in_the_shot_ticks(self):
        client = FakeClient()
        section = {"refPath": f"{SEQ_PATH}:MovieScene_0.Shots.Shot_0"}
        result = editor(client).set_shot_offset(section, SHOT, 15, loop=True)
        self.assertEqual(result, {"offset_frames": 15, "offset_ticks": 12000, "loop": True})       # 24000 / 30 = 800 per frame
        self.assertEqual(client.objects[section["refPath"]]["parameters"], {"startFrameOffset": {"value": 12000}, "bCanLoop": True})

    def test_a_frame_that_is_not_whole_ticks_is_refused(self):
        client = FakeClient()
        client.objects["rate"] = {"numerator": 30000, "denominator": 1001}                         # 800.8 ticks per frame
        with self.assertRaisesRegex(RuntimeError, "whole number of ticks"):
            editor(client).set_shot_offset({"refPath": "S"}, SHOT, 1)
        self.assertEqual(editor(client).set_shot_offset({"refPath": "S"}, SHOT, 5)["offset_ticks"], 4004)

    def test_player_is_created_written_compiled_and_read_back(self):
        client = FakeClient()
        settings = {"bDisableMovementInput": True, "loopCount": {"value": 0}, "finishCompletionStateOverride": "ForceRestoreState"}
        result = editor(client).create_player(PLAYER, SEQ, settings, replicate=False)
        self.assertEqual(result["sequence"], SEQ_PATH)
        self.assertEqual(result["settings"], settings)
        tools = [name for name, _ in client.log]
        self.assertLess(tools.index("set_properties"), tools.index("compile_blueprint"))
        self.assertLess(tools.index("compile_blueprint"), tools.index("get_properties"))

    def test_an_existing_player_is_never_overwritten(self):
        client = FakeClient()
        client.assets.add(PLAYER)
        with self.assertRaisesRegex(RuntimeError, "already exists"):
            editor(client).create_player(PLAYER, SEQ, {"bAutoPlay": True})
        self.assertNotIn("create", [name for name, _ in client.log])

    def test_an_animation_section_reuses_the_track_add_actors_made(self):
        calls = []

        def seq(tool, **kw):
            calls.append(tool)
            if tool == "find_tracks_by_type":
                return [{"refPath": "LS:Guard.Anim"}] if existing else []
            if tool == "get_sections":
                return []
            if tool in ("add_track_to_binding", "add_section"):
                return {"refPath": f"LS:{tool}"}
            return True
        e = editor(FakeClient())
        e.seq = seq
        for existing in (True, False):
            calls.clear()
            with self.subTest(existing=existing):
                e.animation_section({"bindingId": "B"}, "/Game/A/AS_Idle", 0, 240)
                self.assertEqual("add_track_to_binding" in calls, not existing)
                self.assertEqual(calls[-2:], ["set_section_animation", "set_section_range"])

    def test_settings_mismatches_name_the_field(self):
        self.assertEqual(settings_mismatches({"playRate": 1.0, "loopCount": {"value": 2}}, {"playRate": 1.0000001, "loopCount": {"value": 2}}), [])
        self.assertEqual(settings_mismatches({"bAutoPlay": True}, {"bAutoPlay": 1}, "s"), ["s.bAutoPlay: wanted True, read 1"])


MASTER = {"sequence": {"path": "/Game/Cine/SEQ010_Intro/LS_SEQ010_Intro_Master", "fps": 30, "seconds": 8},
          "subsequences": [{"sequence": "/Game/Cine/SEQ010_Intro/Shots/LS_SEQ010_Intro_SH0010", "start": 0, "end": 4},
                           {"sequence": SHOT["refPath"].split(".")[0], "start": 4, "end": 8, "offset": 0.5, "loop": False}],
          "playback": {"evaluation": "With_Sub_Frames", "clock": "tick", "completion": "restore_state"},
          "player": {"path": PLAYER, "disable_movement": True, "disable_look": True, "hide_hud": True, "loop": 0,
                     "finish": "Restore_State", "replicate": False}}


class PlanTests(unittest.TestCase):
    def test_a_complete_master_plan_is_clean(self):
        plan = normalize(MASTER)
        self.assertEqual(validate(plan), [])
        self.assertEqual(plan["subsequences"][1]["offset_frame"], 15)
        self.assertEqual(plan["playback"]["evaluation"], "with_sub_frames")
        settings, replicate = player_settings(plan["player"])
        self.assertEqual(settings, {"bDisableMovementInput": True, "bDisableLookAtInput": True, "bHideHud": True,
                                    "loopCount": {"value": 0}, "finishCompletionStateOverride": "ForceRestoreState"})
        self.assertFalse(replicate)

    def test_bad_playback_and_player_fields(self):
        plan = json.loads(json.dumps(MASTER))
        plan["playback"] = {"evaluation": "locked", "clock": "platform", "speed": 2}
        plan["player"] = {"path": "/Game/Cine/SEQ010_Intro/Player", "auto_play": "yes", "loop": -2, "play_rate": 0,
                          "start_offset": -1, "finish": "restore", "autoplay": True}
        plan["subsequences"][1]["offset"] = -1
        found = validate(normalize(plan))
        self.assertTrue({"playback", "clock_ignores_pause", "naming", "player_field", "subsequence_offset"} <= rules(found), rules(found))
        fields = " ".join(f["message"] for f in found if f["rule"] == "player_field")
        for name in ("auto_play", "loop", "play_rate", "start_offset", "finish", "autoplay"):
            self.assertIn(name, fields)

    def test_player_and_clock_belong_to_the_master(self):
        shot = {"sequence": {"path": "/Game/Cine/SEQ010_Intro/Shots/LS_SEQ010_Intro_SH0010", "fps": 30, "seconds": 2},
                "playback": {"clock": "tick"}, "player": {"path": PLAYER}}
        self.assertTrue({"clock_on_shot", "player_on_shot"} <= rules(validate(normalize(shot))))
        same = {**MASTER, "player": {"path": MASTER["sequence"]["path"]}}
        self.assertIn("player_path", rules(validate(normalize(same))))


class BuildTests(unittest.TestCase):
    def editor(self, inner_frames=60, player_exists=False):
        e = fake_editor()
        e.asset_exists.side_effect = lambda path: path.endswith("_SH0010") or path.endswith("_SH0020") or \
            (player_exists and path == PLAYER)
        base = e.seq.side_effect

        def seq(tool, **kw):
            if tool == "get_playback_range":
                return {"start": 0, "end": inner_frames}
            return base(tool, **kw)
        e.seq.side_effect = seq
        e.set_evaluation_type.side_effect = lambda s, v: {"value": v.upper(), "changed": True}
        e.set_clock_source.side_effect = lambda s, v: {"value": v.upper(), "changed": False}
        e.apply_completion.side_effect = lambda s, m: {"mode": m, "sections": 3, "changed": 3}
        e.set_shot_offset.side_effect = lambda section, sub, frames, loop: {"offset_frames": frames, "offset_ticks": frames * 800, "loop": loop}
        e.create_player.side_effect = lambda path, s, settings, replicate: {"blueprint": path, "settings": settings}
        return e

    def test_playback_runs_after_every_track_and_the_player_last(self):
        e = self.editor()
        report = apply.build(normalize(MASTER), e)
        names = [c[0] for c in e.method_calls]
        self.assertLess(names.index("add_shot_section"), names.index("apply_completion"))
        self.assertLess(names.index("apply_completion"), names.index("create_player"))
        self.assertEqual(report["playback"]["completion"]["mode"], "restore_state")
        self.assertEqual(report["subsequences"][1]["offset_frames"], 15)
        self.assertNotIn("offset_frames", report["subsequences"][0])
        self.assertEqual(e.create_player.call_args.args[0], PLAYER)

    def test_an_existing_player_is_refused_before_any_write(self):
        e = self.editor(player_exists=True)
        with self.assertRaisesRegex(RuntimeError, "never overwritten"):
            apply.build(normalize(MASTER), e)
        self.assertNotIn("create_level_sequence", [c.args[0] for c in e.seq.call_args_list])

    def test_an_offset_past_the_shot_is_refused_before_any_write(self):
        e = self.editor(inner_frames=15)
        with self.assertRaisesRegex(RuntimeError, "skips the whole"):
            apply.build(normalize(MASTER), e)
        self.assertNotIn("create_level_sequence", [c.args[0] for c in e.seq.call_args_list])


def section(name, cls, start, end, completion=None, condition=None):
    return {"name": name, "class": cls, "start": start, "end": end, "channels": [], "completion": completion, "condition": condition}


def scheduling_dump(**over):
    dump = {"sequence": "/Game/Cine/LS_Master.LS_Master", "display_rate": [30, 1], "tick_resolution": [24000, 1],
            "playback": [0, 240], "evaluation": "WITH_SUB_FRAMES", "clock": "TICK",
            "tracks": [{"name": "Fade", "class": "MovieSceneFadeTrack", "display": "", "condition": None,
                        "sections": [section("Fade_0", "MovieSceneFadeSection", 0, 240, "KeepState")]}],
            "bindings": [{"id": "A", "name": "Door", "display": "Door", "children": [], "spawnable": False,
                          "tracks": [{"name": "T", "class": "MovieScene3DTransformTrack", "display": "", "condition": None,
                                      "sections": [section("T_0", "MovieScene3DTransformSection", 0, 120, "KeepState")]}]},
                         {"id": "B", "name": "CAM", "display": "CAM", "children": ["C"], "spawnable": True,
                          "tracks": [{"name": "Spawn", "class": "MovieSceneSpawnTrack", "display": "", "condition": None,
                                      "sections": [section("Spawn_0", "MovieSceneSpawnSection", None, None, "RestoreState")]},
                                     {"name": "T", "class": "MovieScene3DTransformTrack", "display": "", "condition": None,
                                      "sections": [section("T_1", "MovieScene3DTransformSection", None, None, "KeepState")]}]},
                         {"id": "C", "name": "CameraComponent", "display": "CameraComponent", "children": [], "spawnable": False,
                          "tracks": [{"name": "F", "class": "MovieSceneFloatTrack", "display": "CurrentFocalLength", "condition": None,
                                      "sections": [section("F_0", "MovieSceneFloatSection", None, None, "KeepState")]}]}]}
    dump.update(over)
    return dump


class SchedulingLintTests(unittest.TestCase):
    def keep_state(self, dump):
        return sorted(f["message"].split(" section ")[1].split(" ")[0] for f in lint(dump) if f["rule"] == "keep_state")

    def test_keep_state_on_what_outlives_the_sequence(self):
        # The fade and the level actor's transform; not a spawnable's own tracks or its component.
        self.assertEqual(self.keep_state(scheduling_dump()), ["Fade_0", "T_0"])

    def test_a_restoring_player_covers_only_sections_that_run_to_the_end(self):
        player = {"path": PLAYER, "sequence": "/Game/Cine/LS_Master.LS_Master", "settings": {"finishCompletionStateOverride": "ForceRestoreState"}}
        self.assertEqual(self.keep_state(scheduling_dump(player=player)), ["T_0"])        # T_0 ends at 120 of 240
        self.assertEqual(self.keep_state(scheduling_dump(player=player, played_by="/Game/Cine/LS_Other")), ["Fade_0", "T_0"])

    def test_clock_matters_only_on_the_root(self):
        self.assertIn("clock_ignores_pause", rules(lint(scheduling_dump(clock="PLATFORM"))))
        self.assertNotIn("clock_ignores_pause", rules(lint(scheduling_dump(clock="PLATFORM", played_by="/Game/Cine/LS_M"))))
        self.assertNotIn("clock_ignores_pause", rules(lint(scheduling_dump(clock=None))))

    def test_player_problems(self):
        wrong = {"path": PLAYER, "sequence": "/Game/Cine/LS_Other.LS_Other", "settings": {}}
        self.assertIn("player_sequence_mismatch", rules(lint(scheduling_dump(player=wrong))))
        broken = {"path": PLAYER, "error": "no readable playbackSettings"}
        self.assertIn("player_unreadable", rules(lint(scheduling_dump(player=broken))))

    def test_conditions_events_and_time_scale(self):
        dump = scheduling_dump()
        dump["tracks"][0]["condition"] = {"class": "MovieScenePlatformCondition", "editor_force_true": True, "invert": False}
        dump["tracks"].append({"name": "Events", "class": "MovieSceneEventTrack", "display": "", "condition": None,
                               "events": {"position": "AtEndOfEvaluation", "fire_forwards": True, "fire_backwards": False},
                               "sections": [section("Trig", "MovieSceneEventTriggerSection", None, None)]})
        dump["tracks"].append({"name": "Shots", "class": "MovieSceneCinematicShotTrack", "display": "", "condition": None,
                               "sections": [{**section("Shot", "MovieSceneCinematicShotSection", 0, 240), "sub_sequence": "/Game/S.S",
                                             "time_scale": "EMovieSceneTimeWarpType::FixedPlayRate(PlayRate=0.500000)",
                                             "offset_frames": 15.0, "loop": True}]})
        found = {f["rule"]: f["severity"] for f in lint(dump)}
        self.assertEqual((found["condition_forced_in_editor"], found["event_track"], found["shot_time_scale"]), ("warning", "info", "info"))
        summary = summarize(dump)
        self.assertEqual(summary["completion"], {"KeepState": 4, "RestoreState": 1})
        self.assertEqual(summary["events"][0]["position"], "AtEndOfEvaluation")
        self.assertEqual(summary["conditions"][0]["class"], "MovieScenePlatformCondition")
        self.assertEqual(summary["shots"][0], {"sequence": "/Game/S.S", "start": 0, "end": 240, "offset_frames": 15.0, "loop": True})


class SchedulingReadTests(unittest.TestCase):
    def test_dump_reads_settings_completion_offsets_events_and_conditions(self):
        ref = lambda path: {"refPath": path}                                     # noqa: E731
        classes = {"LS.Shots": "MovieSceneCinematicShotTrack", "LS.Shots.Shot": "MovieSceneCinematicShotSection",
                   "LS.Events": "MovieSceneEventTrack", "LS.Events.Trig": "MovieSceneEventTriggerSection",
                   "LS.Events.Cond": "MovieScenePlatformCondition"}
        props = {"LS.Shots.Shot": {"subSequence": ref("/Game/T/LS_Shot.LS_Shot"), "evalOptions": {"completionMode": "RestoreState"},
                                   "conditionContainer": {"condition": "None"},
                                   "parameters": {"startFrameOffset": {"value": 12000}, "bCanLoop": False,
                                                  "timeScale": "EMovieSceneTimeWarpType::FixedPlayRate(PlayRate=1.000000)"}},
                 "LS.Events": {"conditionContainer": {"condition": ref("LS.Events.Cond")}, "eventPosition": "AfterSpawn",
                               "bFireEventsWhenForwards": True, "bFireEventsWhenBackwards": False},
                 "LS.Events.Trig": {"evalOptions": {"completionMode": "KeepState"}, "conditionContainer": {"condition": "None"}},
                 "LS.Events.Cond": {"bEditorForceTrue": True, "bInvert": False}}
        e = Mock()

        def seq(tool, **kw):
            if tool in ("get_display_rate", "get_tick_resolution"):
                return {"numerator": 30 if tool == "get_display_rate" else 24000, "denominator": 1}
            if tool == "get_playback_range": return {"start": 0, "end": 60}
            if tool == "get_evaluation_type": return "<MovieSceneEvaluationType.FRAME_LOCKED: 0>"
            if tool == "get_clock_source": return "<UpdateClockSource.PLATFORM: 1>"
            if tool == "get_tracks_on_sequence": return [ref("LS.Shots"), ref("LS.Events")]
            if tool == "get_sections": return {"LS.Shots": [ref("LS.Shots.Shot")], "LS.Events": [ref("LS.Events.Trig")]}[kw["track"]["refPath"]]
            if tool in ("has_section_start_frame", "has_section_end_frame"): return kw["section"]["refPath"].endswith("Shot")
            if tool == "get_section_range": return {"start": 0, "end": 60}
            if tool == "get_track_display_name": return ""
            return []
        e.seq.side_effect = seq
        e.key.return_value = []

        def call(toolset, tool, **kw):
            path = kw["instance"]["refPath"]
            if tool == "get_class":
                return ref("/Script/MovieSceneTracks." + classes[path])
            have = props.get(path, {})
            missing = [name for name in kw["properties"] if name not in have]
            if missing:
                raise RuntimeError(f"the following properties could not be read: {', '.join(missing)}")
            return json.dumps({name: have[name] for name in kw["properties"]})
        e.call.side_effect = call
        dump = mcp_dump(e, "/Game/T/LS")
        self.assertEqual((dump["evaluation"], dump["clock"]), ("FRAME_LOCKED", "PLATFORM"))
        shot = dump["tracks"][0]["sections"][0]
        self.assertEqual((shot["completion"], shot["offset_ticks"], shot["offset_frames"], shot["loop"]), ("RestoreState", 12000, 15.0, False))
        events = dump["tracks"][1]
        self.assertEqual(events["events"], {"position": "AfterSpawn", "fire_forwards": True, "fire_backwards": False})
        self.assertEqual(events["condition"], {"class": "MovieScenePlatformCondition", "editor_force_true": True, "invert": False})
        self.assertEqual(events["sections"][0]["completion"], "KeepState")
        self.assertTrue({"clock_ignores_pause", "condition_forced_in_editor", "event_track"} <= rules(lint(dump)))


if __name__ == "__main__":
    unittest.main()
