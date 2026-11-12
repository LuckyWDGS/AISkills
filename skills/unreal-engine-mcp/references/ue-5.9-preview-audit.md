# UE 5.9 Preview: source findings and compatibility work

Checked 2026-11-11 (America/Los_Angeles). This is a **static installed-source
comparison**, not a live MCP acceptance result. No editor was running during
setup; no engine configuration or UE asset was changed.

## Baseline and isolated development

The `ue5.9-mcp` branch has an initial commit containing the user's current
UE 5.8 skill state, including the existing uncommitted Blueprint-tool changes
copied from the stable checkout. The stable checkout and installed junctions
were left in place. Develop the five sibling UE skills in this worktree
together; they share `unreal-engine-mcp/scripts/ue_mcp`.

Use `Build.version` as version evidence. The compared installations report:

| Engine | Changelist | Branch |
|---|---|---|
| 5.8.4 | 58902052 | `++UE5+Release-5.8` |
| 5.9.0 Preview | 60351404 | `++UE5+Release-5.9` |

## Changes that affect the client first

1. **Discovery names changed.** The 5.9 MCP settings describe search mode as
   exposing `list_toolsets`, `describe_toolsets`, `describe_tools`, and
   `call_tool`; the 5.8 settings describe the singular `describe_toolset`.
   Inspect live `tools/list` and the returned schemas before adapting dispatch.
2. **Official Python execution is available through a new toolset.**
   `EditorToolset/Content/Python/editor_toolset/toolsets/python_scripting.py`
   declares `PythonScriptingTools.read_me`, `execute_python`, `search_symbols`
   and `get_symbol`. The executor runs on the editor game thread and supports
   top-level `await`. Its instructions require reading `read_me` first and
   looking up public APIs through the symbol tools. Discover this built-in
   route before considering Python Remote Execution for a missing operation.
   Existing `run-script` helpers still expect the 5.8 ProgrammaticToolset
   contract and have not been validated or ported here.
3. **Blueprint operations moved to native tools.** The new `BlueprintToolsets`
   plugin contains `UBlueprintToolset` and `UBlueprintDslToolset`. The remaining
   Python Blueprint module explicitly says most graph/node/pin/variable/layout
   operations moved to native C++. Compare argument and result schemas rather
   than treating every moved function as a newly added capability.
4. **Settings and protocol handling expanded.** The ModelContextProtocol plugin
   descriptor is enabled by default in the inspected 5.9 build; the settings
   class itself still defaults `bAutoStartServer` to false. Effective startup
   also depends on the host/configuration, so plugin presence is not proof of a
   listening server. New settings cover origins, maximum protocol version,
   project/user instructions and media dumping. Source still supports the
   2025-06-18 initialization version used by the existing client; newer protocol
   support is not a reason to change the client default without testing.

## Useful control additions to test

The following counts cover only C++ `AICallable` declarations in source headers
and decorated Python `tool_call` methods in the named plugin, excluding tests.
They are not counts of registered or successfully tested tools.

| Area | Installed-source findings | First useful check |
|---|---|---|
| Blueprint | Native graph editing plus variable categories/tooltips, delegate helpers, connected subgraphs, graph diffs and GraphDsl revision-based edits | Inspect an existing test Blueprint, then author/compile a scoped candidate |
| StateTree | 9 declarations in 5.8, 49 in 5.9; adds subtree/state/task/condition/consideration/evaluator/global-task editing and compilation | Read an existing fixture, then add/remove a task on a candidate |
| Materials / objects | `GetStatistics`, `DiffMaterial`, `DiffFunction`, and `ObjectToolset.GetPropertySchema` | Read shader statistics, compare two known material assets and inspect a nested property schema |
| Niagara | 56 declarations in 5.8, 57 in 5.9; adds `SetNiagaraScriptDescription` | Check renderer/stack/compile contracts before testing script-description writes |
| PCG | 31 declarations in 5.8, 33 in 5.9; adds `WaitForGraphInstance` and `GetExecutionSources` | Inspect evaluation sources and await a known generated graph |
| Capture | New SceneCaptureToolset lists viewports, reads views and captures an explicit transform or an active view | Verify capture output and that the user's camera stays unchanged |
| Performance / debugging | New PerfToolset reads CSV profiler information/statistics; RewindDebuggerToolset exposes recorded object events/properties and trace details | Inspect existing recordings; do not infer live CPU/GPU profiling from CSV queries |
| Knowledge / files | New KnowledgeBaseToolset queries knowledge and can write entries; FileSystemToolset provides scoped file operations | Start with a knowledge query and a read in the test project's directory |

The inspected `Experimental/Toolsets` directory contains 27 plugin directories
in 5.8 and 50 in 5.9 (25 newly present, two absent from that location). This is
only a directory comparison. Functions also moved to other engine modules;
neither an absent directory nor a lower per-plugin declaration count proves
that a capability was removed. In particular, animation/Sequencer tools need
cross-module discovery before updating the existing sequencing helpers.

## Validation order for this branch

1. Connect only to the intended 5.9 test editor, using a separate port/cache and
   an absolute project guard. Capture editor identity and fresh `tools/list`.
2. Check discovery dispatch and describe individual tools before using them.
3. Verify read paths in Blueprint, material, Niagara, PCG and Sequencer domains.
4. Exercise writes only in the selected test project; read back, compile and
   check behavior according to the changed contract.
5. Before sharing changes with the stable skills, run the relevant checks in a
   5.8 editor too, retaining the 5.8 routes where the schemas differ.

Raw source snapshots and machine-specific paths belong in ignored
`.codex/session/ue59-setup/`, not in the reusable skill package.

Official background: [5.9 Preview release notes](https://dev.epicgames.com/documentation/unreal-engine/unreal-engine-5-9-release-notes?lang=en-US)
and [MegaJam Preview announcement](https://forums.unrealengine.com/t/unreal-engine-5-9-megajam-preview/2852840).
