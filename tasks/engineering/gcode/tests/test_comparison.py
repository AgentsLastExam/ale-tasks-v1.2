"""Paired surface controls for the pinned variant; run with the geometry interpreter."""

import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np
import trimesh

STAGE = Path(__file__).resolve().parent
sys.path.insert(0, str(STAGE / "cam"))
from native_geometry import (
    binary_surface, compare_surfaces, comparison_stock, file_hash, grade_replay,
    region_mask, surface_distances,
)


class CornerChecks(unittest.TestCase):
    def test_corner_pair(self):
        assets = Path(os.environ.get("CAM_TEST_ASSETS", STAGE / "assets"))
        region = json.loads((assets / "machining-region.json").read_text())
        reference = assets / "reference_sim.stl"
        before = file_hash(reference)
        centers = np.array([[52.5750638, -52.6701, -5.922], [-52.5750638, 52.6701, -5.922]])
        self.assertFalse(region_mask(centers, region).any())
        self.assertTrue((surface_distances(reference, centers) > 1.69).all())
        with tempfile.TemporaryDirectory() as folder:
            clipped = comparison_stock(reference, region, Path(folder) / "cut.stl")
            vertices = binary_surface(clipped)["vertices"].reshape(-1, 3)
            self.assertLess(np.abs(vertices[:, 0] - vertices[:, 1]).max(), 105.24518)
            self.assertTrue((surface_distances(clipped, centers) < 0.00001).all())
            receipt = {
                "status": "native_replay_complete",
                "safety": {"status": "clear", "collision_free": True, "whole_path_checked": True,
                           "tool_events_checked": True, "motion_count": 1, "motions_sha256": "test"},
                "stock": {"output": str(clipped), "output_sha256": file_hash(clipped),
                          "motion_count": 1, "motions_sha256": "test"},
                "project": {"project_sha256": "test"}, "canonical": {"input_sha256": "test"},
            }
            cut = grade_replay(receipt, reference, region)
            self.assertEqual(cut["source_reference_sha256"], before)
            self.assertNotEqual(cut["reference_sha256"], before)
            omitted = compare_surfaces(reference, clipped, region)
            self.assertEqual(cut["geometry_score"], 1.0)
            self.assertEqual(omitted["regions"]["machining"]["score"], 1.0)
            for direction in ("coverage", "conformity"):
                self.assertLess(omitted["regions"]["remainder"][direction][0], 1.0)
                self.assertGreater(omitted["regions"]["remainder"]["mean_distance_mm"][direction], 0)
            self.assertLess(omitted["geometry_score"], cut["geometry_score"])
            print("Cut:", cut["regions"]["remainder"], "Omitted:", omitted["regions"]["remainder"])
            bounds = np.asarray(region["stock_bounds_mm"]).reshape(2, 3)
            blank = trimesh.creation.box(extents=bounds[1] - bounds[0])
            blank.apply_translation(bounds.mean(axis=0))
            uncut = Path(folder) / "blank.stl"
            blank.export(uncut)
            untouched = compare_surfaces(uncut, clipped, region, count=1000)
            self.assertEqual(untouched["regions"]["machining"]["candidate_samples"], 0)
            self.assertGreater(untouched["regions"]["remainder"]["score"], 0)
            self.assertEqual(untouched["geometry_score"], 0)
            print("Uncut stock:", untouched["regions"])
        self.assertEqual(file_hash(reference), before)


if __name__ == "__main__":
    unittest.main()
