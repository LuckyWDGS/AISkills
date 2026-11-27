#!/usr/bin/env python3
"""Build a Widget Blueprint's tree from a JSON spec through Epic's UMGToolSet: widgets, properties, slots, events, readback.

    python scripts/umg_build.py spec.json                                         # validate the spec offline
    python scripts/umg_build.py props TextBlock --project <Project>               # property names (also CanvasPanelSlot, ...)
    python scripts/umg_build.py describe /Game/UI/WBP_X --project <Project>       # read an existing tree
    python scripts/umg_build.py spec.json --write --project <Project> --out <session>/umg [--preview] [--save]

    {"widget_blueprint": "/Game/UI/Menus/WBP_MainMenu",
     "root": {"name": "Canvas_Root", "class": "CanvasPanel", "children": [
       {"name": "VBox_Menu", "class": "VerticalBox",
        "slot": {"layoutData": {"anchors": {"minimum": {"x": 0.5, "y": 0.5}, "maximum": {"x": 0.5, "y": 0.5}},
                                "alignment": {"x": 0.5, "y": 0.5}}, "bAutoSize": true},
        "children": [
          {"name": "Text_Title", "class": "TextBlock", "props": {"text": "主菜单", "font": {"size": 48}},
           "slot": {"horizontalAlignment": "HAlign_Center", "padding": {"left": 0, "top": 0, "right": 0, "bottom": 24}}},
          {"name": "Btn_Start", "class": "Button", "events": ["OnClicked"],
           "children": [{"name": "Text_Start", "class": "TextBlock", "props": {"text": "开始游戏"}}]}]}]}}

A missing blueprint is created (`parent_class`, default UserWidget) and takes `root`. To add to a blueprint that
already has a tree, give `"under": "<existing panel name>"` and `"children": [...]` instead of `root`.
`class` is a UMG class name (`TextBlock`), a full class path (`/Script/CommonUI.CommonTextBlock`) or a Widget
Blueprint asset path (`/Game/UI/WBP_Item`). `props` and `slot` are ObjectTools property values, with the camelCase
names `props` prints; a struct may be partial (`{"font": {"size": 48}}` keeps the rest). `slot` belongs to the
parent panel's slot class, so its names change with the parent. `events` adds an event entry node per delegate
(`OnClicked`); the logic behind it is built with blueprint_build.py.

Every class and name is checked before the first write. Each property is read back, the tree is compared with the
spec, and the blueprint is compiled. Nothing is saved without `--save`. A failed step stops the build and keeps what
was already created: read the report and remove the partial widgets before retrying. `--preview` opens the designer
and captures its window (SlateInspectorToolset), which is visible editor UI: ask before using it on someone's editor.
`--unthrottle` turns the background CPU throttle off for the run and back on (see ue_mcp/throttle.py).
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any, Iterator

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

SCHEMA_VERSION = "umg_build/1"
UMG, OBJ, ASSET, APP, SLATE, BP = "UMGToolSet", "ObjectTools", "AssetTools", "EditorAppToolset", "SlateInspectorToolset", "BlueprintTools"
USER_WIDGET = "/Script/UMG.UserWidget"
IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
DESIGNER_SOURCE = "SDesignerView.cpp"          # Slate source file of the designer overlay: a language-independent anchor


def finding(severity: str, rule: str, message: str) -> dict[str, str]:
    return {"severity": severity, "rule": rule, "message": message}


def class_path(name: str) -> str:
    """`TextBlock`, `/Script/Module.Class` or a Widget Blueprint asset path -> a class path."""
    if not name.startswith("/"):
        return f"/Script/UMG.{name}"
    tail = name.rsplit("/", 1)[-1]
    return name if "." in tail else f"{name}.{tail}_C"


def ref_path(value: Any) -> str | None:
    """The refPath of an object reference; None for the "None" string the tools return for a null pointer."""
    path = value.get("refPath") if isinstance(value, dict) else None
    return path if isinstance(path, str) and path and path != "None" else None


def same_class(a: str | None, b: str | None) -> bool:
    """GetWidgets names a Widget Blueprint child by its asset path, class tools by the generated `_C` class."""
    strip = lambda path: path[:-2] if path and path.endswith("_C") else path  # noqa: E731
    return a is not None and strip(a) == strip(b)


def short(value: Any) -> str | None:
    path = ref_path(value)
    return path.rsplit(".", 1)[-1].rsplit(":", 1)[-1] if path else None


def walk(nodes: list[dict[str, Any]], parent: str | None) -> Iterator[tuple[dict[str, Any], str | None]]:
    """Depth-first (node, parent name): the order AddWidget must run in and GetWidgets returns."""
    for node in nodes:
        yield node, parent
        if isinstance(node, dict) and isinstance(node.get("children"), list):
            yield from walk(node["children"], node.get("name"))


def top_nodes(spec: dict[str, Any]) -> tuple[list[dict[str, Any]], str | None]:
    if "root" in spec:
        return [spec["root"]], None
    return list(spec.get("children") or []), spec.get("under")


def validate(spec: dict[str, Any]) -> list[dict[str, str]]:
    """Problems that need no editor: shape, names, references."""
    out = []
    target = str(spec.get("widget_blueprint", ""))
    if not target.startswith("/") or "." in target.rsplit("/", 1)[-1] or target.endswith("/"):
        out.append(finding("error", "target", "widget_blueprint is an asset path such as /Game/UI/Menus/WBP_MainMenu"))
    elif not target.rsplit("/", 1)[-1].startswith("WBP_"):
        out.append(finding("warning", "naming", f"{target.rsplit('/', 1)[-1]}: Widget Blueprints are named WBP_<Name>"))
    has_root, has_under = isinstance(spec.get("root"), dict), bool(spec.get("under"))
    if has_root == has_under or (has_under and not isinstance(spec.get("children"), list)):
        out.append(finding("error", "tree", "give either root (a new tree) or under + children (add to an existing panel)"))
        return out
    nodes, _ = top_nodes(spec)
    seen: set[str] = set()
    for node, parent in walk(nodes, spec.get("under")):
        if not isinstance(node, dict):
            out.append(finding("error", "widget", f"a child of {parent} is not an object"))
            continue
        name = node.get("name")
        if not isinstance(name, str) or not IDENTIFIER.match(name):
            out.append(finding("error", "widget_name", f"{name!r}: a widget name is an identifier (it becomes a Blueprint variable)"))
            continue
        if name in seen:
            out.append(finding("error", "widget_name", f"{name}: used twice"))
        seen.add(name)
        if not isinstance(node.get("class"), str) or not node["class"]:
            out.append(finding("error", "widget_class", f"{name}: class is required"))
        for key in ("props", "slot"):
            if node.get(key) is not None and not isinstance(node[key], dict):
                out.append(finding("error", key, f"{name}: {key} is {{property name: value}}"))
        if node.get("slot") and parent is None:
            out.append(finding("error", "root_slot", f"{name}: the root widget has no slot"))
        if node.get("children") is not None and not isinstance(node["children"], list):
            out.append(finding("error", "children", f"{name}: children is a list"))
        events = node.get("events")
        if events is not None and (not isinstance(events, list) or not all(isinstance(e, str) and e for e in events)):
            out.append(finding("error", "events", f"{name}: events is a list of delegate names such as OnClicked"))
        elif events and node.get("variable") is False:
            out.append(finding("error", "event_variable", f"{name}: an event needs the widget to be a variable"))
    return out


def mismatches(want: Any, got: Any, path: str = "") -> list[str]:
    """Where the read-back value differs from the requested one. `want` may be a partial struct."""
    if isinstance(want, dict) and set(want) == {"refPath"}:
        mine, theirs = ref_path(want), ref_path(got)
        same = mine is not None and theirs is not None and mine.split(".")[0] == theirs.split(".")[0]
        return [] if same else [f"{path or '.'}: wanted {mine}, got {theirs or got!r}"]
    if isinstance(want, dict):
        if not isinstance(got, dict):
            return [f"{path or '.'}: wanted a struct, got {got!r}"]
        return [m for key, value in want.items()
                for m in (mismatches(value, got[key], f"{path}.{key}" if path else key) if key in got
                          else [f"{path + '.' if path else ''}{key}: not returned"])]
    if isinstance(want, bool) or isinstance(got, bool):
        return [] if want is got else [f"{path}: wanted {want!r}, got {got!r}"]
    if isinstance(want, (int, float)) and isinstance(got, (int, float)):
        return [] if abs(want - got) <= 1e-4 * max(1.0, abs(want)) else [f"{path}: wanted {want!r}, got {got!r}"]
    if isinstance(want, list) and isinstance(got, list) and len(want) == len(got):
        return [m for i, (a, b) in enumerate(zip(want, got)) for m in mismatches(a, b, f"{path}[{i}]")]
    return [] if want == got else [f"{path}: wanted {want!r}, got {got!r}"]


def nested(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """GetWidgets' depth-first rows as a tree of {name, class, variable, children}."""
    nodes = {r["widgetName"]: {"name": r["widgetName"], "class": ref_path(r.get("widgetClassPath")),
                               "variable": bool(r.get("bIsVariable")), "children": []} for r in rows}
    roots = []
    for row in rows:
        node = nodes[row["widgetName"]]
        if row.get("bInherited"):
            node["inherited"] = True
        host = short(row.get("namedSlotHost"))
        if host:
            node["named_slot_host"] = host
        parent = short(row.get("parent")) or host
        (nodes[parent]["children"] if parent in nodes else roots).append(node)
    return roots


def designer_box(snapshot: str) -> tuple[int, int, int, int] | None:
    """Screen rectangle spanned by the designer's overlay widgets in a Slate snapshot with source locations."""
    boxes = [tuple(map(int, m.groups())) for line in snapshot.splitlines() if f"src={DESIGNER_SOURCE}" in line
             for m in [re.search(r"\[pos=(-?\d+),(-?\d+) size=(\d+),(\d+)\]", line)] if m]
    if len(boxes) < 2:
        return None
    return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[0] + b[2] for b in boxes), max(b[1] + b[3] for b in boxes))


class Builder:
    def __init__(self, client: Any):
        from ue_mcp import unwrap_result
        self.client, self.unwrap, self.steps = client, unwrap_result, []

    def call(self, toolset: str, tool: str, **args: Any) -> Any:
        try:
            result = self.unwrap(self.client.call_resolved_tool(toolset, tool, args))
        except Exception as exc:
            self.steps.append({"tool": tool, "error": str(exc)[:400]})
            raise
        self.steps.append({"tool": tool, "ok": True})
        return json.loads(result) if isinstance(result, str) and result[:1] in "{[" else result

    def put(self, instance: dict[str, str], values: dict[str, Any], what: str) -> None:
        # `values` is a JSON string; a dict is accepted by the transport and silently changes nothing.
        if self.call(OBJ, "set_properties", instance=instance, values=json.dumps(values, ensure_ascii=False)) is not True:
            raise RuntimeError(f"{what}: set_properties did not return true")

    def classes(self, nodes: list[dict[str, Any]], under: str | None) -> dict[str, dict[str, Any]]:
        """Resolve every class before any write; a widget with children must be a panel."""
        info: dict[str, dict[str, Any]] = {}
        for node, _ in walk(nodes, under):
            path = class_path(node["class"])
            if path not in info:
                entry = self.call(UMG, "GetWidgetClassInfo", widgetClass={"refPath": path})
                if not isinstance(entry, dict) or not ref_path(entry.get("widgetClass")):
                    raise RuntimeError(f"{node['name']}: widget class {path} was not found")
                info[path] = entry
            if node.get("children") and not info[path].get("bIsPanel"):
                raise RuntimeError(f"{node['name']}: {path} is not a panel and cannot take children")
        return info

    def bound_events(self, blueprint: dict[str, str]) -> set[str]:
        graph = self.call(BP, "get_graph", blueprint=blueprint, graph_name="EventGraph")
        return {r["refPath"].rsplit(".", 1)[-1] for r in self.call(BP, "find_nodes", graph=graph, title="") or []
                if "ComponentBoundEvent" in r["refPath"]}

    def build(self, spec: dict[str, Any], *, compile_after: bool = True, save: bool = False) -> dict[str, Any]:
        target = spec["widget_blueprint"]
        folder, asset = target.rsplit("/", 1)
        blueprint = {"refPath": f"{target}.{asset}"}
        nodes, under = top_nodes(spec)
        classes = self.classes(nodes, under)
        report: dict[str, Any] = {"widget_blueprint": blueprint["refPath"], "created_blueprint": False, "created": [],
                                  "widgets": [], "events": [], "notes": []}
        if not self.call(ASSET, "exists", path=target):
            if under:
                raise RuntimeError(f"{target} does not exist; 'under' adds to an existing blueprint")
            made = self.call(UMG, "CreateWidgetBlueprint", folderPath=folder, assetName=asset,
                             parentClass={"refPath": class_path(spec.get("parent_class", USER_WIDGET))})
            if ref_path(made) != blueprint["refPath"]:
                raise RuntimeError(f"CreateWidgetBlueprint returned {made!r} for {target}")
            report["created_blueprint"] = True
        existing = {w["widgetName"]: w for w in self.call(UMG, "GetWidgets", widgetBlueprint=blueprint)["widgets"]}
        wanted = [node["name"] for node, _ in walk(nodes, under)]
        if under is None and existing:
            raise RuntimeError(f"{asset} already has {len(existing)} widgets; add to it with 'under' + 'children'")
        if under is not None and under not in existing:
            raise RuntimeError(f"panel {under!r} is not in {asset}; it has: {', '.join(sorted(existing))}")
        if set(wanted) & set(existing):
            raise RuntimeError(f"{asset} already has widgets named: {', '.join(sorted(set(wanted) & set(existing)))}")

        rows = dict(existing)
        for node, parent in walk(nodes, under):
            args = {"widgetBlueprint": blueprint, "widgetClass": {"refPath": class_path(node["class"])},
                    "widgetDisplayName": node["name"]}
            if parent is not None:                 # without a parent the tool only succeeds on an empty tree
                args["parentWidget"] = rows[parent]["widget"]
            row = self.call(UMG, "AddWidget", **args)
            if not isinstance(row, dict) or row.get("widgetName") != node["name"]:
                raise RuntimeError(f"AddWidget returned {row!r} for {node['name']}")
            rows[node["name"]] = row
            report["created"].append(node["name"])
            if node.get("props"):
                self.put(row["widget"], node["props"], node["name"])
            if node.get("slot"):
                if not ref_path(row.get("slot")):
                    raise RuntimeError(f"{node['name']}: no slot to write to")
                self.put(row["slot"], node["slot"], f"{node['name']} slot")
            variable = node.get("variable", True if node.get("events") else None)
            if variable is not None and variable is not bool(row.get("bIsVariable")):
                self.call(UMG, "ToggleWidgetAsVariable", widgetBlueprint=blueprint, widget=row["widget"], bIsVariable=variable)

        events = [(node, event) for node, _ in walk(nodes, under) for event in node.get("events") or []]
        if events:
            # A widget that just became a variable is a blueprint property only after a compile.
            if self.call(UMG, "CompileWidgetBlueprint", widgetBlueprint=blueprint) is not True:
                raise RuntimeError("compile failed before binding events")
            before = self.bound_events(blueprint)
            for node, event in events:
                if self.call(UMG, "BindToEventProperty", widgetBlueprint=blueprint, eventName=event, propertyName=node["name"],
                             propertyClass={"refPath": class_path(node["class"])}) is not True:
                    raise RuntimeError(f"{node['name']}.{event}: BindToEventProperty did not return true")
                report["events"].append({"widget": node["name"], "event": event})
            added = sorted(self.bound_events(blueprint) - before)
            report["event_nodes"] = added
            if len(added) != len(events):
                raise RuntimeError(f"{len(events)} events bound but {len(added)} event nodes appeared")
            report["notes"].append("events have entry nodes only: build the logic behind them with blueprint_build.py")
        if compile_after:
            if self.call(UMG, "CompileWidgetBlueprint", widgetBlueprint=blueprint) is not True:
                raise RuntimeError("CompileWidgetBlueprint returned false")
            report["compiled"] = True

        self.readback(spec, blueprint, classes, report)
        bad = [f"{w['name']}: {m}" for w in report["widgets"] for m in w["mismatches"]]
        if bad:
            raise RuntimeError("readback differs from the spec: " + "; ".join(bad[:8]))
        if save:
            if self.call(ASSET, "save_assets", asset_paths=[target]) is not True:
                raise RuntimeError(f"save_assets did not return true for {target}")
            report["saved"] = True
        return report

    def readback(self, spec: dict[str, Any], blueprint: dict[str, str], classes: dict[str, dict[str, Any]], report: dict[str, Any]) -> None:
        """Compare the live tree with the spec: presence, class, parent, sibling order, variable flag, every written property."""
        nodes, under = top_nodes(spec)
        live = self.call(UMG, "GetWidgets", widgetBlueprint=blueprint)["widgets"]
        by_name = {w["widgetName"]: w for w in live}
        order: dict[str | None, list[str]] = {}
        for row in live:
            order.setdefault(short(row.get("parent")), []).append(row["widgetName"])
        wanted_order: dict[str | None, list[str]] = {}
        for node, parent in walk(nodes, under):
            wanted_order.setdefault(parent, []).append(node["name"])
        for node, parent in walk(nodes, under):
            row, diffs = by_name.get(node["name"]), []
            entry = {"name": node["name"], "class": class_path(node["class"]), "parent": parent, "mismatches": diffs}
            report["widgets"].append(entry)
            if row is None:
                diffs.append("not in the tree")
                continue
            if not same_class(ref_path(row.get("widgetClassPath")), ref_path(classes[class_path(node["class"])]["widgetClass"])):
                diffs.append(f"class is {ref_path(row.get('widgetClassPath'))}")
            if short(row.get("parent")) != parent:
                diffs.append(f"parent is {short(row.get('parent'))}")
            siblings = [n for n in order.get(parent, []) if n in wanted_order[parent]]
            if siblings != wanted_order[parent]:
                diffs.append(f"sibling order is {siblings}")
            entry["variable"] = bool(row.get("bIsVariable"))
            variable = node.get("variable", True if node.get("events") else None)
            if variable is not None and variable is not entry["variable"]:
                diffs.append(f"variable flag is {entry['variable']}")
            for key, instance in (("props", row["widget"]), ("slot", row.get("slot"))):
                if node.get(key):
                    got = self.call(OBJ, "get_properties", instance=instance, properties=sorted(node[key]))
                    diffs.extend(f"{key}.{m}" for m in mismatches(node[key], got))

    def describe(self, target: str) -> dict[str, Any]:
        asset = target.rsplit("/", 1)[-1]
        blueprint = {"refPath": f"{target}.{asset}"}
        tree = self.call(UMG, "GetWidgets", widgetBlueprint=blueprint)
        text = self.call(UMG, "GetWidgetDescription", widgetBlueprint=blueprint)
        slots = self.call(UMG, "GetNamedSlots", widgetBlueprint=blueprint) or []
        return {"widget_blueprint": blueprint["refPath"], "parent_class": ref_path(tree["info"].get("parentClass")),
                "widget_count": tree["info"].get("widgetCount"), "tree": nested(tree["widgets"]),
                "named_slots": [{"slot": s.get("slotName"), "host": short(s.get("hostWidget")), "content": short(s.get("contentWidget"))}
                                for s in slots],
                "description": text.get("description") if isinstance(text, dict) else text}

    def props(self, class_name: str) -> dict[str, Any]:
        """Property names and types of a widget or slot class, read from its class default object."""
        path = class_path(class_name)
        package, _, name = path.rpartition(".")
        listed = self.call(OBJ, "list_properties", instance={"refPath": f"{package}.Default__{name}"})
        if not isinstance(listed, dict):
            raise RuntimeError(f"class {path} was not found")
        result: dict[str, Any] = {"class": path}
        if not name.endswith("Slot"):
            info = self.call(UMG, "GetWidgetClassInfo", widgetClass={"refPath": path})
            result.update(is_panel=bool(info.get("bIsPanel")), category=info.get("category"))
        result["properties"] = {key: (value.get("title") or value.get("enum") or value.get("type")) if isinstance(value, dict) else value
                                for key, value in sorted(listed.items())}
        return result

    def preview(self, target: str, out: Path) -> dict[str, Any]:
        """Open the designer, capture its window, crop to the designer when Pillow is installed, close what was opened."""
        asset = target.rsplit("/", 1)[-1]
        was_open = target in (self.call(APP, "GetOpenAssets") or [])
        self.call(APP, "OpenEditorForAsset", assetPath=target)
        result: dict[str, Any] = {"opened": not was_open}
        windows = self.call(SLATE, "Windows", action="list") or []
        index = next((w["index"] for w in windows if w.get("title") == asset), None)
        top = self.call(SLATE, "Snapshot", ref="", maxDepth=1)
        found = re.search(r'window "' + re.escape(asset) + r'".*?\[pos=(-?\d+),(-?\d+) size=\d+,\d+\].*?\[ref=(\w+)\]', top or "")
        ref = found.group(3) if found else ""
        result["window"] = asset if found else "active window (the asset editor is docked elsewhere)"
        image = self.call(SLATE, "Screenshot", ref=ref)
        out.mkdir(parents=True, exist_ok=True)
        path = out / "preview.png"
        path.write_bytes(base64.b64decode(image["data"]))
        result["image"] = str(path)
        if found:
            observer = self.call(SLATE, "Observe", ref=ref, maxDepth=40)
            try:
                time.sleep(0.6)                    # the observer walks its subtree on a ~100 ms tick
                box = designer_box(self.call(SLATE, "Snapshot", ref=ref, maxDepth=40, bIncludeSourceLocations=True) or "")
            finally:
                self.call(SLATE, "Unobserve", identifier=observer)
            try:
                from PIL import Image
            except ImportError:
                box = None
                result["crop"] = "skipped: Pillow is not installed"
            if box:
                origin = (int(found.group(1)), int(found.group(2)))
                with Image.open(path) as picture:
                    area = (max(0, box[0] - origin[0]), max(0, box[1] - origin[1]),
                            min(picture.width, box[2] - origin[0]), min(picture.height, box[3] - origin[1]))
                    cropped = out / "preview-designer.png"
                    picture.crop(area).save(cropped)
                result["designer_image"] = str(cropped)
        if not was_open and index is not None:
            self.call(SLATE, "Windows", action="close", index=index)
            result["closed"] = True
        elif not was_open:
            result["closed"] = False
        return result


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    argv = list(sys.argv[1:] if argv is None else argv)
    command = argv[0] if argv[:1] in (["describe"], ["props"]) else None
    if command:
        parser = argparse.ArgumentParser(prog=f"umg_build.py {command}",
                                         description="Read an existing Widget Blueprint's tree" if command == "describe"
                                         else "List the property names of a widget class")
        parser.add_argument("target", help="Widget Blueprint asset path" if command == "describe" else "Widget class")
        parser.add_argument("--project", default=os.environ.get("UE_MCP_PROJECT"))
        args = parser.parse_args(argv[1:])
        report: dict[str, Any] = {}
    else:
        parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
        parser.add_argument("spec", type=Path)
        parser.add_argument("--write", action="store_true", help="Build in the running editor (default: validate only)")
        parser.add_argument("--no-compile", action="store_true", help="Leave the final compile to the caller")
        parser.add_argument("--save", action="store_true", help="Save the Widget Blueprint after a clean readback")
        parser.add_argument("--preview", action="store_true", help="Open the designer and capture it (visible editor UI)")
        parser.add_argument("--unthrottle", action="store_true",
                            help="Turn the editor's background CPU throttle off for the run (a global preference; restored)")
        parser.add_argument("--out", type=Path, help="Directory for build-report.json and the preview")
        parser.add_argument("--project", default=os.environ.get("UE_MCP_PROJECT"))
        args = parser.parse_args(argv)
        spec = json.loads(args.spec.read_text(encoding="utf-8"))
        findings = validate(spec)
        report = {"tool": "umg_build", "schema_version": SCHEMA_VERSION, "spec": str(args.spec), "findings": findings, "executed": False}
        failed = any(f["severity"] == "error" for f in findings)
        if not args.write or failed:
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 2 if failed else 0
        if args.preview and not args.out:
            parser.error("--preview needs --out for the image")
    if not args.project:
        parser.error("--project or UE_MCP_PROJECT is required to talk to the editor")

    from ue_mcp.skill_api import connect, ensure_editor_idle
    from ue_mcp.throttle import unthrottled
    client = connect(project=args.project)
    try:
        builder = Builder(client)
        if command:
            result = builder.describe(args.target) if command == "describe" else builder.props(args.target)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0
        ensure_editor_idle(client)
        started = time.perf_counter()
        with unthrottled(client, args.unthrottle) as throttle:
            try:
                report["result"] = builder.build(spec, compile_after=not args.no_compile, save=args.save)
                report["executed"] = True
                if args.preview:
                    report["preview"] = builder.preview(spec["widget_blueprint"], args.out)
            except Exception as exc:
                report["error"] = str(exc)
                report["partial_widgets_possible"] = any(s.get("tool") in ("AddWidget", "CreateWidgetBlueprint") and s.get("ok")
                                                         for s in builder.steps)
        report.update(calls=len(builder.steps), seconds=round(time.perf_counter() - started, 1), throttle=throttle)
        if throttle.get("before") is True and not args.unthrottle and report["seconds"] > 20:
            report["hint"] = "the editor throttles in the background (~0.33 s per call); --unthrottle is about 10x faster"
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
