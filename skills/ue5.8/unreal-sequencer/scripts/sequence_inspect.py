#!/usr/bin/env python3
"""Read-only report of a Level Sequence: settings, bindings, tracks, sections, keys, camera cuts, shots, lint.

    python scripts/sequence_inspect.py /Game/Cinematics/SEQ010_Intro/LS_SEQ010_Intro_Master --out <dir> [--strict] [--recursive]
        [--player /Game/Cinematics/SEQ010_Intro/Blueprints/BP_SEQ010_Intro_Player]

Uses official MCP first; stock Python reads only the documented metadata gaps. When Python Remote
Execution is not enabled in the project, the MCP structure is still reported and the lint says which
checks could not run (metadata_unavailable). Nothing is opened, edited or saved.
--recursive also inspects every sequence a shot/sub section plays (a master and its shots).
--player reads the LevelSequenceActor Blueprint the game plays the sequence with (its playback settings).
It also reports how the sequence plays and ends: evaluation type, clock, each section's "When Finished",
shot offsets and loops, event-track settings and runtime conditions.
Lint rules: no_camera_cuts, cut_without_camera, cut_overlap, cut_gap, cut_unbounded, unused_camera,
shot_without_sequence, shot_gap, shot_overlap, shot_unbounded, empty_track, empty_section,
animation_missing, key_outside_range, metadata_unavailable, clock_ignores_pause, keep_state,
player_sequence_mismatch, player_unreadable, condition_forced_in_editor, event_track, shot_time_scale.
--strict exits 1 when an error or warning remains (in any inspected sequence).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from sequencer_tools.inspect import lint, mcp_dump, summarize  # noqa: E402

SCHEMA_VERSION = "sequence_inspect/3"


def dump_sequence(asset: str, project: str | None) -> dict:
    """One sequence's structure (also used by sequence_sample.py)."""
    from sequencer_tools.editor import Editor
    editor = Editor(project)
    try:
        return mcp_dump(editor, asset)
    finally:
        editor.close()


def build_report(dump: dict) -> dict:
    findings = lint(dump)
    return {"sequence": dump["sequence"], "summary": summarize(dump), "findings": findings,
            "passed": not any(f["severity"] in ("error", "warning") for f in findings), "dump": dump}


def read_player(editor, path: str) -> dict:
    """The player Blueprint's class defaults, or the reason they could not be read (reported as an error)."""
    try:
        data = editor.read_player(path)
    except Exception as exc:
        return {"path": path, "error": str(exc)[:300]}
    target = data.get("levelSequenceAsset")
    return {"path": path, "sequence": target.get("refPath") if isinstance(target, dict) else target,
            "settings": data.get("playbackSettings"), "replicate": data.get("bReplicatePlayback")}


def inspect_sequences(asset: str, project: str | None, recursive: bool, player: str | None = None) -> list[dict]:
    """The requested sequence first, then (with recursive) each sequence its shot/sub sections play, once."""
    from sequencer_tools.editor import Editor
    editor = Editor(project)
    try:
        reports, queue, seen = [], [(asset.split(".")[0], None)], set()
        while queue:
            path, parent = queue.pop(0)
            if path in seen:
                continue
            seen.add(path)
            dump = mcp_dump(editor, path)
            if parent:
                dump["played_by"] = parent
            elif player:
                dump["player"] = read_player(editor, player)
            report = build_report(dump)
            reports.append(report)
            if recursive:
                queue += [(s["sequence"].split(".")[0], path) for s in report["summary"]["shots"] if s["sequence"]]
        return reports
    finally:
        editor.close()


def render_markdown(report: dict) -> str:
    s = report["summary"]
    lines = [f"# Sequence: {report['sequence']}", "",
             f"- {s['fps']} fps, frames {s['playback'][0]}-{s['playback'][1]} ({s['seconds']} s)",
             f"- Cameras: {', '.join(s['cameras']) or 'none'}",
             f"- Evaluation {s.get('evaluation') or 'unknown'}, clock {s.get('clock') or 'unknown'}"
             + (f" (ignored: played by {report['dump']['played_by']})" if report["dump"].get("played_by") else ""),
             f"- When finished: {', '.join(f'{k} x{v}' for k, v in s.get('completion', {}).items()) or 'unknown'}", ""]
    if s.get("player"):
        p = s["player"]
        settings = p.get("settings") or {}
        lines += ["## Player", "", f"- {p['path']}: " + (p["error"] if p.get("error") else
                  f"plays {p.get('sequence')}, auto play {settings.get('bAutoPlay')}, loop {(settings.get('loopCount') or {}).get('value')}, "
                  f"rate {settings.get('playRate')}, finish {settings.get('finishCompletionStateOverride')}, "
                  f"disable movement {settings.get('bDisableMovementInput')}, hide HUD {settings.get('bHideHud')}"), ""]
    if s["shots"]:
        lines += ["## Shots", ""] + [f"- {c['start']}-{c['end']}: {c['sequence'] or 'no sequence'}"
                                     + (f" (starts {c['offset_frames']} frames in)" if c.get("offset_frames") else "")
                                     + (" (loops)" if c.get("loop") else "") for c in s["shots"]] + [""]
    if s.get("events"):
        lines += ["## Events", ""] + [f"- {e['owner']}: {e['track']}, {e['sections']} sections, fires {e.get('position')}, "
                                      f"forwards {e.get('fire_forwards')}, backwards {e.get('fire_backwards')}" for e in s["events"]] + [""]
    if s.get("conditions"):
        lines += ["## Conditions", ""] + [f"- {c['owner']}: {c['on']} {c['class']}"
                                          + (" (editor force true)" if c.get("editor_force_true") else "")
                                          + (" (inverted)" if c.get("invert") else "") for c in s["conditions"]] + [""]
    lines += ["## Camera cuts", ""]
    lines += [f"- {c['start']}-{c['end']}: {c['camera']}" for c in s["cuts"]] or ["- none"]
    lines += ["", "## Bindings", ""] + [f"- {b['name']}: {', '.join(b['tracks']) or 'no tracks'}" for b in s["bindings"]]
    lines += ["", f"## Lint ({'passed' if report['passed'] else 'failed'})", ""]
    lines += [f"- [{f['severity']}] {f['rule']}: {f['message']}" for f in report["findings"]] or ["- clean"]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("sequence")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--project", default=os.environ.get("UE_MCP_PROJECT"))
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--recursive", action="store_true", help="Also inspect the sequences played by shot/sub sections")
    parser.add_argument("--player", help="The LevelSequenceActor Blueprint that plays this sequence in the game")
    args = parser.parse_args(argv)
    reports = inspect_sequences(args.sequence, args.project, args.recursive, args.player)
    report = {"tool": "sequence_inspect", "schema_version": SCHEMA_VERSION, **reports[0],
              "children": reports[1:], "passed": all(r["passed"] for r in reports)}
    text = "\n".join(render_markdown(r) for r in reports)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "inspect.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (args.out / "inspect.md").write_text(text, encoding="utf-8")
    print(text)
    return 1 if args.strict and not report["passed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
