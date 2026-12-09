#!/usr/bin/env python3
"""Author one Blueprint graph from a JSON spec through Epic's BlueprintTools: nodes, pin values, wires, readback, compile.

    python scripts/blueprint_build.py spec.json                               # validate the spec offline
    python scripts/blueprint_build.py find /Game/BP/BP_X --graph DebugLog --filter PrintString --project <Project>
    python scripts/blueprint_build.py spec.json --write --project <Project> --out <session>/build

Epic's graph DSL does this in one call but only works in an English editor; this is the route for every
language. Node type ids are localized ("工具|流程控制|分支"), so a node names either its exact `type_id` or
a `type` that must match exactly one catalog entry's last segment; `find` lists candidates and marks an id
that several classes share.

    {"blueprint": "/Game/BP/BP_X", "graph": "DebugLog",
     "nodes": [{"id": "entry", "entry": true},
               {"id": "branch", "type_id": "工具|流程控制|分支", "pos": [300, 0]},
               {"id": "print", "type": "PrintString", "pos": [600, 0], "values": {"bPrintToScreen": "false"}}],
     "wires": [["entry.then", "branch.execute"], ["branch.then", "print.execute"], ["entry.Message", "print.InString"]]}

A node is one of: `entry` (the graph's existing entry node), `event` (override or custom event by name,
event graphs only), `node` (an existing node's object name), or `type` / `type_id` (created). A `pos` on an
`entry` or `node` moves that existing node (a function's return node to the end of its lane). Wires go
from an output pin to an input pin as "<node id>.<pin name>". Nothing is saved. A failed step stops the
build and keeps what was already created: read the report, fix the spec, and remove partial nodes before
retrying. `find` and `--write` query the node catalog, which dirties the Blueprint; use them on the asset
you are authoring, never for a read-only inspection.

Several classes can share one type id: in a Chinese UE 5.8.4 editor `外观|SetColorandOpacity` is listed three
times (UserWidget, Image, TextBlock), and `create_node` without a class silently takes the UserWidget one. A
created node then names its owner with `declaring_class` (a class path such as `/Script/UMG.Image`, or a
Blueprint asset path for its generated class):

    {"id": "tint", "type_id": "外观|SetColorandOpacity", "declaring_class": "/Script/UMG.Image", "pos": [600, 0]}

Every created node's type is resolved before the first write. An id the catalog lists more than once whose
node has a target (`self`) pin stops the build there unless the node names its `declaring_class`; macros
(`Utilities|Array|ForEachLoop`) and struct nodes are listed twice too but have no target, so they are created
with a note. A class that does not own the id fails in `create_node` ("does not exist"). The owner is not
readable afterwards through ObjectTools: the report records the node's `self` pin type (localized) and the
wires and compile check the rest.

Order of writes: nodes (each followed by its `add_pins` extra pins and its `pre_values`), wires, then
`event_function` (a Create Event node, `事件分发器|创建事件`, binds the named function only after its
OutputDelegate is wired; read back with get_create_event_function), then `values`: a wildcard pin (promotable
operators such as `工具|运算符|等于（==）`, Select, Make Array) refuses a literal until a wire has given it a type.
`pre_values` is for a pin that reshapes the node before it can be wired, such as CreateWidget's `Class`
(`{"Class": "/Game/UI/WBP_Slot.WBP_Slot_C"}` turns ReturnValue into that class). `add_pins` adds that many
pins with add_node_pin (Make Array `[1]`.., Select `Option 2`.., Sequence `then_2`..).

    {"id": "make", "type_id": "用户界面|创建控件", "pre_values": {"Class": "/Game/UI/WBP_Slot.WBP_Slot_C"}}
    {"id": "seq", "type_id": "工具|流程控制|序列", "add_pins": 3}
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

SCHEMA_VERSION = "blueprint_build/1"
TOOLS = "BlueprintTools"
KINDS = ("entry", "event", "node", "type", "type_id")


def finding(severity: str, rule: str, message: str) -> dict[str, str]:
    return {"severity": severity, "rule": rule, "message": message}


def validate(spec: dict[str, Any]) -> list[dict[str, str]]:
    """Problems that need no editor: shape, ids, references."""
    out = []
    if not str(spec.get("blueprint", "")).startswith("/") or not spec.get("graph"):
        out.append(finding("error", "target", "spec needs a blueprint asset path and a graph name"))
    ids = [n.get("id") for n in spec.get("nodes", [])]
    if not ids or None in ids or len(set(ids)) != len(ids):
        out.append(finding("error", "node_id", "every node needs a unique id"))
    for node in spec.get("nodes", []):
        kinds = [k for k in KINDS if node.get(k)]
        if len(kinds) != 1:
            out.append(finding("error", "node_kind", f"node {node.get('id')}: give exactly one of {', '.join(KINDS)}"))
        if node.get("pos") is not None and (not isinstance(node["pos"], list) or len(node["pos"]) != 2):
            out.append(finding("error", "pos", f"node {node.get('id')}: pos is [x, y]"))
        if node.get("values") is not None and not isinstance(node["values"], dict):
            out.append(finding("error", "values", f"node {node.get('id')}: values is {{pin name: value}}"))
        if node.get("declaring_class") is not None:
            owner = node["declaring_class"]
            if not isinstance(owner, str) or not owner.startswith("/") or owner.endswith(("/", ".")):
                out.append(finding("error", "declaring_class", f"node {node.get('id')}: declaring_class is a class path "
                                                                "such as /Script/UMG.Image or a Blueprint asset path"))
            elif not (node.get("type") or node.get("type_id")):
                out.append(finding("error", "declaring_class", f"node {node.get('id')}: declaring_class only applies to a "
                                                                "created node (type or type_id)"))
        if node.get("pre_values") is not None and not isinstance(node["pre_values"], dict):
            out.append(finding("error", "values", f"node {node.get('id')}: pre_values is {{pin name: value}}"))
        if node.get("add_pins") is not None and (not isinstance(node["add_pins"], int) or isinstance(node["add_pins"], bool)
                                                  or not 0 <= node["add_pins"] <= 32):
            out.append(finding("error", "add_pins", f"node {node.get('id')}: add_pins is how many pins to add (0-32)"))
        if (node.get("add_pins") or node.get("pre_values")) and not (node.get("type") or node.get("type_id")):
            out.append(finding("error", "node_kind", f"node {node.get('id')}: add_pins and pre_values apply to a created node"))
        if node.get("event_function") is not None and (not isinstance(node["event_function"], str) or not node["event_function"]):
            out.append(finding("error", "event_function", f"node {node.get('id')}: event_function is the name of the "
                                                           "function a Create Event node binds"))
    seen = set()
    for wire in spec.get("wires", []):
        if not isinstance(wire, list) or len(wire) != 2 or any("." not in str(end) for end in wire):
            out.append(finding("error", "wire", f"wire {wire!r} must be ['node.outputPin', 'node.inputPin']"))
            continue
        for end in wire:
            if end.split(".", 1)[0] not in ids:
                out.append(finding("error", "wire", f"wire end {end!r} names an unknown node id"))
        if tuple(wire) in seen:
            out.append(finding("warning", "wire", f"wire {wire!r} is listed twice"))
        seen.add(tuple(wire))
    return out


def class_ref(path: str) -> str:
    """`/Script/Module.Class` as given; a Blueprint asset path `/Game/X/BP_Y` -> its generated class `..BP_Y.BP_Y_C`."""
    tail = path.rsplit("/", 1)[-1]
    return path if "." in tail else f"{path}.{tail}_C"


def shared_id_error(type_id: str, count: int) -> RuntimeError:
    return RuntimeError(f"{count} node types share the id {type_id!r} (the same function on different classes); "
                        "add declaring_class, the class that owns it, e.g. /Script/UMG.Image")


def pick_type(candidates: list[str], wanted: str) -> str:
    """The one catalog id whose last segment (or whole id) equals wanted; ambiguity is an error, never a guess.

    An id listed several times is still one id here; whether its copies differ is checked by the builder.
    """
    unique = sorted({c for c in candidates if c == wanted or c.rsplit("|", 1)[-1] == wanted})
    if len(unique) == 1:
        return unique[0]
    listed = "; ".join((unique or candidates)[:12]) or "none"
    raise RuntimeError(f"type {wanted!r} matches {len(unique)} node types ({listed}); give the exact type_id")


def find_pin(info: dict[str, Any], name: str, direction: str) -> dict[str, Any]:
    pins = info.get("output_pins" if direction == "out" else "input_pins") or []
    hits = [p for p in pins if p.get("name") == name] or [p for p in pins if str(p.get("name", "")).lower() == name.lower()]
    if len(hits) != 1:
        raise RuntimeError(f"{'output' if direction == 'out' else 'input'} pin {name!r} not found exactly once on "
                           f"{info['node']['refPath'].rsplit('.', 1)[-1]}; it has: {', '.join(str(p.get('name')) for p in pins)}")
    return hits[0]


def pin_key(pin_id: dict[str, Any]) -> tuple:
    return (pin_id["node"]["refPath"], pin_id["direction"], pin_id["index_id"])


class Builder:
    def __init__(self, client: Any):
        from ue_mcp import unwrap_result
        self.client, self.unwrap, self.steps = client, unwrap_result, []

    def call(self, tool: str, **args: Any) -> Any:
        try:
            result = self.unwrap(self.client.call_resolved_tool(TOOLS, tool, args))
        except Exception as exc:
            self.steps.append({"tool": tool, "error": str(exc)[:400]})
            raise
        self.steps.append({"tool": tool, "ok": True})
        return result

    def infos(self, refs: list[dict[str, str]]) -> dict[str, dict[str, Any]]:
        rows = self.call("get_node_infos", nodes=refs) if refs else []
        return {row["node"]["refPath"]: row for row in rows or []}

    def build(self, spec: dict[str, Any], *, compile_after: bool = True) -> dict[str, Any]:
        name = spec["blueprint"].split(".")[0]
        blueprint = {"refPath": f"{name}.{name.rsplit('/', 1)[-1]}"}
        graph = self.call("get_graph", blueprint=blueprint, graph_name=spec["graph"])
        existing = {ref["refPath"].rsplit(".", 1)[-1]: ref for ref in self.call("find_nodes", graph=graph, title="") or []}
        report: dict[str, Any] = {"blueprint": blueprint["refPath"], "graph": spec["graph"], "nodes": {}, "wires": [],
                                  "values": [], "created": [], "notes": []}
        refs: dict[str, dict[str, str]] = {}
        # Resolve everything that can fail before the first write: existing nodes, the entry, every created type.
        catalog: dict[str, list[str]] = {}
        targeted: dict[str, bool] = {}

        def listed(text: str) -> list[str]:
            if text not in catalog:
                catalog[text] = self.call("find_node_types", graph=graph, type_id_filter=text, context_pins=[]) or []
            return catalog[text]

        def has_target(type_id: str) -> bool:
            if type_id not in targeted:
                pins = self.call("get_node_type_pins", graph=graph, type_id=type_id) or {}
                targeted[type_id] = any(p.get("name") == "self" for p in pins.get("input_pins") or [])
            return targeted[type_id]

        resolved: dict[str, str] = {}
        for node in spec["nodes"]:
            if node.get("entry"):
                entries = self.call("find_nodes", graph=graph, title="", entry_points_only=True) or []
                if len(entries) != 1:
                    raise RuntimeError(f"graph {spec['graph']} has {len(entries)} entry nodes; name the node instead of 'entry'")
                refs[node["id"]] = entries[0]
            elif node.get("node"):
                if node["node"] not in existing:
                    raise RuntimeError(f"node {node['node']!r} is not in {spec['graph']}; it has: {', '.join(sorted(existing))}")
                refs[node["id"]] = existing[node["node"]]
            elif node.get("type") or node.get("type_id"):
                type_id = node.get("type_id") or pick_type(listed(node["type"]), node["type"])
                resolved[node["id"]] = type_id
                if node.get("declaring_class"):
                    continue
                shared = listed(node.get("type") or type_id.rsplit("|", 1)[-1]).count(type_id)
                if shared > 1:
                    # A member function on several classes: create_node silently takes the first class, so refuse.
                    # Macros and struct nodes are listed more than once too, have no target and no class to name.
                    if has_target(type_id):
                        raise shared_id_error(type_id, shared)
                    report["notes"].append(f"{node['id']}: {type_id!r} is listed {shared} times without a target pin; "
                                           "created the editor's first entry")

        for node in spec["nodes"]:
            pos = {"x": int(node["pos"][0]), "y": int(node["pos"][1])} if node.get("pos") else {"x": 0, "y": 0}
            if (node.get("node") or node.get("entry")) and node.get("pos"):
                # An existing node (a function's return node, a bound event) moves to its place in the lane.
                self.call("set_node_position", node=refs[node["id"]], pos=pos)
            if node.get("event"):
                refs[node["id"]] = self.call("add_event", blueprint=blueprint, event_name=node["event"], position=pos)
            elif node.get("type") or node.get("type_id"):
                type_id = resolved[node["id"]]
                args: dict[str, Any] = {"graph": graph, "type_id": type_id, "pos": pos}
                if node.get("declaring_class"):
                    args["declaring_class"] = {"refPath": class_ref(node["declaring_class"])}
                ref = self.call("create_node", **args)
                report["created"].append(ref["refPath"].rsplit(".", 1)[-1])
                refs[node["id"]] = ref
                node = {**node, "type_id": type_id}
            for _ in range(int(node.get("add_pins") or 0)):        # Make Array / Select / Sequence inputs or outputs
                self.call("add_node_pin", node=refs[node["id"]])
            if node.get("pre_values"):
                # Pins that reshape the node (CreateWidget's Class retypes ReturnValue) are set before any wire.
                shaped = self.infos([refs[node["id"]]])[refs[node["id"]]["refPath"]]
                for pin_name, value in node["pre_values"].items():
                    text = value if isinstance(value, str) else json.dumps(value)
                    self.call("set_pin_value", pin=find_pin(shaped, pin_name, "in")["pin_id"], value=text)
                    report["values"].append({"pin": f"{node['id']}.{pin_name}", "value": text, "phase": "pre"})
            entry = {"node": refs[node["id"]]["refPath"].rsplit(".", 1)[-1], "type_id": node.get("type_id")}
            if node.get("declaring_class"):
                entry["declaring_class"] = class_ref(node["declaring_class"])
            report["nodes"][node["id"]] = entry

        infos = self.infos(list(refs.values()))
        for node in spec["nodes"]:
            if node.get("declaring_class"):
                # The owner itself is not readable through ObjectTools; the self pin's (localized) type shows it.
                pins = infos[refs[node["id"]]["refPath"]].get("input_pins") or []
                report["nodes"][node["id"]]["self_pin_type"] = next((p.get("type_id") for p in pins if p.get("name") == "self"), None)
        wanted = []
        for source, target in spec.get("wires", []):
            (sid, spin), (tid, tpin) = source.split(".", 1), target.split(".", 1)
            out_pin = find_pin(infos[refs[sid]["refPath"]], spin, "out")
            in_pin = find_pin(infos[refs[tid]["refPath"]], tpin, "in")
            self.call("connect_pins", output_pin=out_pin["pin_id"], input_pin=in_pin["pin_id"])
            wanted.append((source, target, out_pin["pin_id"], in_pin["pin_id"]))

        # A Create Event node lists compatible functions only once its delegate output is wired.
        events = []
        for node in spec["nodes"]:
            if node.get("event_function"):
                ref = refs[node["id"]]
                self.call("set_create_event_function", node=ref, function_name=node["event_function"])
                got = self.call("get_create_event_function", node=ref)
                events.append({"node": node["id"], "function": node["event_function"], "readback": got})
                if got != node["event_function"]:
                    raise RuntimeError(f"{node['id']}: Create Event is bound to {got!r}, not {node['event_function']!r}")
        if events:
            report["event_functions"] = events

        # Values go in after the wires: a wildcard pin (promotable operators, Select, Make Array) takes a
        # literal only once a connection has given it a type.
        if any(node.get("values") for node in spec["nodes"]):
            infos = self.infos(list(refs.values()))
        for node in spec["nodes"]:
            for pin_name, value in (node.get("values") or {}).items():
                pin = find_pin(infos[refs[node["id"]]["refPath"]], pin_name, "in")
                text = value if isinstance(value, str) else json.dumps(value)
                self.call("set_pin_value", pin=pin["pin_id"], value=text)
                report["values"].append({"pin": f"{node['id']}.{pin_name}", "value": text})

        # A successful connect call is not the readback: both ends must list each other afterwards.
        after = self.infos(list(refs.values()))
        linked = {(pin_key(p["pin_id"]), pin_key(c)) for row in after.values() for p in row.get("output_pins") or []
                  for c in p.get("connected_pins") or []}
        back = {(pin_key(c), pin_key(p["pin_id"])) for row in after.values() for p in row.get("input_pins") or []
                for c in p.get("connected_pins") or []}
        for source, target, out_id, in_id in wanted:
            edge = (pin_key(out_id), pin_key(in_id))
            report["wires"].append({"from": source, "to": target, "ok": edge in linked and edge in back})
        for item in report["values"]:
            nid, pin_name = item["pin"].split(".", 1)
            item["readback"] = find_pin(after[refs[nid]["refPath"]], pin_name, "in").get("value")
        if not all(w["ok"] for w in report["wires"]):
            raise RuntimeError("wire readback failed: " + ", ".join(f"{w['from']}->{w['to']}" for w in report["wires"] if not w["ok"]))
        if compile_after:
            self.call("compile_blueprint", blueprint=blueprint, warnings_as_errors=False)
            report["compiled"] = True
        return report


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["find"]:
        parser = argparse.ArgumentParser(prog="blueprint_build.py find", description="List node type ids matching a filter (dirties the Blueprint)")
        parser.add_argument("blueprint")
        parser.add_argument("--graph", required=True)
        parser.add_argument("--filter", required=True)
        parser.add_argument("--project", default=os.environ.get("UE_MCP_PROJECT"))
        args = parser.parse_args(argv[1:])
        spec, write = {"blueprint": args.blueprint, "graph": args.graph}, False
    else:
        parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
        parser.add_argument("spec", type=Path)
        parser.add_argument("--write", action="store_true", help="Create the nodes and wires in the running editor (default: validate only)")
        parser.add_argument("--no-compile", action="store_true", help="Leave compiling to the caller")
        parser.add_argument("--out", type=Path, help="Directory for build-report.json")
        parser.add_argument("--project", default=os.environ.get("UE_MCP_PROJECT"))
        args = parser.parse_args(argv)
        spec, write = json.loads(args.spec.read_text(encoding="utf-8")), args.write
        findings = validate(spec)
        report: dict[str, Any] = {"tool": "blueprint_build", "schema_version": SCHEMA_VERSION, "spec": str(args.spec),
                                  "findings": findings, "executed": False}
        if not write or any(f["severity"] == "error" for f in findings):
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 2 if any(f["severity"] == "error" for f in findings) else 0
    if not args.project:
        parser.error("--project or UE_MCP_PROJECT is required to talk to the editor")

    from ue_mcp.skill_api import connect, ensure_editor_idle
    client = connect(project=args.project)
    try:
        ensure_editor_idle(client)
        builder = Builder(client)
        if argv[:1] == ["find"]:
            name = spec["blueprint"].split(".")[0]
            graph = builder.call("get_graph", blueprint={"refPath": f"{name}.{name.rsplit('/', 1)[-1]}"}, graph_name=spec["graph"])
            found = builder.call("find_node_types", graph=graph, type_id_filter=args.filter, context_pins=[]) or []
            for type_id in dict.fromkeys(found):
                shared = found.count(type_id)
                print(type_id if shared == 1 else f"{type_id}    (x{shared}: one id on {shared} classes, add declaring_class)")
            return 0
        try:
            report["result"] = builder.build(spec, compile_after=not args.no_compile)
            report["executed"] = True
        except Exception as exc:
            report["error"] = str(exc)
            report["partial_nodes_possible"] = any(s.get("tool") == "create_node" and s.get("ok") for s in builder.steps)
        report["calls"] = len(builder.steps)
    finally:
        client.close()
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "build-report.json").write_text(text + "\n", encoding="utf-8")
    print(text)
    return 1 if report.get("error") else 0


if __name__ == "__main__":
    raise SystemExit(main())
