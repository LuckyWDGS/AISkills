# Blueprint programming through Epic MCP

Use this for Blueprint/gameplay programming and editor automation. Blueprint is
the user's preferred implementation surface; materials and Niagara are supporting
domains. Respect the requested language and project architecture. A Blueprint
request does not need a second language-choice confirmation.

For implementation/refactoring, use [developer workflow](developer-workflow.md)
for scoped edits, uncertain-write readback and acceptance. For code lookup or a
failure, use [debugging and source navigation](debugging-and-source-navigation.md).

## Contents

- [Discover before implementing](#discover-before-implementing)
- [Graph edits](#graph-edits)
- [Animation and AI features](#animation-and-ai-features)
- [Programmer checks for a scoped gameplay feature](#programmer-checks-for-a-scoped-gameplay-feature)
- [Extend with the appropriate official plugin](#extend-with-the-appropriate-official-plugin)

## Discover before implementing

Enable Epic's `ModelContextProtocol` and `EditorToolset` plugins in the intended
project. `EditorToolset` provides Blueprint, actor/components, object properties,
assets, scene, editor/PIE, logs, data assets/tables, and tool orchestration.
Use `builtin_mcp.py list-toolsets`, then describe the needed toolsets. Resolve
unique class suffixes rather than hard-coding historical Python module names.

The 2026-10-28 UE 5.8.4 live check found 53 BlueprintTools tools, 17 ActorTools,
6 ObjectTools, 20 SceneTools, 21 EditorApp tools, 4 Logs tools and 2 Programmatic
tools. These counts describe the tested build, not a required future inventory.

| Programming task | Official route to inspect first |
|---|---|
| Read existing logic | BlueprintTools.list_graphs/get_graph, find_nodes, get_node_infos; inspect pin directions, defaults and connected_pins |
| Variables and defaults | list_variables and variable metadata tools; get_default_object followed by ObjectTools.list_properties/get_properties/set_properties |
| Components and inherited templates | ActorTools.get_components/add_component and ObjectTools; use returned component refs rather than constructing CDO/template paths |
| Functions, events, dispatchers | list_functions/list_events/list_event_dispatchers and the corresponding add/parameter tools |
| Nodes and connections | find_node_types/get_node_type_pins on an authorized candidate graph (see side effects below), create_node, connect_pins, set_pin_value, arrange_nodes |
| Compile and diagnose | compile_blueprint, LogsToolset.GetLogEntries; inspect live input schema for warnings_as_errors |
| Scene and runtime verification | SceneTools and EditorAppToolset.IsPIERunning/StartPIE/StopPIE; re-read schemas before changing runtime state |
| Batch programmatic work | ProgrammaticToolset.get_execution_environment, then execute_tool_script using registered tools |

The initial read audit exercised reads, component discovery and batching against
a project character Blueprint. Treat that inventory as schema/read evidence;
write, compile and runtime claims need operation-specific results. Graph access
does not establish breakpoint, stepping or executed-pin coverage.

## Authoring a new Blueprint

The 2026-11-25 live run on UE 5.8.4 created a Blueprint and its interface with
these BlueprintTools without opening an editor tab. Unless a row says "not run",
its first tool returned without error and was read back (`list_variables`,
`get_variable_category`, `list_graphs`, `get_connected_subgraph`), and the
result compiled. Re-read each schema with `describe-tool` before the first call.

| Step | Tool | Notes from the live run |
|---|---|---|
| Asset | `create(folder_path, asset_name, asset_type)` | `asset_type` is the parent class ref, e.g. `{"refPath": "/Script/Engine.Actor"}`; `set_parent` reparents (not run) |
| Variables | `add_variable(blueprint, name, type_name)` | `type_name`: `bool`, `int`, `float`, `byte`, `string`, `name`, `text`, `Vector`, `Rotator`, `Transform`, `Vector2D`, `LinearColor`; pass `graph` for a function-local variable, `container_type` for arrays/sets/maps |
| Object/struct variables | `add_object_variable(..., object_class)`, `add_struct_variable(..., struct_type)` | class or struct ref; the struct tool was not run |
| Variable details | `set_variable_category`, `set_variable_instance_editable`, `set_variable_replication` | Chinese category paths such as `过场触发|调试` read back unchanged; replication not run |
| Functions | `add_function_graph(blueprint, graph_name)` then `add_function_param(graph, param_name, param_type, input_param)` | returns the graph ref; object/struct parameters have their own tools; `remove_function_graph` also removes a dispatcher |
| Events | `add_event(blueprint, event_name, position)` | an inherited name such as `ReceiveBeginPlay` creates the override, any other name a custom event; idempotent |
| Component events | `list_component_events(component)`, `add_component_bound_event(component, event_name, graph)` | not run live |
| Dispatchers | `add_event_dispatcher(blueprint, name)`; bind with `get/set_create_event_function`, `list_compatible_event_functions` | creation run live, binding not |
| Read one chain | `get_connected_subgraph(node)` | every node reachable from an event; cheaper than `find_nodes` + `get_node_infos` on a large EventGraph |
| Nodes and wires | `create_node`, `connect_pins`, `set_pin_value`, `get_pin_value`, `add_node_pin`, `delete_node` | run live through `blueprint_build.py` (below); `get_pin_value`, `add_node_pin`, `delete_node` not run |
| Compile | `compile_blueprint(blueprint, warnings_as_errors)` | then read `LogBlueprint` through `LogsToolset.GetLogEntries` |

Order that avoids rework: asset, variables with their categories, functions and
parameters, events, then nodes and wires, then compile. A member variable's
getter/setter `type_id` contains its category path and display name (`bDebugLog`
in `过场触发|调试` is `变量|过场触发|调试|获取DebugLog` in a Chinese editor), so
set categories before looking up those node types and look them up again after
changing one.

In a localized editor node `type_id`s are localized: category segments are
translated and many titles are not (`开发|PrintString`, `工具|流程控制|分支`).
Search with `find_node_types` by an untranslated fragment (`PrintString`) or the
localized title (`分支`), never by the English UI label (`Print String` and
`Branch` return nothing useful), and use the returned string verbatim.

### Graph builder

`scripts/blueprint_build.py` turns a JSON spec into one graph: it resolves node
types, creates the nodes at the given positions, sets pin values, connects the
wires, reads every wire back from both ends and compiles once. Live run on UE
5.8.4 in a Chinese editor: a function with a variable getter, a Branch and a
PrintString (3 created nodes, 2 pin values, 4 wires) took 17 calls, and
`blueprint_lint.py --no-frames` passed on the result.

```json
{"blueprint": "/Game/Gameplay/BP_Feature", "graph": "DebugLog",
 "nodes": [{"id": "entry", "entry": true},
           {"id": "flag", "type_id": "变量|功能|调试|获取DebugLog", "pos": [120, 180]},
           {"id": "branch", "type": "分支", "pos": [320, 0]},
           {"id": "print", "type": "PrintString", "pos": [620, 0], "values": {"bPrintToScreen": "false", "bPrintToLog": "true"}}],
 "wires": [["entry.then", "branch.execute"], ["flag.bDebugLog", "branch.Condition"],
           ["branch.then", "print.execute"], ["entry.Message", "print.InString"]]}
```

- A node is `entry` (the graph's entry node), `event` (override or custom event,
  event graphs), `node` (an existing node's object name), or a created `type` /
  `type_id`. `type` must equal exactly one catalog entry's last segment;
  otherwise the tool stops and lists the candidates.
  `blueprint_build.py find <asset> --graph <name> --filter <text>` lists type
  ids.
- One type id can belong to several classes. In a Chinese UE 5.8.4 editor the
  catalog lists `外观|SetColorandOpacity` three times (UserWidget, Image,
  TextBlock), and `create_node` without a class silently takes the UserWidget
  one. Give such a node `"declaring_class": "/Script/UMG.Image"` (or a Blueprint
  asset path for its generated class); `find` marks these ids `(xN ...)`.
  Without it the build stops before the first write when the node has a target
  (`self`) pin; a class that does not own the id fails in `create_node` ("does
  not exist"). Macros (`Utilities|Array|ForEachLoop`, `ForLoop`, `WhileLoop`)
  and struct break/make nodes are listed twice as well but have no target and no
  class to name: they are created and the report adds a note. ObjectTools cannot
  read a node's owning function, so the report records the node's `self` pin
  type (`图像 对象引用`) and the wires and compile check the rest. Measured
  2026-11-26 in a disposable project: Image and TextBlock nodes from the same
  id, 4/4 wires, one pin value, compile clean.
- Every created node's type, every named `node` and the `entry` are resolved
  before the first write, so a spec error leaves the graph untouched.
- Node fields beyond the kind: `add_pins` (n × add_node_pin: Make Array `[1]`..,
  Select `Option 2`.., Sequence `then_2`..), `pre_values` (set right after
  creation, before any wire: CreateWidget's `Class` retypes ReturnValue;
  AddComponentbyClass likewise), and `pos` on an existing `node`/`entry`, which
  moves it (a function's `K2Node_FunctionResult_0` sits at (120,0) after
  `add_function_graph`; move it to the end of its lane). An extra return node is
  `|添加返回节点……` in a Chinese editor.
- Bool members drop the `b` in node ids: `bOnlyUsable` is
  `变量|<分类>|获取OnlyUsable` with pin `bOnlyUsable`. Search with the
  unprefixed name. Own function calls are `调用函数|<Function>`; another class's
  are `类|<Class display name>|<Function>` with a `self` pin to wire.
- Short words inside a function name are lowercased in its id: `PlaceAtYaw` is
  `调用函数|PlaceatYaw`, `SnapToTarget` is `调用函数|SnaptoTarget`
  (`类|BPVRHUDLazyFollow|SnaptoTarget` from another class), `UpdateFromAxis` is
  `UpdatefromAxis`. Match the catalog case-insensitively and use the id it
  returns. A component variable's getter drops the underscore but keeps it in
  the pin: component `Widget_Compass` is `变量|默认|获取WidgetCompass` with
  output pin `Widget_Compass`.
- A function's inputs have getter nodes inside that function's own graph:
  `变量|获取<Param>` (`变量|获取HasTarget` with pin `bHasTarget` for a bool
  `bHasTarget`). They do not exist in other graphs, so look them up per graph.
  Use one next to each consumer and keep the entry node's own pins for the first
  exec node only. The same goes for members (one getter per consumer), and a
  value produced by an exec node should feed only the next node or two; past
  that, split the function or read a member. Rebuilding eight Blueprints this
  way took `blueprint_lint.py` from 64 layout warnings (38 `long_data_wire`, 10
  `wire_through_node`, 9 `wire_crossings`, 7 `getter_fanout`) to none, with 69
  graphs and 690 nodes (2026-11-30).
- Ids built by rule can be verified one call each with
  `get_node_type_pins(graph, type_id)`, which also returns the pin names for an
  offline wire check; 343 ids took one pass. Fall back to `find_node_types` only
  for an id that does not resolve. Do not probe `添加事件|…` ids this way: it
  can leave the event node in the graph.
- `find_node_types` can leave out a function another Blueprint gained in the
  same session. On UE 5.8.4, `类|BPVRHUDHeadLocked|SetLowHealth` was missing
  from the TestDriver's catalog even after compiling both Blueprints, while
  `get_node_type_pins` with that exact id returned its pins and a spec using it
  built and compiled. When an expected cross-class id is absent, probe it with
  `get_node_type_pins` before redesigning.
- Event outputs are not ordered for you: an Actor's Tick event has `then`,
  `DeltaSeconds` and `OutputDelegate`. Name the pin (`tick.DeltaSeconds`); "the
  first non-exec output" picks OutputDelegate and the wire fails. New Actor and
  Widget Blueprints start with unwired default events (`K2Node_Event_<N>`:
  BeginPlay, ActorBeginOverlap, Tick / PreConstruct, Construct, Tick). A spec
  can reuse one as a `node` only while it exists. A cleanup that deletes unwired
  defaults (for example after a failed build was rolled back) removes the very
  events the retry names. Create them by id instead, for example
  `添加事件|事件BeginPlay` and `添加事件|事件Tick` (live run 2026-11-29).
- `Actor|GetActorOfClass` with
  `"pre_values": {"ActorClass": "/Game/.../BP_X.BP_X_C"}` types its ReturnValue
  as that Blueprint. Its functions and variables (`类|BPX|...`) then wire
  straight to it without a cast. `Pawn|GetControlRotation` and
  `Pawn|SetControlRotation` were built on the player controller with
  `"declaring_class": "/Script/Engine.Controller"`.
- An Actor's tick group is the class default `primaryActorTick.tickGroup`
  (`TG_PostUpdateWork` and so on). `ObjectTools.set_properties` writes it on the
  Blueprint's default object and it reads back. It is edit-defaults-only: an
  instance already placed in a level keeps its old value, even after a compile,
  and the same call on the instance is refused ("could not be set"). Remove and
  re-place the instances, or call `Actor|Tick|SetTickGroup` at BeginPlay.
- Building a spec into a graph that already holds its nodes adds a second copy.
  The entry's exec output moves to the new chain, and the old nodes stay behind
  unconnected; they compile without a warning. To rebuild, delete every node
  except `K2Node_FunctionEntry_*` / `K2Node_FunctionResult_*` first. To change a
  function's signature, `remove_function_graph(blueprint, graph_name)` and add
  it again.
- Two loaded Blueprints with the same asset name (a copy in another folder) give
  every cross-class node the same id (`类|WBPInventoryScreen|获取Bar_Health`
  ×2), and create_node without a class picks the other copy: its `self` then
  refuses the wire. The builder stops on such shared targeted ids; give
  `declaring_class` with the intended generated class.
- `get_node_type_pins` on a dispatcher-event id
  (`Default|EventDispatcher<Name>`) leaves a real custom event node
  (`<Name>_事件`) in the graph; delete it after catalog work.
- Writes run nodes → wires → `event_function` → pin values. A wildcard pin
  (promotable operators `工具|运算符|等于（==）` / `添加` / `小于（<）`,
  `工具|选择`, `工具|Array|创建数组`) refuses a literal until a wire has typed
  it ("Could not set value"), so values follow the wires.
- Binding a function to a dispatcher: a `事件分发器|创建事件` node with
  `"event_function": "<function>"`, wired
  `handler.OutputDelegate → bind.Delegate` on the `默认|BindEventto<Dispatcher>`
  node. The function must exist with the dispatcher's parameters; it can be set
  only after that wire, and the builder reads it back with
  `get_create_event_function`. A no-parameter dispatcher can also take a custom
  event (`event`) wired the same way.
- Wires are `["<id>.<output pin>", "<id>.<input pin>"]` with the pins' internal
  names (`then`, `execute`, `Condition`, `InString`), which stay English in a
  localized editor. A wrong pin name stops the build and prints the node's real
  pin names.
- Lay the nodes out in the spec: execution left to right on one row, data nodes
  below and to the left of their consumer
  ([layout rules](blueprint-delivery-standards.md#4-readable-graph-layout)).
- Nothing is saved, and nothing is rolled back: a failed write leaves the nodes
  already created. Read `build-report.json`, remove partial nodes
  (`delete_node`) and fix the spec before retrying. A batch script can roll back
  itself by listing `find_nodes(graph, title="")` before the build and deleting
  every node that was not there.
- It does not create comment frames (those need Python Remote Execution) or
  variables and functions (use the tools in the table above first).

## Graph edits

For an existing Blueprint's logic or connection lines, use the read-only
[graph inspection workflow](blueprint-graph-inspection.md) and
`scripts/inspect_blueprint.py`. It exports actual pin endpoints and verifies
links from both directions without compiling, saving or running catalog queries.
Read the linked interpretation guidance before turning the export into a
gameplay explanation or a proposed edit.

Read existing graphs before choosing an edit. For a local change, use typed
nodes/pins and preserve unrelated branches. Discover candidate node types and
their exact pin names; do not infer them from UI labels or old inventories.
Review named graphs with `scripts/blueprint_normalize.py` and
`scripts/blueprint_layout.py` in report mode first
([layout rules](blueprint-delivery-standards.md#4-readable-graph-layout)). Apply
only supported changes within the requested scope, preserving unrelated layout
and the user's window state. Do not recreate Getters or replace SET outputs by
name when owner/Target/local scope is unproven. Inspect connections/defaults, compile
logic edits and investigate errors/warnings. For comment-only work, verify frame
membership/text and unchanged logic-node positions/topology; compile if required
by the editing API. Validate changed runtime behavior with a bounded background
PIE or Simulate session when appropriate, preserving existing user sessions.

For DSL work, call `get_graph_dsl_docs` first. Do not treat the advertised
read/edit/write round trip as lossless without comparing its coverage to the
actual graph. Read the current transpiler semantics before replaying a script
over existing logic.

### Complex wiring and layout regression checks

Test reconverging branches, a loop with an early Break, and Sequence branches
sharing a pure producer when reviewing graph tooling. Keep an explicit expected
edge list, verify both complete PinIDs, and re-read pins after wildcard promotion,
dynamic-pin addition and compilation. A successful connection call is not the
readback. Compare defaults and links before and after each layout operation.

The layout planner constrains every forward data/execution dependency, including
all predecessors of a join and all consumers of a shared pure node. Only a stock
`ForEachLoopwithBreak` / `ForLoopwithBreak` Break reached from its LoopBody is
recognized as intentional feedback; an arbitrary pin named Break is insufficient.
Other dependency cycles stop that graph's planning before writes and need scoped review.
Official `arrange_nodes` and the skill planner can still leave long wires or
estimated crossings: run lint afterwards, retain those findings, and do not treat
a successful layout call as visual acceptance. Geometry is an estimate, not Slate.

For a non-latent function that can run on a transient object without world state,
an MCP invocation gap can be checked through Epic Python `new_object` and
`call_method(name, args=tuple(...))`. Compare independent expected outputs across
boundary inputs and repeated calls on the same instance. Reflection can return
an input array reference as an extra `unreal.Array` output: inspect the actual
return shape and also verify that the input remains unchanged. This is editor
Blueprint evaluation; it does not establish PIE, physics, timers or replication.

### Chinese module annotations

The user wants each authored module to remain easy to find for both humans and
future agents. Apply this to each new or modified module, including gameplay
Blueprints, animation/state graphs, materials and Niagara as appropriate:

- Wrap the module in a visible **Chinese comment frame**. Use a stable,
  searchable title such as
  `【初始化】【调试打印】【BP.BeginPlay.PrintSequence】开始运行：每隔0.3秒打印`.
  The Chinese labels and ID are textual search labels, not runtime Gameplay
  Tags. Preserve an existing module ID when extending its implementation.
- Explain the module's purpose, entry, significant parameters and important
  timing/branch conditions in the frame or relevant node comments. Add short
  Chinese comments to non-obvious nodes rather than restating every wire.
  For independent Sequence branches, explain cumulative delay versus waiting
  for the preceding branch, and document intentionally unused pins.
- Give new functions/variables/components clear names and Chinese categories.
  Every authored function graph gets a Chinese function frame around its entry
  (purpose, inputs, outputs, side effects, caller). Variable categories are
  written with `BlueprintTools.set_variable_category` and read with
  `get_variable_category`. Details-panel function descriptions, variable
  tooltips and function categories had no verified stock write route in the
  audited 5.8.4 build; recheck live tools after upgrades. Default to comment
  frames, supported categories and a handoff description table. The bundled
  MCPBlueprintMetadata plugin is optional for explicitly requested hover
  metadata
  ([delivery standards](blueprint-delivery-standards.md#5-chinese-explanations-for-functions-variables-and-modules)).
  Keep project/API identifiers stable; do not rename existing references just to
  translate them.
- Keep frame titles on one line (about 40 characters) and the explanation in the
  frame's details text; frames must not overlap or share members. A long wrapped
  title is how two frame headers end up drawn on top of each other.
- Use a consistent comment color by role within the project and leave enough
  padding for legible labels and bubble text. Group only this module's nodes;
  do not sweep unrelated branches into the frame or reorganize the entire asset.
- Include the asset/graph and module ID in a project-local module index when
  there are several modules or an index already exists. For a small change,
  the searchable frame and a concise handoff entry are sufficient; do not create
  runtime tags, extra gameplay variables or a global registry solely for indexing.

Prefer discovered official MCP comment/metadata tools when available. In the
tested UE 5.8.4 schema, BlueprintTools has no comment-frame operation and its
UK2Node enumerator omits comment nodes. Epic's public editor Python API does
provide `BlueprintGraphEditor.get_graph_editor(graph).add_comment_to_nodes(...)`,
`list_comment_nodes()` and BlueprintEditorLibrary comment text/color accessors.
For this user, invoke that public API through Epic's
[Python Remote Execution](official-python-remote.md); do not drive the editor
console or change the user's window layout. No custom bridge is needed.
Read the installed/live signatures,
preserve UE transactions, and verify frame membership, text and unchanged pin
topology before saving. An ObjectTools property listing can expose only an
`errorMsg` schema for node classes; do not treat that as supported comment writes
or assume an `isError=false` response guarantees useful property coverage.

In the tested build, an ordinary K2 node's `NodeComment` is not exposed to Python:
`get_editor_property('node_comment')` fails, and no comment methods appear on the
node. Use native group comment frames for node/branch explanations instead of
assuming a bubble setter exists. A comment frame's editable `font_size` and
multiline `node_details` are available through `set_editor_property`; its Details
text also appears in the tooltip. Keep short Chinese titles, a searchable module
ID, and the detailed purpose/entry/timing explanation. Verify all text and frame
membership before saving. This is annotation support, not general node-property
write coverage.

Comment frames therefore depend on Python Remote Execution being enabled in the
project. Check it before promising frames (`python_remote.py nodes` lists the
editor); when it is off, say so, deliver names, categories and the description
table, and leave frames for when the user enables it. `blueprint_lint.py` then
reports `annotations_unchecked` instead of failing; `--no-frames` skips the
frame read on purpose and keeps the category check.

Read-only inspections should report existing annotations and gaps without
adding comments, saving or clearing dirty flags. `scripts/blueprint_lint.py`
reads frames (`BlueprintGraphEditor.list_comment_nodes`,
`BlueprintEditorLibrary.get_comment_text` / `get_nodes_in_comment`) and reports
missing function/module frames, overlaps and long titles. Comment nodes are not
`K2Node`s, so `get_node_pos` rejects them. The current public `get_node_size`
accepts EdGraphNode comments, but their position properties remain protected;
size alone cannot establish containment. After reload, the native member cache
can be empty: `NodesUnderComment` is not serialized. The lint then uses Epic's
public `AssetExportTask` / `ObjectExporterT3D` to read the comment's serializable
model coordinates into a temporary local file, without opening a graph. It
checks the exact exported object, native class, size and field consistency,
then combines these bounds with each K2 node's public position and UE-provided
size (`get_node_size`, which can use the engine's estimate without a Slate cache).
It verifies that the node set and positions match the MCP snapshot before
using complete containment as coverage. `annotations.json` records the bounds,
members, partial intersections and `membership_source` for review.

This validates the graph model, not exact rendered Slate pixels, and does not
populate the native member cache. Unreadable/changed geometry or a partially
enclosed entry remains `frame_membership_unavailable`; a proven uncovered entry
remains `entry_without_frame`. Do not open/focus a graph, rewrite frames or
suppress unknown coverage merely to satisfy strict lint.

Function-entry coverage follows the same rule: an unrelated Chinese frame
elsewhere in the function graph does not establish its description coverage.
For `--inspect-dir`, keep the original `snapshot.json` and successful
`result.json` together. The lint requires both to identify the requested
Blueprint; missing/failed capture evidence or another asset is refused before
live annotation reads. Returned topology diagnostics also fail strict lint,
even when the visible layout looks clean. A reused snapshot remains evidence
of that capture, not a fresh runtime observation.

### The graph DSL needs an English editor

`write_graph_dsl(graph, code)` builds a whole event or function body from one
script and compiles it, which would replace dozens of
`create_node`/`connect_pins` calls. In UE 5.8.4 it only works when the editor
language is English, for reading and for writing:

- **Write:** in a Chinese editor a function containing `(if ...)` failed with
  `The node could not be created / Utilities|FlowControl|Branch does not exist`.
  The transpiler emits English type ids for its own constructs (`if`, `for`,
  `switch`, operators, casts) while the live catalog is localized
  (`工具|流程控制|分支`). The failed write left the graph with only its entry
  node. Epic's documented examples (`Development|PrintString`,
  `Variables|Default|GetMyVar`) do not exist under those names either.
- **Read:** see below; the decompiler compares the execution pin type with the
  literal `Exec`.

Do not change the user's editor language to get the DSL. If a task has many
graphs to author, tell the user that switching Editor Preferences > Region &
Language to English would allow one-call graph authoring, and let them decide.
Otherwise use the typed node tools.

In the tested Chinese editor, `read_graph_dsl` returned `""` for a `Move` function
whose `find_nodes` result contained 9 nodes and an EventGraph containing 15 nodes.
Direct and Programmatic calls behaved the same. `get_node_infos` successfully
returned node positions, defaults and connected pins. Its execution pin
`type_id` was localized as `执行`; installed `blueprint_dsl.py` defines
`EXEC_TYPE = 'Exec'` and compares it literally when finding entry nodes. This
explains why that decompiler can miss execution roots in the tested locale.

Use the official node/pin APIs for this case. An empty DSL does not mean an empty
graph and does not justify replacing a graph. Do not patch Epic's files, change
the user's editor language, or introduce a custom C++ bridge just for this
decompiler limitation. Recheck after upgrades.

### Node catalog queries can dirty a Blueprint

In the installed 5.8.4 implementation, `_BlueprintCache.get_macros` builds its
cache by adding and removing engine macro nodes in the supplied graph. A first
`find_node_types` or `find_node_categories` query can therefore mark its package
dirty. `get_node_type_pins` separately creates and removes a node to read pins.
Treat these as mutations when selecting the target, even though they look like
queries. Use an authorized candidate during authoring; use `get_node_infos` on
existing nodes for read-only inspection. Do not clear dirty flags or save the
asset to hide a query side effect.

The live audit observed this after querying an existing ABP's node catalog.
Twenty graph-node listings and five detailed node/pin readbacks still matched
their earlier results; the ABP had an unsaved dirty flag. This does not justify
calling these catalog queries side-effect-free.

## Animation and AI features

Read [animation-state-machines-mcp.md](animation-state-machines-mcp.md) for ABP,
animation state machines, BlendSpaces, Montages/Notifies, StateTree, Behavior
Tree and Control Rig workflows. Generic graph inspection and task Blueprint
logic do not establish specialized tree-topology authoring coverage.

## Programmer checks for a scoped gameplay feature

These are implementation decisions to verify when relevant, not claims of
additional MCP tools. Start from the existing architecture and change the
smallest complete gameplay path.

- **Input and ownership:** inspect the actual Enhanced Input phases and axis
  mapping, mapping-context setup, controller possession, local-player ownership,
  movement settings and camera component. A correct event wire cannot compensate
  for an inactive mapping context or an unpossessed pawn.
- **Functions and events:** give a function an explicit input/output contract;
  use events/delegates for asynchronous responses. Check latent-node restrictions
  in the actual graph type. Follow native/parent/interface calls before replacing
  behavior; use the interface event signature exposed by the current parent.
- **State and references:** identify who owns each value and who updates it.
  Distinguish class defaults, construction-time values, runtime component state
  and animation-instance values. Validate lifetime and object references at the
  point of use; define what happens when an async target disappears.
- **Timers and delegates:** bound repeated work, retain a timer handle when it
  needs cancellation, avoid duplicate bindings, and clean up when the owning
  actor/component ends play. Use UE gameplay timers/events for shipped behavior;
  editor Python callbacks are not the game's runtime implementation.
- **Replication:** when multiplayer is in scope, identify authority and owning
  connection, RPC direction/reliability, replicated-property/RepNotify behavior
  and the client presentation path. A local Blueprint compile or single-player
  PIE does not validate server/client behavior. Test the relevant network roles.
- **UI and reusable components:** preserve existing interfaces, dispatchers,
  component APIs and data assets instead of duplicating state in the widget or
  casting every consumer to one concrete character class. Unbind subscriptions
  when the widget/component lifecycle requires it.
- **Verification:** re-read affected pin links, variable defaults and component
  properties, compile the changed Blueprint/dependents as needed, and inspect the
  specific success, failure and cancellation paths in a bounded runtime check.
  Do not run PIE or compile solely to explain an asset during a read-only task.

## Extend with the appropriate official plugin

An absent domain in live discovery can mean a disabled plugin. Check the
installed descriptor and enable only what the project needs, then restart if
required and refresh the inventory. The tested engine also ships these official
programming-related families:

- `AutomationTestToolset`: test discovery/execution.
- `PluginToolset`, `LiveCodingToolset`: project plugin/build and C++ iteration.
- `AIModuleToolset`, `StateTreeToolset`: AI and StateTree tooling.
- `GameplayTagsToolset`, `GASToolsets`, `GameFeaturesToolset`: gameplay
  framework tooling.
- `SlateInspectorToolset`, `MVVMToolset`: editor UI inspection and UI binding tooling.
- `DataRegistryToolset`, `PCGToolset`: data and procedural gameplay/editor workflows.

These families were verified in installed source. A follow-up enabled and
discovered AIModuleToolset and StateTreeToolset live; the remaining listed
families were not enabled by this audit. UMG and animation tools can also live
inside their owning official plugins: inspect those descriptors instead of
assuming every toolset has a separate plugin with the same name. Do not enable
`AllToolsets` merely to work around one missing dependency.

For other programmer features, start with the existing Blueprint architecture:
input/actions and actor components, interfaces/dispatchers, data assets/tables,
UMG interaction, gameplay tags/abilities and replicated gameplay. Discover the
relevant official tools per operation and validate the changed behavior; this
task list is not a claim that every specialized editor or debugger API exists.

Check the live schema for breakpoint/debug stepping, semantic lint, specialized
graph layout, private properties and other advanced needs before declaring a
gap. When the official operation is actually unavailable, use a public
`unreal.*` API through [background Remote Execution](official-python-remote.md)
for that one operation. Keep the rest of the workflow on Epic MCP.
