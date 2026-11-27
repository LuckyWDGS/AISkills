"""umg_build: spec validation, checks before the first write, build order, readback, and the throttle guard."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import umg_build as ub
from ue_mcp import throttle as th

WBP = "/Game/T/WBP_T"
REF = f"{WBP}.WBP_T"
SPEC = {"widget_blueprint": WBP,
        "root": {"name": "Canvas_Root", "class": "CanvasPanel", "children": [
            {"name": "VBox_Menu", "class": "VerticalBox", "slot": {"bAutoSize": True, "layoutData": {"alignment": {"x": 0.5, "y": 0.5}}},
             "children": [
                 {"name": "Text_Title", "class": "TextBlock", "props": {"text": "主菜单", "font": {"size": 48}},
                  "slot": {"horizontalAlignment": "HAlign_Center"}},
                 {"name": "Btn_Start", "class": "Button", "events": ["OnClicked"],
                  "children": [{"name": "Text_Start", "class": "TextBlock", "props": {"text": "开始"}}]}]}]}}
PANELS = {"CanvasPanel": True, "VerticalBox": True, "Button": True, "TextBlock": False, "Image": False}
VARIABLE_BY_DEFAULT = {"Button", "Image"}


def rules(findings):
    return {f["rule"] for f in findings}


def merge(target, values):
    for key, value in values.items():
        if isinstance(value, dict) and isinstance(target.get(key), dict):
            merge(target[key], value)
        else:
            target[key] = value


class FakeEditor:
    """Just enough of UMGToolSet, ObjectTools, AssetTools and BlueprintTools to build and read back a tree."""

    def __init__(self, *, exists=False, rows=(), lose_writes_to=None, compile_ok=True):
        self.exists, self.lose_writes_to, self.compile_ok = exists, lose_writes_to, compile_ok
        self.rows = [dict(r) for r in rows]
        self.calls, self.sent, self.store, self.event_nodes, self.saved = [], [], {}, [], []

    def row(self, name, cls, parent):
        tree = f"{REF}:WidgetTree"
        return {"widget": {"refPath": f"{tree}.{name}"}, "widgetName": name, "widgetClassPath": {"refPath": f"/Script/UMG.{cls}"},
                "parent": {"refPath": f"{tree}.{parent}"} if parent else "None",
                "slot": {"refPath": f"{tree}.{parent}.Slot_{name}"} if parent else "None",
                "namedSlotHost": "None", "bIsVariable": cls in VARIABLE_BY_DEFAULT, "bInherited": False}

    def find(self, ref):
        return next(r for r in self.rows if r["widget"]["refPath"] == ref["refPath"])

    def call_resolved_tool(self, toolset, tool, args):
        self.calls.append(tool)
        self.sent.append((tool, args))
        if tool == "GetWidgetClassInfo":
            name = args["widgetClass"]["refPath"].rsplit(".", 1)[-1]
            if name not in PANELS:
                raise RuntimeError(f"Parameter error: {args['widgetClass']['refPath']} is not valid Class")
            return {"widgetClass": args["widgetClass"], "bIsPanel": PANELS[name], "category": "通用"}
        if tool == "exists":
            return self.exists
        if tool == "CreateWidgetBlueprint":
            self.exists = True
            return {"refPath": f"{args['folderPath']}/{args['assetName']}.{args['assetName']}"}
        if tool == "GetWidgets":
            return {"info": {"parentClass": {"refPath": ub.USER_WIDGET}, "widgetCount": len(self.rows)}, "widgets": [dict(r) for r in self.rows]}
        if tool == "AddWidget":
            if "parentWidget" not in args and self.rows:
                raise RuntimeError("AddWidget: '控件不能拥有子项。'.")
            parent = args["parentWidget"]["refPath"].rsplit(".", 1)[-1] if "parentWidget" in args else None
            row = self.row(args["widgetDisplayName"], args["widgetClass"]["refPath"].rsplit(".", 1)[-1], parent)
            self.rows.append(row)
            return dict(row)
        if tool == "set_properties":
            if not isinstance(args["values"], str):
                return False                                   # the real tool: a dict changes nothing and returns false
            if self.lose_writes_to not in args["instance"]["refPath"] if self.lose_writes_to else True:
                merge(self.store.setdefault(args["instance"]["refPath"], {}), json.loads(args["values"]))
            return True
        if tool == "get_properties":
            have = self.store.get(args["instance"]["refPath"], {})
            return json.dumps({name: have.get(name, "") for name in args["properties"]}, ensure_ascii=False)
        if tool == "ToggleWidgetAsVariable":
            self.find(args["widget"])["bIsVariable"] = args["bIsVariable"]
            return None
        if tool == "CompileWidgetBlueprint":
            return self.compile_ok
        if tool == "BindToEventProperty":
            owner = next(r for r in self.rows if r["widgetName"] == args["propertyName"])
            if not owner["bIsVariable"]:
                raise RuntimeError("未能找到控件变量")
            self.event_nodes.append(f"K2Node_ComponentBoundEvent_{len(self.event_nodes)}")
            return True
        if tool == "get_graph":
            return {"refPath": f"{REF}:EventGraph"}
        if tool == "find_nodes":
            return [{"refPath": f"{REF}:EventGraph.{n}"} for n in ["K2Node_Event_0", *self.event_nodes]]
        if tool == "save_assets":
            self.saved.extend(args["asset_paths"])
            return True
        raise AssertionError(tool)


def builder(fake):
    b = ub.Builder.__new__(ub.Builder)
    b.client, b.unwrap, b.steps = fake, (lambda value: value), []
    return b


class SpecTests(unittest.TestCase):
    def test_valid_spec_has_no_findings(self):
        self.assertEqual(ub.validate(SPEC), [])

    def test_shape_problems_are_found_offline(self):
        bad = {"widget_blueprint": "/Game/T/WBP_T", "root": {"name": "Canvas Root", "class": "CanvasPanel", "slot": {"zOrder": 1}, "children": [
            {"name": "A", "class": "TextBlock", "props": ["text"]}, {"name": "A"}, {"name": "B", "class": "Button", "events": "OnClicked"},
            {"name": "C", "class": "Button", "events": ["OnClicked"], "variable": False}, {"name": "D", "class": "Image", "children": {}}, 7]}}
        self.assertTrue({"widget_name", "widget_class", "props", "events", "event_variable", "children", "widget"} <= rules(ub.validate(bad)))
        self.assertIn("root_slot", rules(ub.validate({"widget_blueprint": WBP, "root": {"name": "R", "class": "Overlay", "slot": {"a": 1}}})))

    def test_target_and_tree_rules(self):
        self.assertIn("target", rules(ub.validate({"widget_blueprint": "WBP_T", "root": {"name": "R", "class": "Overlay"}})))
        self.assertIn("target", rules(ub.validate({"widget_blueprint": f"{WBP}.WBP_T", "root": {"name": "R", "class": "Overlay"}})))
        self.assertIn("naming", rules(ub.validate({"widget_blueprint": "/Game/T/MainMenu", "root": {"name": "R", "class": "Overlay"}})))
        for spec in ({"widget_blueprint": WBP}, {"widget_blueprint": WBP, "root": {"name": "R", "class": "Overlay"}, "under": "R"},
                     {"widget_blueprint": WBP, "under": "R"}):
            with self.subTest(spec=spec):
                self.assertIn("tree", rules(ub.validate(spec)))
        self.assertEqual(ub.validate({"widget_blueprint": WBP, "under": "VBox", "children": [{"name": "X", "class": "Image", "slot": {"a": 1}}]}), [])

    def test_class_names_resolve_to_class_paths(self):
        self.assertEqual(ub.class_path("TextBlock"), "/Script/UMG.TextBlock")
        self.assertEqual(ub.class_path("/Script/CommonUI.CommonTextBlock"), "/Script/CommonUI.CommonTextBlock")
        self.assertEqual(ub.class_path("/Game/UI/WBP_Item"), "/Game/UI/WBP_Item.WBP_Item_C")
        self.assertTrue(ub.same_class("/Game/UI/WBP_Item.WBP_Item", "/Game/UI/WBP_Item.WBP_Item_C"))
        self.assertFalse(ub.same_class(None, "/Script/UMG.Image"))


class ReadbackValueTests(unittest.TestCase):
    def test_partial_struct_float_noise_and_references(self):
        got = {"font": {"size": 48, "typefaceFontName": "Bold"}, "colorAndOpacity": {"specifiedColor": {"r": 0.800000011920929}},
               "brush": {"resourceObject": {"refPath": "/Game/T/T_Logo.T_Logo"}}, "bAutoSize": True}
        want = {"font": {"size": 48}, "colorAndOpacity": {"specifiedColor": {"r": 0.8}},
                "brush": {"resourceObject": {"refPath": "/Game/T/T_Logo"}}, "bAutoSize": True}
        self.assertEqual(ub.mismatches(want, got), [])

    def test_differences_name_the_path(self):
        got = {"font": {"size": 24}, "bAutoSize": 1, "brush": {"resourceObject": "None"}, "text": "文本块"}
        want = {"font": {"size": 48}, "bAutoSize": True, "brush": {"resourceObject": {"refPath": "/Game/T/T_Logo"}}, "text": "主菜单", "zOrder": 2}
        found = ub.mismatches(want, got)
        for path in ("font.size", "bAutoSize", "brush.resourceObject", "text", "zOrder: not returned"):
            self.assertTrue(any(m.startswith(path) for m in found), (path, found))


class BuildTests(unittest.TestCase):
    def test_creates_the_blueprint_and_builds_in_tree_order(self):
        fake = FakeEditor()
        report = builder(fake).build(SPEC)
        self.assertTrue(report["created_blueprint"])
        self.assertEqual(report["created"], ["Canvas_Root", "VBox_Menu", "Text_Title", "Btn_Start", "Text_Start"])
        self.assertEqual([w["mismatches"] for w in report["widgets"]], [[]] * 5)
        self.assertEqual(report["events"], [{"widget": "Btn_Start", "event": "OnClicked"}])
        self.assertEqual(report["event_nodes"], ["K2Node_ComponentBoundEvent_0"])
        self.assertTrue(report["compiled"])
        self.assertEqual(fake.saved, [])                              # nothing is saved without save=True

    def test_values_are_json_strings_and_children_name_their_parent(self):
        fake = FakeEditor()
        builder(fake).build(SPEC)
        writes = [args for tool, args in fake.sent if tool == "set_properties"]
        self.assertTrue(writes and all(isinstance(a["values"], str) for a in writes))
        self.assertIn("主菜单", writes[1]["values"])                   # not \\u-escaped: the report and logs stay readable
        adds = [args for tool, args in fake.sent if tool == "AddWidget"]
        self.assertNotIn("parentWidget", adds[0])
        self.assertTrue(all(a["parentWidget"]["refPath"].startswith(REF) for a in adds[1:]))
        self.assertEqual(fake.store[f"{REF}:WidgetTree.VBox_Menu.Slot_Text_Title"]["horizontalAlignment"], "HAlign_Center")

    def test_events_bind_after_a_compile_and_the_build_compiles_last(self):
        fake = FakeEditor()
        builder(fake).build(SPEC)
        bind = fake.calls.index("BindToEventProperty")
        self.assertIn("CompileWidgetBlueprint", fake.calls[:bind])
        self.assertEqual(fake.calls.index("AddWidget") < bind, True)
        self.assertEqual([c for c in fake.calls if c in ("CompileWidgetBlueprint", "GetWidgets")][-2:], ["CompileWidgetBlueprint", "GetWidgets"])

    def test_a_widget_with_events_becomes_a_variable_first(self):
        spec = {"widget_blueprint": WBP, "root": {"name": "Canvas_Root", "class": "CanvasPanel", "children": [
            {"name": "Text_Link", "class": "TextBlock", "events": ["OnClicked"]}, {"name": "Img_Icon", "class": "Image", "variable": False}]}}
        fake = FakeEditor()
        report = builder(fake).build(spec)
        toggles = [(a["widget"]["refPath"].rsplit(".", 1)[-1], a["bIsVariable"]) for tool, a in fake.sent if tool == "ToggleWidgetAsVariable"]
        self.assertEqual(toggles, [("Text_Link", True), ("Img_Icon", False)])
        self.assertEqual([w["variable"] for w in report["widgets"]], [False, True, False])

    def test_unknown_class_stops_before_any_write(self):
        spec = {"widget_blueprint": WBP, "root": {"name": "Canvas_Root", "class": "CanvasPanel", "children": [{"name": "X", "class": "NoSuchWidget"}]}}
        fake = FakeEditor()
        with self.assertRaisesRegex(RuntimeError, "not valid Class"):
            builder(fake).build(spec)
        self.assertEqual(set(fake.calls), {"GetWidgetClassInfo"})

    def test_children_under_a_non_panel_stop_before_any_write(self):
        spec = {"widget_blueprint": WBP, "root": {"name": "Text_Root", "class": "TextBlock", "children": [{"name": "X", "class": "Image"}]}}
        fake = FakeEditor()
        with self.assertRaisesRegex(RuntimeError, "not a panel"):
            builder(fake).build(spec)
        self.assertNotIn("CreateWidgetBlueprint", fake.calls)

    def test_an_existing_tree_is_never_rebuilt(self):
        fake = FakeEditor(exists=True)
        fake.rows = [fake.row("Canvas_Root", "CanvasPanel", None)]
        with self.assertRaisesRegex(RuntimeError, "already has 1 widgets"):
            builder(fake).build(SPEC)
        self.assertNotIn("AddWidget", fake.calls)

    def test_under_adds_to_an_existing_panel(self):
        fake = FakeEditor(exists=True)
        fake.rows = [fake.row("Canvas_Root", "CanvasPanel", None), fake.row("VBox_Menu", "VerticalBox", "Canvas_Root")]
        spec = {"widget_blueprint": WBP, "under": "VBox_Menu", "children": [{"name": "Img_Logo", "class": "Image", "slot": {"padding": {"top": 8}}}]}
        report = builder(fake).build(spec)
        self.assertFalse(report["created_blueprint"])
        add = next(a for tool, a in fake.sent if tool == "AddWidget")
        self.assertEqual(add["parentWidget"]["refPath"], f"{REF}:WidgetTree.VBox_Menu")
        self.assertEqual(report["widgets"][0]["parent"], "VBox_Menu")

    def test_under_needs_the_panel_and_free_names(self):
        fake = FakeEditor(exists=True)
        fake.rows = [fake.row("Canvas_Root", "CanvasPanel", None)]
        with self.assertRaisesRegex(RuntimeError, "it has: Canvas_Root"):
            builder(fake).build({"widget_blueprint": WBP, "under": "VBox_Menu", "children": [{"name": "X", "class": "Image"}]})
        with self.assertRaisesRegex(RuntimeError, "already has widgets named: Canvas_Root"):
            builder(fake).build({"widget_blueprint": WBP, "under": "Canvas_Root", "children": [{"name": "Canvas_Root", "class": "Image"}]})
        with self.assertRaisesRegex(RuntimeError, "does not exist"):
            builder(FakeEditor()).build({"widget_blueprint": WBP, "under": "Canvas_Root", "children": [{"name": "X", "class": "Image"}]})
        self.assertNotIn("AddWidget", fake.calls)

    def test_a_write_that_did_not_land_fails_the_readback_and_is_not_saved(self):
        fake = FakeEditor(lose_writes_to="Slot_Text_Title")
        with self.assertRaisesRegex(RuntimeError, "readback differs.*Text_Title: slot.horizontalAlignment"):
            builder(fake).build(SPEC, save=True)
        self.assertEqual(fake.saved, [])

    def test_failed_compile_stops_the_build(self):
        with self.assertRaisesRegex(RuntimeError, "compile failed before binding events"):
            builder(FakeEditor(compile_ok=False)).build(SPEC)

    def test_save_runs_only_after_a_clean_readback(self):
        fake = FakeEditor()
        report = builder(fake).build(SPEC, save=True)
        self.assertEqual((fake.saved, report["saved"], fake.calls[-1]), ([WBP], True, "save_assets"))


class ReadTests(unittest.TestCase):
    def test_rows_nest_by_parent_and_named_slot_host(self):
        fake = FakeEditor()
        rows = [fake.row("Canvas_Root", "CanvasPanel", None), fake.row("Btn_Start", "Button", "Canvas_Root"), fake.row("Text_Start", "TextBlock", "Btn_Start")]
        slotted = {**fake.row("Img_Header", "Image", None), "namedSlotHost": rows[1]["widget"]}
        tree = ub.nested([*rows, slotted])
        self.assertEqual([n["name"] for n in tree], ["Canvas_Root"])
        button = tree[0]["children"][0]
        self.assertEqual([(c["name"], c.get("named_slot_host")) for c in button["children"]], [("Text_Start", None), ("Img_Header", "Btn_Start")])
        self.assertTrue(button["variable"])

    def test_designer_box_spans_the_designer_overlay_only(self):
        snapshot = "\n".join([
            'window "WBP_T" [pos=2560,-111 size=2560,1392] [src=SWindow.cpp:1] [ref=w3]',
            '  text "缩放1:1" [pos=2975,13 size=70,25] [src=SDesignerView.cpp:480] [ref=x33]',
            '  button [pos=4426,1224 size=22,19] [src=SDesignerView.cpp:758] [ref=b39]',
            '  text "细节" [pos=4480,10 size=30,15] [src=SDetailsView.cpp:9] [ref=x40]'])
        self.assertEqual(ub.designer_box(snapshot), (2975, 13, 4448, 1243))
        self.assertIsNone(ub.designer_box('window "WBP_T" [pos=0,0 size=10,10] [ref=w1]'))


class ThrottleTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.marker = Path(folder.name) / "throttle-restore.json"
        patcher = patch.object(th, "default_state_dir", return_value=Path(folder.name))
        patcher.start()
        self.addCleanup(patcher.stop)

    class Settings:
        def __init__(self, value=True, available=True):
            self.value, self.available, self.writes = value, available, []

        def call_resolved_tool(self, toolset, tool, args):
            if not self.available:
                raise RuntimeError("toolset not found")
            if tool == "GetSectionPropertyValues":
                return json.dumps({th.THROTTLE: self.value})
            self.value = json.loads(args["propertiesJson"])[th.THROTTLE]
            self.writes.append(self.value)
            return True

    def test_off_for_the_block_and_back_on_even_when_the_block_fails(self):
        client = self.Settings()
        with self.assertRaises(ValueError), th.unthrottled(client, True) as info:
            self.assertTrue(self.marker.is_file())
            self.assertFalse(client.value)
            raise ValueError("build failed")
        self.assertEqual((client.writes, info["restored"], self.marker.exists()), ([False, True], True, False))

    def test_not_enabled_changes_nothing(self):
        client = self.Settings()
        with th.unthrottled(client, False) as info:
            pass
        self.assertEqual((client.writes, info), ([], {"before": True, "changed": False}))

    def test_a_leftover_marker_turns_the_preference_back_on(self):
        client = self.Settings(value=False)
        self.marker.write_text("{}", encoding="utf-8")
        with th.unthrottled(client, False) as info:
            pass
        self.assertEqual((client.writes, info.get("recovered"), self.marker.exists()), ([True], True, False))

    def test_a_preference_the_user_turned_off_is_left_alone(self):
        client = self.Settings(value=False)
        with th.unthrottled(client, True) as info:
            pass
        self.assertEqual((client.writes, info["changed"], self.marker.exists()), ([], False, False))

    def test_unreadable_setting_is_unknown_and_never_written(self):
        client = self.Settings(available=False)
        with th.unthrottled(client, True) as info:
            pass
        self.assertEqual((info["before"], info["changed"], self.marker.exists()), (None, False, False))


if __name__ == "__main__":
    unittest.main()
