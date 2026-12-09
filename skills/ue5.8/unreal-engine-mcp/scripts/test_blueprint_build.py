"""blueprint_build: spec validation, type resolution, wiring with two-sided readback, and the session preflight notes."""

import unittest
from unittest.mock import Mock

import blueprint_build as bb
from ue_mcp import preflight as pf

BP = "/Game/T/BP_T.BP_T"
SPEC = {"blueprint": "/Game/T/BP_T", "graph": "DebugLog",
        "nodes": [{"id": "entry", "entry": True},
                  {"id": "branch", "type": "分支", "pos": [300, 0]},
                  {"id": "print", "type_id": "开发|PrintString", "pos": [600, 0], "values": {"bPrintToScreen": "false"}}],
        "wires": [["entry.then", "branch.execute"], ["branch.then", "print.execute"], ["entry.Message", "print.InString"]]}


TINT = "外观|SetColorandOpacity"
LOOP = "Utilities|Array|ForEachLoop"
TINT_CATALOG = [TINT, TINT, TINT, "按钮|外观|SetColorandOpacity", "工具|流程控制|分支", LOOP, LOOP,
                "工具|运算符|等于（==）", "事件分发器|创建事件", "默认|BindEventtoOnSlotClicked"]


def tint_spec(*nodes):
    return {"blueprint": "/Game/T/BP_T", "graph": "DebugLog", "nodes": [{"id": "entry", "entry": True}, *nodes],
            "wires": [["entry.then", f"{nodes[-1]['id']}.execute"]]}


def rules(findings):
    return {f["rule"] for f in findings}


class FakeEditor:
    """Just enough of BlueprintTools: nodes with pins, connect_pins updating both ends, set_pin_value."""

    # One function declared on three classes, as the UE 5.8.4 zh-CN catalog lists it; create_node without a class
    # takes the first owner, a class that does not own it fails (both measured live).
    OWNERS = {TINT: ["/Script/UMG.UserWidget", "/Script/UMG.Image", "/Script/UMG.TextBlock"]}
    TARGETED = {TINT}                                       # ForEachLoop and struct nodes are listed twice, no self pin

    def __init__(self, *, drop_back_link=False, catalog=None):
        self.catalog = catalog or ["工具|流程控制|分支", "类|PCG分支设置|获取OutputtoB"]
        self.drop_back_link, self.calls, self.count, self.created, self.bound, self.moved = drop_back_link, [], 0, [], {}, {}
        self.nodes = {"K2Node_FunctionEntry_0": self.node("K2Node_FunctionEntry_0", [], ["then", "Message"])}

    def node(self, name, inputs, outputs):
        ref = {"refPath": f"{BP}:DebugLog.{name}"}
        pin = lambda n, d, i: {"name": n, "value": "", "pin_id": {"node": ref, "direction": d, "index_id": i}, "connected_pins": []}  # noqa: E731
        return {"node": ref, "input_pins": [pin(n, "EGPD_Input", i) for i, n in enumerate(inputs)],
                "output_pins": [pin(n, "EGPD_Output", i) for i, n in enumerate(outputs)]}

    def pin(self, pin_id):
        row = self.nodes[pin_id["node"]["refPath"].rsplit(".", 1)[-1]]
        pins = row["output_pins"] if pin_id["direction"] == "EGPD_Output" else row["input_pins"]
        return pins[pin_id["index_id"]]

    def call_resolved_tool(self, toolset, tool, args):
        self.calls.append(tool)
        if tool == "get_graph":
            return {"refPath": f"{BP}:DebugLog"}
        if tool == "find_nodes":
            return [row["node"] for row in self.nodes.values()]
        if tool == "find_node_types":
            return [c for c in self.catalog if args["type_id_filter"] in c]
        if tool == "create_node":
            owner = None
            if args["type_id"] in self.OWNERS:
                owners = self.OWNERS[args["type_id"]]
                owner = args["declaring_class"]["refPath"] if "declaring_class" in args else owners[0]
                if owner not in owners:
                    raise RuntimeError(f"The node could not be created / {args['type_id']} does not exist")
            self.count += 1
            shape = (["execute", "Condition"], ["then", "else"]) if "分支" in args["type_id"] else \
                    (["execute", "self", "InColorAndOpacity"], ["then"]) if owner else \
                    (["execute", "Array"], ["LoopBody", "Array Element"]) if "ForEachLoop" in args["type_id"] else \
                    (["A", "B"], ["ReturnValue"]) if "运算符" in args["type_id"] else \
                    ([], ["OutputDelegate"]) if "创建事件" in args["type_id"] else \
                    (["execute", "Class"], ["then", "ReturnValue"]) if "创建控件" in args["type_id"] else \
                    (["[0]"], ["Array"]) if "创建数组" in args["type_id"] else \
                    (["execute", "self", "Delegate"], ["then"]) if "BindEvent" in args["type_id"] else \
                    (["execute", "InString", "bPrintToScreen"], ["then"])
            name = f"K2Node_{self.count}"
            self.nodes[name] = self.node(name, *shape)
            if "运算符" in args["type_id"]:
                for pin in self.nodes[name]["input_pins"]:
                    pin["wildcard"] = True
            if owner:
                self.nodes[name]["input_pins"][1]["type_id"] = f"{owner.rsplit('.', 1)[-1]} 对象引用"
            self.created.append(args)
            return self.nodes[name]["node"]
        if tool == "get_node_infos":
            return [self.nodes[ref["refPath"].rsplit(".", 1)[-1]] for ref in args["nodes"]]
        if tool == "get_node_type_pins":
            return {"input_pins": [{"name": "execute"}] + ([{"name": "self"}] if args["type_id"] in self.TARGETED else [])}
        if tool == "set_pin_value":
            pin = self.pin(args["pin"])
            if pin.get("wildcard") and not pin["connected_pins"]:
                raise RuntimeError(f"Could not set value {args['value']!r} on pin {pin['name']}.")
            pin["value"] = args["value"]
            return None
        if tool == "set_create_event_function":
            delegate = self.nodes[args["node"]["refPath"].rsplit(".", 1)[-1]]["output_pins"][0]
            if not delegate["connected_pins"]:
                raise RuntimeError("Connect the OutputDelegate pin to a delegate input pin first.")
            self.bound[args["node"]["refPath"]] = args["function_name"]
            return None
        if tool == "set_node_position":
            self.moved[args["node"]["refPath"].rsplit(".", 1)[-1]] = (args["pos"]["x"], args["pos"]["y"])
            return None
        if tool == "add_node_pin":
            row = self.nodes[args["node"]["refPath"].rsplit(".", 1)[-1]]
            index = len(row["input_pins"])
            row["input_pins"].append({"name": f"[{index}]", "value": "", "connected_pins": [],
                                      "pin_id": {"node": row["node"], "direction": "EGPD_Input", "index_id": index}})
            return row["input_pins"][-1]["pin_id"]
        if tool == "get_create_event_function":
            return self.bound.get(args["node"]["refPath"], "")
        if tool == "connect_pins":
            for pin in self.nodes[args["input_pin"]["node"]["refPath"].rsplit(".", 1)[-1]]["input_pins"]:
                pin["wildcard"] = False                     # one wire gives a promotable operator its type
            self.pin(args["output_pin"])["connected_pins"].append(args["input_pin"])
            if not self.drop_back_link:
                self.pin(args["input_pin"])["connected_pins"].append(args["output_pin"])
            return None
        if tool == "compile_blueprint":
            return None
        raise AssertionError(tool)


def builder(fake):
    b = bb.Builder.__new__(bb.Builder)
    b.client, b.unwrap, b.steps = fake, (lambda value: value), []
    return b


class SpecTests(unittest.TestCase):
    def test_valid_spec_has_no_findings(self):
        self.assertEqual(bb.validate(SPEC), [])

    def test_shape_problems_are_found_offline(self):
        bad = {"blueprint": "BP_T", "nodes": [{"id": "a", "type": "X", "type_id": "Y"}, {"id": "a", "pos": [1]}],
               "wires": [["a.then", "ghost.execute"], ["a", "a.b"], ["a.then", "ghost.execute"]]}
        self.assertTrue({"target", "node_id", "node_kind", "pos", "wire"} <= rules(bb.validate(bad)))

    def test_type_must_match_exactly_one_catalog_entry(self):
        catalog = ["工具|流程控制|分支", "类|PCG分支设置|获取OutputtoB", "工具|Casting|CastToBranch"]
        self.assertEqual(bb.pick_type(catalog, "分支"), "工具|流程控制|分支")
        self.assertEqual(bb.pick_type(catalog, "工具|Casting|CastToBranch"), "工具|Casting|CastToBranch")
        for wanted in ("Branch", "Set"):                               # no exact last segment: never a guess
            with self.subTest(wanted=wanted), self.assertRaisesRegex(RuntimeError, "exact type_id"):
                bb.pick_type(catalog + ["A|Set", "B|Set"], wanted)

    def test_a_repeated_id_is_one_type_to_pick_type(self):
        self.assertEqual(bb.pick_type([TINT, TINT, TINT], "SetColorandOpacity"), TINT)
        # A different id with the same last segment is still a different function.
        with self.assertRaisesRegex(RuntimeError, "matches 2 node types"):
            bb.pick_type(TINT_CATALOG, "SetColorandOpacity")

    def test_declaring_class_shape(self):
        good = {"id": "t", "type_id": TINT, "declaring_class": "/Script/UMG.Image"}
        self.assertEqual(bb.validate(tint_spec(good)), [])
        self.assertEqual(bb.validate(tint_spec({**good, "declaring_class": "/Game/UI/WBP_Item"})), [])
        for bad in ({**good, "declaring_class": "Image"}, {**good, "declaring_class": 3}, {**good, "declaring_class": "/Script/UMG."},
                    {"id": "t", "node": "K2Node_1", "declaring_class": "/Script/UMG.Image"}):
            with self.subTest(bad=bad):
                self.assertIn("declaring_class", rules(bb.validate(tint_spec(bad))))

    def test_class_ref(self):
        self.assertEqual(bb.class_ref("/Script/UMG.Image"), "/Script/UMG.Image")
        self.assertEqual(bb.class_ref("/Game/UI/WBP_Item"), "/Game/UI/WBP_Item.WBP_Item_C")
        self.assertEqual(bb.class_ref("/Game/UI/WBP_Item.WBP_Item_C"), "/Game/UI/WBP_Item.WBP_Item_C")


class BuildTests(unittest.TestCase):
    def test_nodes_values_wires_and_compile(self):
        fake = FakeEditor()
        report = builder(fake).build(SPEC)
        self.assertEqual(report["created"], ["K2Node_1", "K2Node_2"])
        self.assertEqual(report["nodes"]["branch"]["type_id"], "工具|流程控制|分支")
        self.assertEqual([w["ok"] for w in report["wires"]], [True, True, True])
        self.assertEqual(report["values"], [{"pin": "print.bPrintToScreen", "value": "false", "readback": "false"}])
        self.assertEqual(fake.calls.count("connect_pins"), 3)
        self.assertEqual(fake.calls[-1], "compile_blueprint")

    def test_one_sided_link_fails_readback_and_does_not_compile(self):
        fake = FakeEditor(drop_back_link=True)
        with self.assertRaisesRegex(RuntimeError, "wire readback failed"):
            builder(fake).build(SPEC)
        self.assertNotIn("compile_blueprint", fake.calls)

    def test_unknown_pin_lists_the_real_pin_names(self):
        spec = {**SPEC, "wires": [["entry.Then2", "branch.execute"]]}
        with self.assertRaisesRegex(RuntimeError, "it has: then, Message"):
            builder(FakeEditor()).build(spec)

    def test_ambiguous_type_stops_before_creating_that_node(self):
        fake = FakeEditor(catalog=["A|分支", "B|分支"])
        with self.assertRaisesRegex(RuntimeError, "matches 2 node types"):
            builder(fake).build(SPEC)
        self.assertNotIn("create_node", fake.calls)

    def test_declaring_class_reaches_create_node_and_the_report(self):
        fake = FakeEditor(catalog=TINT_CATALOG)
        report = builder(fake).build(tint_spec({"id": "img", "type_id": TINT, "declaring_class": "/Script/UMG.Image", "pos": [400, 0]},
                                               {"id": "txt", "type_id": TINT, "declaring_class": "/Script/UMG.TextBlock"}))
        self.assertEqual([a["declaring_class"] for a in fake.created],
                         [{"refPath": "/Script/UMG.Image"}, {"refPath": "/Script/UMG.TextBlock"}])
        self.assertEqual(report["nodes"]["img"], {"node": "K2Node_1", "type_id": TINT, "declaring_class": "/Script/UMG.Image",
                                                  "self_pin_type": "Image 对象引用"})
        self.assertEqual(report["nodes"]["txt"]["self_pin_type"], "TextBlock 对象引用")
        self.assertNotIn("find_node_types", fake.calls)        # an explicit type_id with its class needs no catalog lookup

    def test_shared_type_id_without_class_stops_before_any_write(self):
        # Without the check create_node would silently take the UserWidget function.
        fake = FakeEditor(catalog=TINT_CATALOG)
        spec = tint_spec({"id": "branch", "type": "分支"}, {"id": "tint", "type_id": TINT})
        with self.assertRaisesRegex(RuntimeError, "3 node types share .*" + TINT):
            builder(fake).build(spec)
        self.assertNotIn("create_node", fake.calls)

    def test_a_class_that_does_not_own_the_id_fails_in_create_node(self):
        fake = FakeEditor(catalog=TINT_CATALOG)
        with self.assertRaisesRegex(RuntimeError, "does not exist"):
            builder(fake).build(tint_spec({"id": "tint", "type_id": TINT, "declaring_class": "/Script/UMG.Spacer"}))

    def test_shared_type_without_class_through_type_also_stops(self):
        fake = FakeEditor(catalog=TINT_CATALOG)
        with self.assertRaisesRegex(RuntimeError, "3 node types share"):
            builder(fake).build(tint_spec({"id": "tint", "type": "外观|SetColorandOpacity"}))
        self.assertNotIn("create_node", fake.calls)

    def test_a_repeated_macro_is_created_with_a_note(self):
        fake = FakeEditor(catalog=TINT_CATALOG)
        spec = {"blueprint": "/Game/T/BP_T", "graph": "DebugLog",
                "nodes": [{"id": "entry", "entry": True}, {"id": "loop", "type": "ForEachLoop"}], "wires": []}
        report = builder(fake).build(spec)
        self.assertEqual(report["nodes"]["loop"]["type_id"], LOOP)
        self.assertIn("listed 2 times without a target pin", report["notes"][0])

    def test_values_follow_the_wires_so_wildcards_have_a_type(self):
        fake = FakeEditor(catalog=TINT_CATALOG)
        spec = {"blueprint": "/Game/T/BP_T", "graph": "DebugLog",
                "nodes": [{"id": "entry", "entry": True}, {"id": "eq", "type_id": "工具|运算符|等于（==）", "values": {"B": "3"}}],
                "wires": [["entry.Message", "eq.A"]]}
        report = builder(fake).build(spec)
        self.assertLess(fake.calls.index("connect_pins"), fake.calls.index("set_pin_value"))
        self.assertEqual(report["values"][0]["readback"], "3")

    def test_event_function_is_bound_after_the_delegate_wire_and_read_back(self):
        fake = FakeEditor(catalog=TINT_CATALOG)
        spec = {"blueprint": "/Game/T/BP_T", "graph": "DebugLog",
                "nodes": [{"id": "entry", "entry": True},
                          {"id": "bind", "type_id": "默认|BindEventtoOnSlotClicked"},
                          {"id": "handler", "type_id": "事件分发器|创建事件", "event_function": "HandleSlotClicked"}],
                "wires": [["entry.then", "bind.execute"], ["handler.OutputDelegate", "bind.Delegate"]]}
        report = builder(fake).build(spec)
        self.assertEqual(report["event_functions"],
                         [{"node": "handler", "function": "HandleSlotClicked", "readback": "HandleSlotClicked"}])
        self.assertLess(fake.calls.index("connect_pins"), fake.calls.index("set_create_event_function"))
        bad = {**spec, "nodes": [*spec["nodes"][:2], {**spec["nodes"][2], "event_function": ""}]}
        self.assertIn("event_function", rules(bb.validate(bad)))

    def test_add_pins_and_pre_values_happen_before_the_wires(self):
        fake = FakeEditor(catalog=TINT_CATALOG)
        spec = {"blueprint": "/Game/T/BP_T", "graph": "DebugLog",
                "nodes": [{"id": "entry", "entry": True},
                          {"id": "make", "type_id": "用户界面|创建控件", "pre_values": {"Class": "/Game/UI/WBP_S.WBP_S_C"}},
                          {"id": "arr", "type_id": "工具|Array|创建数组", "add_pins": 2}],
                "wires": [["entry.then", "make.execute"], ["entry.Message", "arr.[2]"]]}
        report = builder(fake).build(spec)
        self.assertEqual(fake.calls.count("add_node_pin"), 2)
        self.assertLess(fake.calls.index("set_pin_value"), fake.calls.index("connect_pins"))
        self.assertEqual(report["values"], [{"pin": "make.Class", "value": "/Game/UI/WBP_S.WBP_S_C", "phase": "pre",
                                             "readback": "/Game/UI/WBP_S.WBP_S_C"}])
        for bad in ({"id": "x", "node": "K2Node_1", "add_pins": 2}, {"id": "x", "type_id": "A", "add_pins": -1},
                    {"id": "x", "type_id": "A", "pre_values": ["Class"]}):
            with self.subTest(bad=bad):
                self.assertTrue(rules(bb.validate({**spec, "nodes": [spec["nodes"][0], bad]})) & {"node_kind", "add_pins", "values"})

    def test_pos_on_an_existing_node_moves_it(self):
        fake = FakeEditor()
        spec = {**SPEC, "nodes": [{"id": "entry", "entry": True, "pos": [-40, 0]}, *SPEC["nodes"][1:]]}
        builder(fake).build(spec)
        self.assertEqual(fake.moved, {"K2Node_FunctionEntry_0": (-40, 0)})
        still = FakeEditor()
        builder(still).build(SPEC)                                 # no pos: existing nodes stay where they are
        self.assertNotIn("set_node_position", still.calls)

    def test_catalog_is_asked_once_per_filter(self):
        fake = FakeEditor(catalog=TINT_CATALOG)
        builder(fake).build(tint_spec({"id": "b1", "type": "分支"}, {"id": "b2", "type": "分支", "pos": [0, 200]}))
        self.assertEqual(fake.calls.count("find_node_types"), 1)


class PreflightTests(unittest.TestCase):
    def client(self, *, throttle=True, remote=False, log=("LogInit: Using OS detected language (zh-CN).",), settings=True):
        client = Mock()

        def call(toolset, tool, args):
            if tool == "IsPIERunning":
                return False
            if toolset == "ConfigSettingsToolset":
                if not settings:
                    raise RuntimeError("toolset not found")
                return {"bThrottleCPUWhenNotForeground": throttle} if args["sectionName"] == "EditorPerformanceSettings" else \
                       {"bRemoteExecution": remote, "remoteExecutionMulticastBindAddress": "127.0.0.1", "remoteExecutionMulticastTtl": 0}
            return list(log)
        client.call_resolved_tool.side_effect = call
        return client

    def test_reports_the_three_facts_and_says_what_they_cost(self):
        report = pf.preflight(self.client())
        self.assertEqual((report["pie_running"], report["background_throttle"], report["editor_language"]), (False, True, "zh-CN"))
        self.assertFalse(report["remote_execution"]["bRemoteExecution"])
        text = " ".join(report["notes"])
        for phrase in ("0.33 s", "annotations_unchecked", "graph DSL"):
            self.assertIn(phrase, text)

    def test_a_quiet_report_when_nothing_is_in_the_way(self):
        report = pf.preflight(self.client(throttle=False, remote=True, log=("LogInit: Using OS detected language (en-US).",)))
        self.assertEqual(report["notes"], [])

    def test_missing_settings_toolset_is_unknown_not_a_failure(self):
        report = pf.preflight(self.client(settings=False, log=()))
        self.assertIsNone(report["background_throttle"])
        self.assertIsNone(report["remote_execution"])
        self.assertEqual(len(report["notes"]), 3)

    def test_preflight_only_reads(self):
        client = self.client()
        pf.preflight(client)
        tools = {c.args[1] for c in client.call_resolved_tool.call_args_list}
        self.assertEqual(tools, {"IsPIERunning", "GetSectionPropertyValues", "GetLogEntries"})


if __name__ == "__main__":
    unittest.main()
