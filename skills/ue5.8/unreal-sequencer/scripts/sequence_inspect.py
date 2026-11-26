#!/usr/bin/env python3
"""Read-only report of a Level Sequence: settings, bindings, tracks, sections, keys, camera cuts, shots, lint.

    python scripts/sequence_inspect.py /Game/Cinematics/SEQ010_Intro/LS_SEQ010_Intro_Master --out <dir> [--strict] [--recursive]

Uses official MCP first; stock Python reads only the documented metadata gaps. When Python Remote
Execution is not enabled in the project, the MCP structure is still reported and the lint says which
checks could not run (metadata_unavailable). Nothing is opened, edited or saved.
--recursive also inspects every sequence a shot/sub section plays (a master and its shots).
Lint rules: no_camera_cuts, cut_without_camera, cut_overlap, cut_gap, cut_unbounded, unused_camera,
shot_without_sequence, shot_gap, shot_overlap, shot_unbounded, empty_track, empty_section,
animation_missing, key_outside_range, metadata_unavailable.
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

SCHEMA_VERSION = "sequence_inspect/2"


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


def inspect_sequences(asset: str, project: str | None, recursive: bool) -> list[dict]:
    """The requested sequence first, then (with recursive) each sequence its shot/sub sections play, once."""
    from sequencer_tools.editor import Editor
    editor = Editor(project)
    try:
        reports, queue, seen = [], [asset.split(".")[0]], set()
        while queue:
            path = queue.pop(0)
            if path in seen:
                continue
            seen.add(path)
            report = build_report(mcp_dump(editor, path))
            reports.append(report)
            if recursive:
                queue += [s["sequence"].split(".")[0] for s in report["summary"]["shots"] if s["sequence"]]
        return reports
    finally:
        editor.close()


def render_markdown(report: dict) -> str:
    s = report["summary"]
    lines = [f"# Sequence: {report['sequence']}", "",
             f"- {s['fps']} fps, frames {s['playback'][0]}-{s['playback'][1]} ({s['seconds']} s)",
             f"- Cameras: {', '.join(s['cameras']) or 'none'}", ""]
    if s["shots"]:
        lines += ["## Shots", ""] + [f"- {c['start']}-{c['end']}: {c['sequence'] or 'no sequence'}" for c in s["shots"]] + [""]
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
    args = parser.parse_args(argv)
    reports = inspect_sequences(args.sequence, args.project, args.recursive)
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
