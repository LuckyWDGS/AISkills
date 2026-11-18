"""Fit a perspective camera to labelled UE world points in a photograph.

The solve is offline and keeps the supplied roll and all world coordinates fixed.
Use --evaluate-only to measure a known camera without fitting it.
"""

import argparse
import json
from pathlib import Path

import numpy as np


def vector(values, length, label):
    result = np.asarray(values, dtype=float)
    if result.shape != (length,) or not np.isfinite(result).all():
        raise ValueError(f"{label} needs {length} finite numbers")
    return result


def project(points, pose, roll, size):
    """Return pixel centres (top left is 0,0) and signed forward depth in cm."""
    location = pose[:3]
    yaw, pitch, fov = np.radians(pose[3:])
    cy, sy = np.cos(yaw), np.sin(yaw)
    cp, sp = np.cos(pitch), np.sin(pitch)
    cr, sr = np.cos(np.radians(roll)), np.sin(np.radians(roll))
    forward = np.array([cp * cy, cp * sy, sp])
    level_right = np.array([-sy, cy, 0])
    level_up = np.cross(forward, level_right)
    right = cr * level_right - sr * level_up
    up = sr * level_right + cr * level_up

    relative = points - location
    depth = relative @ forward
    focal_px = 0.5 * size[0] / np.tan(0.5 * fov)
    # Keep trial steps around the camera plane finite. Actual poses are checked below.
    offset = np.column_stack((relative @ right, -(relative @ up)))
    pixels = (size - 1) / 2 + focal_px * offset / np.maximum(depth[:, None], 1e-6)
    return pixels, depth


def fit_pose(world, observed, weights, initial, roll, size):
    try:
        from scipy.optimize import least_squares
    except ImportError as error:
        raise ValueError("Fitting needs SciPy. --evaluate-only needs only NumPy.") from error

    if len(np.unique(world, axis=0)) < 4 or np.linalg.matrix_rank(world - world.mean(axis=0)) < 2:
        raise ValueError("Fitting needs at least four distinct anchors spanning more than one line")

    def residual(pose):
        pixels, _ = project(world, pose, roll, size)
        return ((pixels - observed) * np.sqrt(weights[:, None])).ravel()

    lower = [-np.inf, -np.inf, -np.inf, -np.inf, -90, 0]
    upper = [np.inf, np.inf, np.inf, np.inf, 90, 180]
    result = least_squares(residual, initial, bounds=(lower, upper), jac="3-point", x_scale="jac")
    if not result.success:
        raise ValueError(f"Camera fit did not converge: {result.message}")
    # A front-facing wall can be reproduced at many combinations of forward position
    # and focal length, even with hundreds of perfectly labelled points on the wall.
    _, depth = project(world, result.x, roll, size)
    if np.ptp(depth) <= 1e-7 * np.max(np.abs(depth)):
        raise ValueError("Equal viewing depths leave forward position and FOV ambiguous. Add a nearer or farther off-axis anchor.")
    lengths = np.linalg.norm(result.jac, axis=0)
    if np.any(lengths == 0) or np.linalg.matrix_rank(result.jac / lengths, tol=1e-7) < 6:
        raise ValueError("The anchors do not resolve camera pose and FOV. Add landmarks at another depth.")
    return result.x


def analyze(data, evaluate_only):
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object with imageSize, camera and points")
    size = vector(data["imageSize"], 2, "imageSize")
    if np.any(size < 1) or np.any(size != np.floor(size)):
        raise ValueError("imageSize needs the photograph's positive integer width and height")
    camera = data["camera"]
    if not isinstance(camera, dict):
        raise ValueError("camera must contain location, rotation and horizontal fOV")
    if camera.get("projectionMode", "Perspective") != "Perspective":
        raise ValueError("This projection expects a perspective camera")
    location, rotation = camera["location"], camera["rotation"]
    initial = vector([location[k] for k in "xyz"] +
                     [rotation["yaw"], rotation["pitch"], camera["fOV"]], 6, "camera")
    roll = float(rotation.get("roll", 0))
    if not np.isfinite(roll) or abs(initial[4]) >= 90 or not 0 < initial[5] < 180:
        raise ValueError("Use finite roll, pitch between -90 and 90, and horizontal fOV between 0 and 180 degrees")

    points = data["points"]
    if not isinstance(points, list) or not points:
        raise ValueError("points needs at least one labelled correspondence")
    names = [point["name"] for point in points]
    if any(not isinstance(name, str) or not name.strip() for name in names) or len(set(names)) != len(names):
        raise ValueError("Give each landmark a unique, non-empty name")
    world = np.stack([vector(point["ueCm"], 3, name) for point, name in zip(points, names)])
    observed = np.stack([vector(point["photoPx"], 2, name) for point, name in zip(points, names)])
    weights = vector([point.get("weight", 1) for point in points], len(points), "weights")
    used = weights > 0
    if (weights < 0).any() or not used.any():
        raise ValueError("Weights must be non-negative, with at least one positive anchor")
    weights = weights / weights.max()

    def visible_pixels(positions, labels, pose):
        pixels, depths = project(positions, pose, roll, size)
        hidden = [name for name, depth in zip(labels, depths) if depth <= 1e-6]
        if hidden:
            raise ValueError(f"Photographed landmarks on or behind the camera plane: {', '.join(hidden)}")
        return pixels

    def used_rms(errors):
        return float(np.sqrt(np.average(errors ** 2, weights=weights[used])))

    fit_names = [name for name, keep in zip(names, used) if keep]
    initial_pixels = visible_pixels(world[used], fit_names, initial)
    initial_error = np.linalg.norm(initial_pixels - observed[used], axis=1)
    pose = initial if evaluate_only else fit_pose(world[used], observed[used], weights[used], initial, roll, size)
    projected = visible_pixels(world, names, pose)
    offsets = projected - observed
    errors = np.linalg.norm(offsets, axis=1)
    return {
        "camera": {"location": dict(zip("xyz", pose[:3].tolist())),
                   "rotation": {"pitch": float(pose[4]), "yaw": float(pose[3]), "roll": roll}, "fOV": float(pose[5])},
        "initialWeightedRmsPx": used_rms(initial_error),
        "weightedRmsPx": used_rms(errors[used]),
        "heldOutRmsPx": float(np.sqrt(np.mean(errors[~used] ** 2))) if (~used).any() else None,
        "points": [{"name": name, "projectedPx": xy.tolist(), "offsetPx": offset.tolist(), "errorPx": float(error)}
                   for name, xy, offset, error in zip(names, projected, offsets, errors)],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("anchors", type=Path, help="UTF-8 JSON. See the reference-interiors guide.")
    parser.add_argument("--evaluate-only", action="store_true", help="Report errors at the supplied pose")
    args = parser.parse_args()
    try:
        data = json.loads(args.anchors.read_text(encoding="utf-8-sig"))
        output = analyze(data, args.evaluate_only)
    except (OSError, KeyError, TypeError, ValueError, np.linalg.LinAlgError) as error:
        parser.exit(2, f"{parser.prog}: {error}\n")
    print(json.dumps(output, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
