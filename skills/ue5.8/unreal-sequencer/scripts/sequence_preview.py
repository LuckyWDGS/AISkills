#!/usr/bin/env python3
"""Rough framing previews for a built shot, without opening Sequencer or moving the user's viewport camera.

    python scripts/sequence_preview.py --apply-report <dir>/apply-report.json --project MyGame --out <dir>/preview
    python scripts/sequence_preview.py --apply-report <dir>/apply-report.json --project MyGame --out <dir>/preview --all-keys

For every camera in an apply report it captures the level from the camera's first and last key pose
(EditorAppToolset.CaptureViewport with a capture transform). Use it to answer "is the camera pointing at
the set, is something in the way" before asking for the UI workflow.

It is not the shot: the capture uses the viewport's own field of view and aspect ratio (reported per
image), not the camera's focal length or filmback, and nothing the sequence spawns is in the picture.
Framing, depth of field and subjects that are spawnables still need sequence_render.py.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

SCHEMA_VERSION = "sequence_preview/1"
LIMITS = ["viewport field of view and aspect ratio, not the camera's lens or filmback",
          "spawnables (cameras, characters, props of the sequence) are not in the picture",
          "editor sprites and helpers may be visible"]


def poses(report: dict, all_keys: bool) -> list[dict]:
    """[{camera, frame, pose}] from an apply report's resolved camera keys (location + pitch/yaw/roll)."""
    rows = []
    for camera_id, info in report.get("cameras", {}).items():
        keys = [k for k in info.get("keys", []) if k.get("location") and k.get("rotation")]
        for key in keys if all_keys else ([keys[0], keys[-1]] if len(keys) > 1 else keys):
            pitch, yaw, roll = (list(key["rotation"]) + [0.0])[:3]
            x, y, z = key["location"]
            rows.append({"camera": camera_id, "frame": key["frame"],
                         "pose": {"location": {"x": x, "y": y, "z": z}, "rotation": {"pitch": pitch, "yaw": yaw, "roll": roll},
                                  "scale": {"x": 1, "y": 1, "z": 1}}})
    return rows


def capture_all(client, rows: list[dict], out_dir: Path) -> list[dict]:
    from ue_mcp.capture import capture_viewport

    out_dir.mkdir(parents=True, exist_ok=True)
    images = []
    for row in rows:
        stem = re.sub(r"[^A-Za-z0-9_-]+", "-", f"{row['camera']}_f{row['frame']:04d}")
        try:
            frame = capture_viewport(client, out_dir / f"{stem}.png", row["pose"])
            images.append({"camera": row["camera"], "frame": row["frame"], **frame})
        except Exception as exc:  # one failed capture is reported; a failing route is not retried in a loop
            images.append({"camera": row["camera"], "frame": row["frame"], "error": str(exc)[:300]})
            break
    return images


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apply-report", type=Path, required=True, help="apply-report.json from sequence_plan_apply.py")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--all-keys", action="store_true", help="Capture every camera key instead of the first and last")
    parser.add_argument("--project", default=os.environ.get("UE_MCP_PROJECT"))
    args = parser.parse_args(argv)
    if not args.project:
        parser.error("--project or UE_MCP_PROJECT is required")
    result = json.loads(args.apply_report.read_text(encoding="utf-8")).get("result") or {}
    rows = poses(result, args.all_keys)
    if not rows:
        parser.error("the apply report has no camera keys with a location and a rotation")

    from sequencer_tools.mcp import connect
    client = connect(project=args.project, timeout=60)
    try:
        images = capture_all(client, rows, args.out)
    finally:
        client.close()
    report = {"tool": "sequence_preview", "schema_version": SCHEMA_VERSION, "sequence": result.get("sequence"),
              "images": images, "not_the_shot": LIMITS, "ok": bool(images) and all("error" not in i for i in images)}
    (args.out / "preview.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for image in images:
        print(image["camera"], image["frame"], image.get("path") or image.get("error"),
              f"fov={image.get('camera_fov')}" if "error" not in image else "")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
