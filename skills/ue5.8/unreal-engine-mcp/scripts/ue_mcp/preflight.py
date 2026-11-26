"""Session preflight: the three facts that decide how a task runs (see references/shared-conventions.md).

Read-only. It reports the editor's background throttle, whether Python Remote Execution is enabled, the
PIE state and, when the log still has it, the editor language. It changes nothing.
"""

from __future__ import annotations

import json
import re
from typing import Any

from .protocol import unwrap_result

PERFORMANCE = {"containerName": "Editor", "categoryName": "General", "sectionName": "EditorPerformanceSettings"}
PYTHON = {"containerName": "Project", "categoryName": "Plugins", "sectionName": "Python"}
THROTTLE = "bThrottleCPUWhenNotForeground"
REMOTE = ["bRemoteExecution", "remoteExecutionMulticastBindAddress", "remoteExecutionMulticastTtl"]


def _decoded(value: Any) -> Any:
    return json.loads(value) if isinstance(value, str) and value.strip().startswith(("{", "[")) else value


def _try(client: Any, toolset: str, tool: str, **args: Any) -> tuple[Any, str | None]:
    try:
        return _decoded(unwrap_result(client.call_resolved_tool(toolset, tool, args))), None
    except Exception as exc:  # a disabled toolset plugin is a finding, not a failure
        return None, str(exc)[:200]


def preflight(client: Any) -> dict[str, Any]:
    """{"pie_running", "background_throttle", "remote_execution", "editor_language", "notes": [...]}; unknown values are None."""
    notes: list[str] = []
    pie, error = _try(client, "EditorAppToolset", "IsPIERunning")
    if error:
        notes.append(f"PIE state unknown: {error}")
    throttle, error = _try(client, "ConfigSettingsToolset", "GetSectionPropertyValues", propertyNames=[THROTTLE], **PERFORMANCE)
    throttle = throttle.get(THROTTLE) if isinstance(throttle, dict) else None
    if error:
        notes.append("Background throttle unknown (ConfigSettingsToolset unavailable): each call may take ~0.33 s")
    elif throttle is True:
        notes.append("'Use Less CPU when in Background' is on: an unfocused editor answers one call per ~0.33 s instead of "
                     "~0.02 s. Turning it off needs the user's consent and is written to their global editor settings at once.")
    remote, error = _try(client, "ConfigSettingsToolset", "GetSectionPropertyValues", propertyNames=REMOTE, **PYTHON)
    remote = remote if isinstance(remote, dict) else None
    if remote is None:
        notes.append("Python Remote Execution setting unknown; `python_remote.py nodes` lists editors that answer")
    elif remote.get("bRemoteExecution") is not True:
        notes.append("Python Remote Execution is off: Blueprint comment frames cannot be read or written, blueprint_lint.py "
                     "reports annotations_unchecked and sequence_inspect.py reports metadata_unavailable. Enabling it saves a "
                     "project setting.")
    language = None
    lines, _ = _try(client, "LogsToolset", "GetLogEntries", pattern="language", category="LogInit", maxEntries=20)
    for line in lines if isinstance(lines, list) else []:
        match = re.search(r"language \(([A-Za-z-]+)\)|[Ll]anguage(?: to|:)\s*'?([A-Za-z]{2}(?:-[A-Za-z]+)*)", str(line))
        if match:
            language = match.group(1) or match.group(2)
    if language is None:
        notes.append("Editor language not found in the log; a non-English editor localizes Blueprint node type ids and "
                     "disables Epic's graph DSL (check an execution pin's type_id: 'Exec' means English)")
    elif not language.lower().startswith("en"):
        notes.append(f"Editor language is {language}: Blueprint node type ids are localized and Epic's graph DSL is unavailable")
    return {"pie_running": pie if isinstance(pie, bool) else None, "background_throttle": throttle if isinstance(throttle, bool) else None,
            "remote_execution": remote, "editor_language": language, "notes": notes}
