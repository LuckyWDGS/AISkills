"""Background build: no timeline, batched keys, static lens, shot tracks, throttle restore, inspector fallbacks."""

import json
import os
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

import sequence_plan_apply as apply
from sequencer_tools.editor import CINE_CAMERA, KEYS_PER_SCRIPT, THROTTLE_PROPERTY, Editor, default_object_ref
from sequencer_tools.inspect import lint, mcp_dump, summarize
from sequencer_tools.plan import background_blockers, normalize, static_lens, validate

SEQ = {"refPath": "/Game/Cine/SEQ010_Intro/Shots/LS_SEQ010_Intro_SH0010.LS_SEQ010_Intro_SH0010"}
UI_TOOLS = {"open_sequence", "close_sequence", "create_camera", "add_actors", "set_playhead_frame", "force_evaluate", "play"}
PLAN = {"sequence": {"path": "/Game/Cine/SEQ010_Intro/Shots/LS_SEQ010_Intro_SH0010", "fps": 30, "seconds": 4},
        "cameras": [{"id": "A_Wide", "label": "CAM_SH0010_A_Wide", "focal": 24, "aperture": 4.0,
                     "keys": [{"time": 0, "location": [-800, 0, 300], "look_at": [0, 0, 100], "focus": "auto"},
                              {"time": 4, "location": [-500, 0, 300], "look_at": [0, 0, 100]}]},
                    {"id": "B_Close", "keys": [{"time": 2, "location": [200, 0, 150], "rotation": [-5, 180, 0], "focal": 85}]}],
        "shots": [{"camera": "A_Wide", "start": 0, "end": 2}, {"camera": "B_Close", "start": 2, "end": 4}],
        "fade": [{"time": 0, "value": 1}, {"time": 0.5, "value": 0}]}


def rules(findings):
    return {f["rule"] for f in findings}


def fake_editor():
    """A Mock(spec=Editor) that records calls and hands out distinct bindings, tracks and sections."""
    editor = Mock(spec=Editor)
    editor.call.return_value = False                      # IsPIERunning
    editor.asset_exists.return_value = False
    counter = {"n": 0}

    def seq(tool, **kw):
        counter["n"] += 1
        if tool == "create_level_sequence":
            return SEQ
        if tool in ("get_current_sequence", "get_focused_sequence"):
            return "None"
        if tool in ("get_tracks_on_sequence", "get_sections"):
            return []
        if tool == "create_camera":
            return {"bindingId": f"11111111-0000-0000-0000-{counter['n']:012d}", "sequence": SEQ}
        return {"refPath": f"{SEQ['refPath']}:MovieScene_0.{tool}_{counter['n']}"}
    editor.seq.side_effect = seq
    editor.key.return_value = ["None"]
    bindings = iter(f"00000000-0000-0000-0000-{i:012d}" for i in range(1, 9))
    editor.add_spawnable_from_class.side_effect = lambda s, c: {"bindingId": next(bindings), "sequence": s}
    sections = iter({"refPath": f"{SEQ['refPath']}:MovieScene_0.Transform_{i}.Section_0"} for i in range(8))
    editor.transform_section.side_effect = lambda binding, current=None: next(sections)
    editor.transform_rows.side_effect = Editor.transform_rows
    templates = iter({"refPath": f"{SEQ['refPath']}:MovieScene_0.Default__CineCameraActor_{i}"} for i in range(8))
    editor.spawnable_template.side_effect = lambda s, c, claimed: next(templates)
    editor.set_template_lens.side_effect = lambda template, **lens: dict(lens)
    editor.add_float_keys.side_effect = lambda rows, batch=True: {"keys": len(rows), "scripts": 1 if batch else 0}
    editor.bind_camera_cuts.side_effect = lambda path, cuts: [{"ok": True} for _ in cuts]
    editor.add_shot_section.side_effect = lambda track, sub, start, end: {"refPath": f"{track['refPath']}.Shot_{start}"}
    throttle = {"before": True, "changed": False}

    @contextmanager
    def unthrottled(enabled):
        throttle["changed"] = bool(enabled)
        yield throttle
    editor.unthrottled.side_effect = unthrottled
    return editor


class BackgroundBuildTests(unittest.TestCase):
    def test_default_build_never_touches_the_timeline(self):
        editor = fake_editor()
        report = apply.build(normalize(PLAN), editor)
        used = {c.args[0] for c in editor.seq.call_args_list}
        self.assertFalse(used & UI_TOOLS, used & UI_TOOLS)
        editor.sequence_state.assert_not_called()
        editor.sequence_session.assert_not_called()
        editor.python.assert_not_called()
        self.assertEqual(report["mode"], "background")
        self.assertEqual([c.args[1] for c in editor.add_spawnable_from_class.call_args_list], [CINE_CAMERA, CINE_CAMERA])

    def test_keys_are_collected_and_sent_in_one_batch(self):
        editor = fake_editor()
        report = apply.build(normalize(PLAN), editor)
        editor.add_float_keys.assert_called_once()
        rows = editor.add_float_keys.call_args.args[0]
        self.assertEqual(len(rows), 18)                    # 3 keys x (3 location + 3 rotation) channels
        self.assertEqual(report["keys"], {"keys": 18, "scripts": 1})
        channels = {row[1] for row in rows}
        self.assertEqual(channels, {"Location.X", "Location.Y", "Location.Z", "Rotation.X", "Rotation.Y", "Rotation.Z"})
        editor.key_transform.assert_not_called()

    def test_cameras_get_name_tag_folder_and_static_lens(self):
        editor = fake_editor()
        report = apply.build(normalize(PLAN), editor)
        calls = [(c.args[0], c.kwargs) for c in editor.seq.call_args_list]
        self.assertEqual([kw["name"] for tool, kw in calls if tool == "set_binding_name"], ["CAM_SH0010_A_Wide", "B_Close"])
        self.assertEqual([kw["tag_name"] for tool, kw in calls if tool == "tag_binding"], ["A_Wide", "B_Close"])
        self.assertEqual(sum(tool == "add_root_folder" for tool, _ in calls), 1)
        self.assertEqual(sum(tool == "add_binding_to_folder" for tool, _ in calls), 2)
        wide, close = report["cameras"]["A_Wide"], report["cameras"]["B_Close"]
        self.assertEqual(wide["lens"]["focal"], 24.0)
        self.assertEqual(wide["lens"]["aperture"], 4.0)
        self.assertAlmostEqual(wide["lens"]["focus"], 824.62, places=1)      # "auto": distance to the look-at point
        self.assertEqual(close["lens"], {"focal": 85.0})
        self.assertNotEqual(wide["template"], close["template"])

    def test_cuts_are_bound_and_fade_is_written(self):
        editor = fake_editor()
        report = apply.build(normalize(PLAN), editor)
        self.assertEqual([(s["start_frame"], s["end_frame"], s["bound"]) for s in report["shots"]], [(0, 60, True), (60, 120, True)])
        self.assertEqual(report["fade"], {"channel": "None", "keys": 2})

    def test_unthrottle_is_opt_in_and_reported(self):
        for flag in (False, True):
            editor = fake_editor()
            report = apply.build(normalize(PLAN), editor, unthrottle=flag)
            editor.unthrottled.assert_called_once_with(flag)
            self.assertEqual(report["throttle"], {"before": True, "changed": flag})

    def test_actors_and_animated_lens_are_refused_before_writing(self):
        animated = json.loads(json.dumps(PLAN))
        animated["cameras"][0]["keys"][1]["focal"] = 50
        with_actor = {**PLAN, "actors": [{"actor": "Hero", "keys": [{"time": 0, "offset": [0, 0, 0]}]}]}
        for plan, feature in ((animated, "animated_lens"), (with_actor, "actors")):
            plan = normalize(plan)
            self.assertEqual([b["feature"] for b in background_blockers(plan)], [feature])
            editor = fake_editor()
            with self.subTest(feature=feature), self.assertRaisesRegex(RuntimeError, "No verified background route"):
                apply.build(plan, editor)
            editor.seq.assert_not_called()
            editor.add_spawnable_from_class.assert_not_called()

    def test_repeating_the_first_lens_value_is_not_animation(self):
        plan = json.loads(json.dumps(PLAN))
        plan["cameras"][0]["keys"][1]["focal"] = 24
        self.assertEqual(background_blockers(normalize(plan)), [])

    def test_ui_builder_is_unchanged_behind_its_opt_in(self):
        editor = fake_editor()
        editor.sequence_state.return_value = {"sequence": None}
        editor.sequence_session.return_value = MagicMock()
        editor.camera_property_sections.return_value = {}
        apply.build(normalize(PLAN), editor, allow_editor_ui=True)
        used = [c.args[0] for c in editor.seq.call_args_list]
        self.assertEqual(used.count("create_camera"), 2)
        editor.add_spawnable_from_class.assert_not_called()
        editor.unthrottled.assert_not_called()


CHARACTER_PLAN = {**PLAN,
                  "cameras": [{"id": "A_Wide", "focal": 24, "keys": [{"time": 0, "location": [-700, 0, 300], "look_at": "Hero", "focus": "auto"},
                                                                    {"time": 4, "location": [-700, 0, 300], "look_at": "Hero"}]}],
                  "shots": [{"camera": "A_Wide", "start": 0, "end": 4}],
                  "spawnables": [{"id": "Hero", "label": "CHAR_SH0010_Hero", "aim_height": 100, "skeletal_mesh": "/Game/Chars/SK_Hero",
                                  "keys": [{"time": 0, "location": [0, 0, 0]}, {"time": 4, "location": [0, 400, 0]}],
                                  "animation": {"asset": "/Game/Chars/AS_Walk", "start": 0, "end": 4}},
                                 {"id": "Crate", "static_mesh": "/Game/Props/SM_Crate", "keys": [{"time": 0, "location": [300, 150, 50]}]}],
                  "audio": [{"asset": "/Game/Audio/SW_Sting", "start": 0.5, "end": 1.5}, {"asset": "/Game/Audio/SW_Bed", "start": 0}]}


class SpawnableAndAudioTests(unittest.TestCase):
    def editor(self):
        editor = fake_editor()
        editor.set_template_asset.side_effect = lambda template, component, prop, asset: f"{asset}.{asset.rsplit('/', 1)[-1]}"
        editor.add_audio_section.side_effect = lambda track, sound, start, end: {"refPath": f"{track['refPath']}.Audio_{start}"}
        return editor

    def test_plan_is_valid_and_camera_follows_the_moving_spawnable(self):
        plan = normalize(CHARACTER_PLAN)
        self.assertEqual(validate(plan), [])
        self.assertEqual(background_blockers(plan), [])
        report = apply.build(plan, self.editor())
        first, last = report["cameras"]["A_Wide"]["keys"]
        self.assertEqual(first["aim_point"], [0, 0, 100])               # where Hero is at frame 0, lifted by aim_height
        self.assertEqual(last["aim_point"], [0, 400, 100])              # ... and at frame 120
        self.assertAlmostEqual(first["rotation"][1], 0.0, places=3)
        self.assertGreater(last["rotation"][1], 25)                     # the camera turned to follow
        self.assertAlmostEqual(report["cameras"]["A_Wide"]["lens"]["focus"], 728.01, places=1)

    def test_spawnables_use_the_right_class_component_folder_and_one_key_batch(self):
        editor = self.editor()
        report = apply.build(normalize(CHARACTER_PLAN), editor)
        classes = [c.args[1] for c in editor.add_spawnable_from_class.call_args_list]
        self.assertEqual(classes, [CINE_CAMERA, "/Script/Engine.SkeletalMeshActor", "/Script/Engine.StaticMeshActor"])
        writes = [c.args[1:] for c in editor.set_template_asset.call_args_list]
        self.assertEqual(writes, [("SkeletalMeshComponent0", "skeletalMeshAsset", "/Game/Chars/SK_Hero"),
                                  ("StaticMeshComponent0", "staticMesh", "/Game/Props/SM_Crate")])
        hero, crate = report["spawnables"]["Hero"], report["spawnables"]["Crate"]
        self.assertEqual((hero["folder"], crate["folder"], hero["tag"], hero["aim_height"]), ("Characters", "Props", "Hero", 100.0))
        self.assertEqual((hero["animation"]["start_frame"], hero["animation"]["end_frame"]), (0, 120))
        self.assertNotIn("animation", crate)
        editor.add_float_keys.assert_called_once()
        self.assertEqual(len(editor.add_float_keys.call_args.args[0]), (2 + 2 + 1) * 6)
        calls = [c.args[0] for c in editor.seq.call_args_list]
        self.assertFalse(set(calls) & UI_TOOLS)
        editor.animation_section.assert_called_once()
        self.assertEqual(editor.animation_section.call_args.args[1:], ("/Game/Chars/AS_Walk", 0, 120))

    def test_audio_sections_default_to_the_sequence_end(self):
        report = apply.build(normalize(CHARACTER_PLAN), self.editor())
        self.assertEqual([(a["start_frame"], a["end_frame"]) for a in report["audio"]], [(0, 120), (15, 45)])

    def test_bad_spawnables_and_audio_are_found_offline(self):
        bad = {**PLAN, "spawnables": [{"id": "A_Wide", "skeletal_mesh": "/Game/A", "static_mesh": "/Game/B", "keys": []},
                                      {"id": "Prop", "static_mesh": "/Game/B", "keys": [{"time": 0, "location": [0, 0, 0]}],
                                       "animation": {"asset": "/Game/Anim", "end": 1}}],
               "audio": [{"asset": "Sting", "start": 2, "end": 1}],
               "actors": [{"actor": "Hero", "keys": [{"time": 0, "offset": [0, 0, 0]}]}]}
        found = rules(validate(normalize(bad)))
        self.assertTrue({"spawnable_id", "spawnable_mesh", "key_order", "animation", "audio", "mode_conflict"} <= found, found)

    def test_ui_builder_refuses_spawnables_before_any_write(self):
        editor = self.editor()
        with self.assertRaisesRegex(RuntimeError, "background mode"):
            apply.build(normalize(CHARACTER_PLAN), editor, allow_editor_ui=True)
        editor.seq.assert_not_called()


class PreviewTests(unittest.TestCase):
    REPORT = {"cameras": {"A": {"keys": [{"frame": 0, "location": [1, 2, 3], "rotation": [-10, 30, 0]},
                                         {"frame": 30, "location": [4, 5, 6], "rotation": [-10, 40]},
                                         {"frame": 60, "location": [7, 8, 9], "rotation": [-5, 50, 2]}]},
                          "B": {"keys": [{"frame": 60, "location": [0, 0, 0]}]}}}

    def test_first_and_last_key_by_default_and_every_key_on_request(self):
        import sequence_preview as preview
        rows = preview.poses(self.REPORT, all_keys=False)
        self.assertEqual([(r["camera"], r["frame"]) for r in rows], [("A", 0), ("A", 60)])     # B has no rotation: skipped
        self.assertEqual(rows[1]["pose"]["rotation"], {"pitch": -5, "yaw": 50, "roll": 2})
        self.assertEqual(len(preview.poses(self.REPORT, all_keys=True)), 3)
        self.assertEqual(preview.poses(self.REPORT, True)[1]["pose"]["rotation"]["roll"], 0.0)


class MasterPlanTests(unittest.TestCase):
    MASTER = {"sequence": {"path": "/Game/Cine/SEQ010_Intro/LS_SEQ010_Intro_Master", "fps": 30},
              "subsequences": [{"sequence": "/Game/Cine/SEQ010_Intro/Shots/LS_SEQ010_Intro_SH0010", "start": 0, "end": 4},
                               {"sequence": "/Game/Cine/SEQ010_Intro/Shots/LS_SEQ010_Intro_SH0020", "start": 4, "end": 8}]}

    def test_range_comes_from_the_shots_and_plan_is_clean(self):
        plan = normalize(self.MASTER)
        self.assertEqual((plan["sequence"]["start_frame"], plan["sequence"]["end_frame"]), (0, 240))
        self.assertEqual(validate(plan), [])

    def test_shot_problems_are_found_offline(self):
        bad = {"sequence": {"path": "/Game/Cine/Master", "fps": 30, "seconds": 10},
               "subsequences": [{"sequence": "/Game/Cine/LS_A", "start": 1, "end": 4},
                                {"sequence": "/Game/Cine/LS_B", "start": 3, "end": 6},
                                {"sequence": "/Game/Cine/Master", "start": 6, "end": 6}]}
        found = rules(validate(normalize(bad)))
        self.assertTrue({"naming", "shot_gap", "shot_overlap", "subsequence_path", "subsequence_range"} <= found, found)

    def test_master_build_adds_shot_sections_after_checking_the_shots_exist(self):
        editor = fake_editor()
        editor.asset_exists.side_effect = lambda path: path.endswith(("SH0010", "SH0020"))
        report = apply.build(normalize(self.MASTER), editor)
        self.assertEqual([(s["start_frame"], s["end_frame"]) for s in report["subsequences"]], [(0, 120), (120, 240)])
        subs = [c.args[1]["refPath"] for c in editor.add_shot_section.call_args_list]
        self.assertTrue(subs[0].endswith("LS_SEQ010_Intro_SH0010.LS_SEQ010_Intro_SH0010"))

    def test_missing_shot_sequence_stops_before_creation(self):
        editor = fake_editor()
        with self.assertRaisesRegex(RuntimeError, "does not exist"):
            apply.build(normalize(self.MASTER), editor)
        self.assertNotIn("create_level_sequence", [c.args[0] for c in editor.seq.call_args_list])


class EditorHelperTests(unittest.TestCase):
    def setUp(self):
        # The throttle marker lives in the client state directory; never touch the user's real one from a test.
        self.state = tempfile.TemporaryDirectory()
        self.addCleanup(self.state.cleanup)
        env = patch.dict(os.environ, {"UE_MCP_CACHE_DIR": self.state.name})
        env.start()
        self.addCleanup(env.stop)

    def throttle_editor(self, value):
        e = self.editor()
        state = {"value": value}
        writes = []

        def call(toolset, tool, **args):
            if tool == "GetSectionPropertyValues":
                return json.dumps({THROTTLE_PROPERTY: state["value"]})
            if tool == "SetSectionProperties":
                state["value"] = json.loads(args["propertiesJson"])[THROTTLE_PROPERTY]
                writes.append(state["value"])
                return True
            raise AssertionError(tool)
        e.call = call
        return e, state, writes

    def test_crashed_run_is_recovered_by_the_next_call_even_without_the_flag(self):
        marker = Path(self.state.name) / "throttle-restore.json"
        e, state, writes = self.throttle_editor(True)
        with self.assertRaises(KeyboardInterrupt):                  # simulate a killed run: no restore happens
            gen = e.unthrottled(True)
            gen.__enter__()
            self.assertTrue(marker.is_file())
            self.assertFalse(state["value"])
            raise KeyboardInterrupt
        e2, state2, writes2 = self.throttle_editor(False)           # next process: preference still off on disk
        with e2.unthrottled(False) as info:
            self.assertTrue(state2["value"])
        self.assertEqual((writes2, info.get("recovered"), marker.exists()), ([True], True, False))

    def test_marker_is_dropped_when_the_preference_is_already_back_on(self):
        marker = Path(self.state.name) / "throttle-restore.json"
        marker.write_text("{}", encoding="utf-8")
        e, state, writes = self.throttle_editor(True)
        with e.unthrottled(False) as info:
            pass
        self.assertEqual((writes, marker.exists(), info), ([], False, {"before": True, "changed": False}))

    def editor(self):
        e = Editor.__new__(Editor)
        e.calls, e.client, e.project = [], Mock(), "Project"
        e.client.resolve_toolset.return_value = "animation_toolset.toolsets.keyframing.SequencerKeyframingTools"
        return e

    def test_dotted_property_path_is_refused_before_reaching_the_editor(self):
        e = self.editor()
        track = {"refPath": "LS:MovieScene_0.Float_0"}
        with self.assertRaisesRegex(RuntimeError, "corrupts memory"):
            e.seq("set_property_name_and_path", track=track, display_name="CurrentFocalLength",
                  property_path="CameraComponent.CurrentFocalLength")
        e.client.call_resolved_tool.assert_not_called()
        e.client.call_resolved_tool.return_value = True
        e.seq("set_property_name_and_path", track=track, display_name="CurrentFocalLength", property_path="CurrentFocalLength")
        e.set_struct_property_path(track, "ManualFocusDistance", "FocusSettings.ManualFocusDistance")
        self.assertEqual(e.client.call_resolved_tool.call_count, 2)
        with self.assertRaises(RuntimeError):                       # the allowance does not outlive the helper
            e.seq("set_property_name_and_path", track=track, display_name="X", property_path="A.B")

    def test_default_object_paths(self):
        self.assertEqual(default_object_ref(CINE_CAMERA), {"refPath": "/Script/CinematicCamera.Default__CineCameraActor"})
        self.assertEqual(default_object_ref("/Game/BP/BP_Cam.BP_Cam_C"), {"refPath": "/Game/BP/BP_Cam.Default__BP_Cam_C"})

    def test_batched_keys_use_chunked_scripts_and_check_the_count(self):
        e = self.editor()
        e.client.run_tool_script.side_effect = lambda code: {"keys": len(json.loads(json.loads(code.split("json.loads(", 1)[1].split(")\n", 1)[0])))}
        section = {"refPath": "LS:MovieScene_0.T.S"}
        rows = [[section, "Location.X", i, float(i), "cubic"] for i in range(KEYS_PER_SCRIPT + 5)]
        self.assertEqual(e.add_float_keys(rows), {"keys": KEYS_PER_SCRIPT + 5, "scripts": 2})
        code = e.client.run_tool_script.call_args_list[0].args[0]
        compile(code, "<script>", "exec")                                   # the script itself is valid Python
        self.assertIn("SequencerKeyframingTools.add_key_float", code)
        self.assertIn("def run():", code)
        e.client.call_resolved_tool.assert_not_called()

    def test_failed_or_short_script_is_never_retried(self):
        section = {"refPath": "LS:MovieScene_0.T.S"}
        rows = [[section, "Location.X", 0, 1.0, "cubic"], [section, "Location.X", 30, 2.0, "cubic"]]
        for outcome in (TimeoutError("lost"), {"keys": 1}, None):
            e = self.editor()
            e.client.run_tool_script.side_effect = [outcome] if isinstance(outcome, Exception) else None
            if not isinstance(outcome, Exception):
                e.client.run_tool_script.return_value = outcome
            with self.subTest(outcome=outcome), self.assertRaisesRegex(RuntimeError, "[Rr]ead the channels back"):
                e.add_float_keys(rows)
            self.assertEqual(e.client.run_tool_script.call_count, 1)

    def test_throttle_is_restored_even_when_the_build_fails(self):
        e = self.editor()
        state = {"value": True}
        writes = []

        def call(toolset, tool, **args):
            if tool == "GetSectionPropertyValues":
                return json.dumps({THROTTLE_PROPERTY: state["value"]})
            if tool == "SetSectionProperties":
                state["value"] = json.loads(args["propertiesJson"])[THROTTLE_PROPERTY]
                writes.append(state["value"])
                return True
            raise AssertionError(tool)
        e.call = call
        with self.assertRaises(ValueError):
            with e.unthrottled(True) as info:
                self.assertFalse(state["value"])
                raise ValueError("build failed")
        self.assertEqual((writes, state["value"], info["restored"]), ([False, True], True, True))

    def test_throttle_is_left_alone_without_consent_or_when_unreadable(self):
        e = self.editor()
        e.call = Mock(return_value={THROTTLE_PROPERTY: True})
        with e.unthrottled(False) as info:
            pass
        self.assertEqual(info, {"before": True, "changed": False})
        self.assertEqual([c.args[1] for c in e.call.call_args_list], ["GetSectionPropertyValues"])
        e.call = Mock(side_effect=RuntimeError("toolset disabled"))
        with e.unthrottled(True) as info:
            pass
        self.assertEqual(info, {"before": None, "changed": False})

    def test_lens_is_written_to_the_template_component_and_read_back(self):
        e = self.editor()
        store = {}

        def call(toolset, tool, **args):
            self.assertTrue(args["instance"]["refPath"].endswith("Default__CineCameraActor_0.CameraComponent"))
            if tool == "set_properties":
                store.update(json.loads(args["values"]))
                return True
            return {**store, "focusSettings": {**store.get("focusSettings", {}), "trackingFocusSettings": {}}}
        e.call = call
        template = {"refPath": "LS:MovieScene_0.Default__CineCameraActor_0"}
        self.assertEqual(e.set_template_lens(template, focal=50, focus=420),
                         {"focal": 50.0, "focus": 420.0, "focus_method": "Manual"})
        self.assertEqual(e.set_template_lens(template), {})

    def test_lens_readback_mismatch_fails(self):
        e = self.editor()
        e.call = lambda toolset, tool, **args: True if tool == "set_properties" else {"currentFocalLength": 35}
        with self.assertRaisesRegex(RuntimeError, "readback differs"):
            e.set_template_lens({"refPath": "LS:MovieScene_0.Default__CineCameraActor_0"}, focal=50)

    def test_template_lookup_claims_one_new_object(self):
        e = self.editor()
        existing = {f"{SEQ['refPath']}:MovieScene_0.Default__CineCameraActor_{i}" for i in (0, 1)}

        def call(toolset, tool, **args):
            if args["instance"]["refPath"] in existing:
                return {"refPath": CINE_CAMERA}
            raise RuntimeError("not valid Object")
        e.call = call
        claimed = set()
        with self.assertRaisesRegex(RuntimeError, "found 2"):
            e.spawnable_template(SEQ, CINE_CAMERA, claimed)                 # ambiguous: never guess
        claimed = {f"{SEQ['refPath']}:MovieScene_0.Default__CineCameraActor_0"}
        self.assertTrue(e.spawnable_template(SEQ, CINE_CAMERA, claimed)["refPath"].endswith("_1"))
        self.assertEqual(len(claimed), 2)

    def test_shot_section_requires_sub_sequence_readback(self):
        e = self.editor()
        e.seq = Mock(side_effect=lambda tool, **kw: {"refPath": "Master:MovieScene_0.Shots.Section_0"} if tool == "add_section" else True)
        sub = {"refPath": "/Game/Cine/LS_A.LS_A"}
        e.call = lambda toolset, tool, **args: True if tool == "set_properties" else {"subSequence": {"refPath": "/Game/Cine/LS_A.LS_A"}}
        self.assertEqual(e.add_shot_section({"refPath": "T"}, sub, 0, 120)["refPath"], "Master:MovieScene_0.Shots.Section_0")
        e.call = lambda toolset, tool, **args: True if tool == "set_properties" else {"subSequence": "None"}
        with self.assertRaisesRegex(RuntimeError, "readback"):
            e.add_shot_section({"refPath": "T"}, sub, 0, 120)

    def test_static_lens_ignores_unresolved_values(self):
        self.assertEqual(static_lens({}, [{"focal": 35, "focus": "auto", "aperture": True}]), {"focal": 35.0})
        self.assertEqual(static_lens({}, []), {})


def shot_dump(shots, playback=(0, 240)):
    sections = [{"name": f"Shot{i}", "class": "MovieSceneCinematicShotSection", "start": s, "end": e, "sub_sequence": sub,
                 "channels": []} for i, (s, e, sub) in enumerate(shots)]
    return {"sequence": "/Game/Cine/LS_Master.LS_Master", "display_rate": [30, 1], "tick_resolution": [24000, 1],
            "playback": list(playback), "bindings": [],
            "tracks": [{"name": "Shots", "class": "MovieSceneCinematicShotTrack", "display": "Shots", "sections": sections}]}


class InspectorTests(unittest.TestCase):
    def test_sampler_names_the_shot_sequences_it_does_not_enter(self):
        from sequence_sample import shot_sequences
        dump = shot_dump([(0, 120, "/Game/Cine/LS_A.LS_A"), (120, 240, None), (240, 300, "/Game/Cine/LS_B.LS_B")])
        self.assertEqual(shot_sequences(dump), ["/Game/Cine/LS_A", "/Game/Cine/LS_B"])
        self.assertEqual(shot_sequences({**dump, "tracks": []}), [])

    def test_master_summary_lists_its_shots(self):
        dump = shot_dump([(0, 120, "/Game/Cine/LS_A.LS_A"), (120, 240, "/Game/Cine/LS_B.LS_B")])
        self.assertEqual(lint(dump), [])
        self.assertEqual(summarize(dump)["shots"], [{"sequence": "/Game/Cine/LS_A.LS_A", "start": 0, "end": 120},
                                                   {"sequence": "/Game/Cine/LS_B.LS_B", "start": 120, "end": 240}])

    def test_shot_gap_overlap_and_missing_sequence(self):
        found = rules(lint(shot_dump([(10, 100, None), (90, 200, "/Game/Cine/LS_B.LS_B")])))
        self.assertTrue({"shot_gap", "shot_overlap", "shot_without_sequence"} <= found, found)

    def editor(self, python):
        ref = lambda path: {"refPath": path}
        binding = {"bindingId": "AB-CD", "sequence": ref("/Game/T/LS.LS")}
        cut_track, cut = ref("LS.Cuts"), ref("LS.Cuts.Cut")
        anim_track, anim = ref("LS.Anim"), ref("LS.Anim.Section")
        shot_track, shot = ref("LS.Shots"), ref("LS.Shots.Shot")
        classes = {"LS.Cuts": "MovieSceneCameraCutTrack", "LS.Cuts.Cut": "MovieSceneCameraCutSection",
                   "LS.Anim": "MovieSceneSkeletalAnimationTrack", "LS.Anim.Section": "MovieSceneSkeletalAnimationSection",
                   "LS.Shots": "MovieSceneCinematicShotTrack", "LS.Shots.Shot": "MovieSceneCinematicShotSection"}
        editor = Mock()

        def seq(tool, **kw):
            if tool in ("get_display_rate", "get_tick_resolution"): return {"numerator": 30, "denominator": 1}
            if tool == "get_playback_range": return {"start": 0, "end": 60}
            if tool == "get_bindings": return [binding]
            if tool == "get_binding_name": return "CAM_SH0010_A_Wide"
            if tool == "get_tracks_on_binding": return [anim_track]
            if tool == "get_tracks_on_sequence": return [cut_track, shot_track]
            if tool == "get_sections": return {"LS.Cuts": [cut], "LS.Anim": [anim], "LS.Shots": [shot]}[kw["track"]["refPath"]]
            if tool in ("has_section_start_frame", "has_section_end_frame"): return True
            if tool == "get_section_range": return {"start": 0, "end": 60}
            if tool == "get_track_display_name": return ""
            return []
        editor.seq.side_effect = seq
        editor.key.return_value = []

        def call(toolset, tool, **kw):
            if tool == "get_class":
                return ref("/Script/MovieSceneTracks." + classes[kw["instance"]["refPath"]])
            return {"subSequence": {"refPath": "/Game/T/LS_Shot.LS_Shot"}}
        editor.call.side_effect = call
        editor.camera_binding_id.return_value = {"guid": "AB-CD", "sequenceId": 0, "resolveParentIndex": 0}
        editor.python.side_effect = python
        return editor

    def test_without_remote_execution_the_structure_is_still_reported(self):
        def no_remote(script, **kw):
            raise RuntimeError("No editor answered Python Remote Execution discovery")
        dump = mcp_dump(self.editor(no_remote), "/Game/T/LS")
        self.assertIn("Remote Execution", dump["metadata_unavailable"])
        self.assertEqual(summarize(dump)["cameras"], ["CAM_SH0010_A_Wide"])     # the cut selects it
        self.assertEqual(summarize(dump)["shots"][0]["sequence"], "/Game/T/LS_Shot.LS_Shot")
        found = lint(dump)
        self.assertEqual({f["rule"]: f["severity"] for f in found}, {"metadata_unavailable": "info"})

    def test_with_remote_execution_metadata_is_used_as_before(self):
        python = lambda script, **kw: {"bindings": {"ABCD": {"name": "CineCameraActor", "parent": None,
                                                              "object_class": "/Script/CinematicCamera.CineCameraActor",
                                                              "is_camera": True}},
                                       "sections": {"LS.Anim.Section": {"animation": None}}}
        dump = mcp_dump(self.editor(python), "/Game/T/LS")
        self.assertIsNone(dump["metadata_unavailable"])
        self.assertEqual(rules(lint(dump)), {"animation_missing"})


if __name__ == "__main__":
    unittest.main()
