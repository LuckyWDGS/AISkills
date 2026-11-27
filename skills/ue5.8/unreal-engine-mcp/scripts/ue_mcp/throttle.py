"""Turn the editor's background CPU throttle off for a block of calls, and always turn it back on.

With "Use Less CPU when in Background" on, an unfocused editor answers one tool call per ~0.33 s; off, ~0.02 s.
SetSectionProperties writes the user's global EditorSettings.ini at once (measured on UE 5.8.4), so the change is
shared by every project of that engine version: pass enabled=True only on the user's request. A marker file is
written before the change and removed after the restore; when an editor crash or a killed run leaves it behind,
the next call (with or without enabled) turns the preference back on first and reports "recovered". The marker
is the one the Sequencer skill uses, so either skill recovers a run the other left unfinished.
"""

from __future__ import annotations

import json
from contextlib import contextmanager
from typing import Any, Iterator

from .paths import default_state_dir
from .preflight import PERFORMANCE, THROTTLE
from .protocol import unwrap_result


def read_throttle(client: Any) -> bool | None:
    """The preference's value; None when it cannot be read (ConfigSettingsToolset disabled)."""
    try:
        values = unwrap_result(client.call_resolved_tool("ConfigSettingsToolset", "GetSectionPropertyValues",
                                                         {"propertyNames": [THROTTLE], **PERFORMANCE}))
    except Exception:  # a disabled toolset plugin is not a build failure
        return None
    values = json.loads(values) if isinstance(values, str) else values
    value = values.get(THROTTLE) if isinstance(values, dict) else None
    return value if isinstance(value, bool) else None


def write_throttle(client: Any, value: bool) -> None:
    ok = unwrap_result(client.call_resolved_tool("ConfigSettingsToolset", "SetSectionProperties",
                                                 {"propertiesJson": json.dumps({THROTTLE: value}), **PERFORMANCE}))
    if ok is not True or read_throttle(client) is not value:
        raise RuntimeError(f"{THROTTLE} readback is not {value}; check Editor Preferences > Performance")


@contextmanager
def unthrottled(client: Any, enabled: bool) -> Iterator[dict[str, Any]]:
    """Yields {"before", "changed"} and adds "restored" / "recovered" as they happen."""
    marker = default_state_dir() / "throttle-restore.json"
    info: dict[str, Any] = {"before": read_throttle(client), "changed": False}
    if marker.is_file() and info["before"] is False:
        write_throttle(client, True)              # an earlier run never restored the user's preference
        marker.unlink()
        info.update(before=True, recovered=True)
    elif marker.is_file():
        marker.unlink()                           # already back on (the user or another run restored it)
    if enabled and info["before"] is True:
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text(json.dumps({"property": THROTTLE, "restore_to": True}), encoding="utf-8")
        write_throttle(client, False)
        info["changed"] = True
    try:
        yield info
    finally:
        if info["changed"]:
            write_throttle(client, True)
            marker.unlink(missing_ok=True)
            info["restored"] = True
