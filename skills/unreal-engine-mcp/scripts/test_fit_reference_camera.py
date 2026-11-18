"""Regression checks for the depth/FOV ambiguity and independent photo landmarks."""

import math
import unittest
from importlib.util import find_spec

HAS_NUMPY = find_spec("numpy") is not None
HAS_SCIPY = find_spec("scipy") is not None
if HAS_NUMPY:
    from fit_reference_camera import analyze


def photographed_point(name, x, y, z, weight=1):
    # Independently known camera: origin, zero rotation, 800 x 600, horizontal FOV 90.
    return {"name": name, "ueCm": [x, y, z], "weight": weight,
            "photoPx": [399.5 + 400*y/x, 299.5 - 400*z/x]}


@unittest.skipUnless(HAS_NUMPY and HAS_SCIPY, "Optional reference-camera fitting needs NumPy and SciPy")
class ReferenceCameraFitTests(unittest.TestCase):
    def setUp(self):
        self.points = [photographed_point(str(i), 400, y, z)
                       for i, (y, z) in enumerate([(-80, 100), (70, 90), (-90, -40), (100, -60)])]
        self.camera = {"location": {"x": 12, "y": 3, "z": -4},
                       "rotation": {"yaw": 1, "pitch": 1, "roll": 0}, "fOV": 93}
        self.data = {"imageSize": [800, 600], "camera": self.camera, "points": self.points}

    def test_frontal_wall_cannot_determine_forward_distance_and_fov(self):
        self.points.append(photographed_point("held out", 200, 50, 30, weight=0))
        # A different distance and focal length reproduce every point on the wall exactly.
        self.camera.update(location={"x": 100, "y": 0, "z": 0}, rotation={"yaw": 0, "pitch": 0},
                           fOV=math.degrees(2 * math.atan(400 / 300)))
        self.assertLess(analyze(self.data, evaluate_only=True)["weightedRmsPx"], 1e-8)
        with self.assertRaises(ValueError):
            analyze(self.data, evaluate_only=False)

    def test_nearby_anchor_resolves_depth_and_preserves_holdout_error(self):
        self.points.append(photographed_point("near", 200, 50, 30))
        held_out = photographed_point("held out", 250, -35, 40, weight=0)
        held_out["photoPx"][0] += 8
        held_out["photoPx"][1] -= 6
        self.points.append(held_out)
        result = analyze(self.data, evaluate_only=False)
        self.assertLess(result["weightedRmsPx"], 1e-6)
        self.assertAlmostEqual(result["heldOutRmsPx"], 10, places=5)
        self.assertAlmostEqual(result["camera"]["fOV"], 90, places=5)
        for coordinate in result["camera"]["location"].values():
            self.assertAlmostEqual(coordinate, 0, places=5)


if __name__ == "__main__":
    unittest.main()
