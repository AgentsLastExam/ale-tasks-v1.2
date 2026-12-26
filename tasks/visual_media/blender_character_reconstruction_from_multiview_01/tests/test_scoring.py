"""Offline regressions on world-space surfaces and simulated Blender probe results."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

import scoring
import verify


FRONT = {"camera_type": "ORTHO", "camera_rotation_euler": [np.pi / 2, 0, 0],
         "camera_position": [0, -40, 5], "clip_range": [.01, 160],
         "orthographic_scale": 11, "view_name": "front"}
VIEWS = {"render_resolution": [440, 440], "per_view_cameras": [FRONT]}


def rectangles(bounds):
    vertices, faces = [], []
    for left, right, bottom, top in bounds:
        start = len(vertices)
        vertices.extend([[left, 0, bottom], [right, 0, bottom], [right, 0, top], [left, 0, top]])
        faces.extend([[start, start + 1, start + 2], [start, start + 2, start + 3]])
    return np.asarray(vertices, dtype=float), np.asarray(faces)


def distances(points, bounds):
    return np.min([np.linalg.norm(points - np.clip(points, [left, 0, bottom], [right, 0, top]), axis=1)
                   for left, right, bottom, top in bounds], axis=0)


class SilhouetteTests(unittest.TestCase):
    def test_enclosed_gap(self):
        frame = [(-2, 2, 5, 7), (-2, -1, 0, 5), (1, 2, 0, 5)]
        closed = rectangles(frame + [(-1, 1, 0, .3)])
        opened = rectangles(frame + [(-1, -.05, 0, .3), (.05, 1, 0, .3)])
        filled = rectangles(frame + [(-1, 1, 0, 5)])
        self.assertEqual(scoring.silhouette_scores(closed, closed, VIEWS)["front"], 1)
        self.assertGreater(scoring.silhouette_scores(opened, closed, VIEWS)["front"], .995)
        self.assertLess(scoring.silhouette_scores(filled, closed, VIEWS)["front"], .7)

    def test_camera_clip_and_winding(self):
        vertices, faces = rectangles([(0, 8, 5, 8)])
        mask = scoring.silhouette(vertices, faces, FRONT, [110, 110])
        self.assertTrue(mask[30, -1])
        self.assertFalse(mask[30, 40])
        self.assertFalse(mask[70, 70])
        np.testing.assert_array_equal(mask, scoring.silhouette(vertices, faces[:, ::-1], FRONT, [110, 110]))
        for depth in (-41, 121):
            self.assertFalse(scoring.silhouette(vertices + [0, depth, 0], faces, FRONT, [110, 110]).any())
        vertices[:, 1] = vertices[:, 0] - 42
        clipped = scoring.silhouette(vertices, faces, FRONT, [110, 110])
        self.assertTrue(clipped[30, 95])
        self.assertFalse(clipped[30, 60])


class CoverageTests(unittest.TestCase):
    def test_small_local_refinement_and_global_limit(self):
        points = np.arange(3000).reshape(1000, 3) / 300
        offsets = np.zeros(1000)
        offsets[:100] = .15
        self.assertEqual(scoring.companion_coverage(points, offsets), (.9, 1))
        offsets[100] = .15
        self.assertLess(scoring.companion_coverage(points, offsets)[0], scoring.COVERAGE_MIN)
        offsets[:50] = np.inf
        self.assertEqual(scoring.companion_coverage(points, offsets)[1], .5)
        offsets[50] = np.inf
        self.assertLess(scoring.companion_coverage(points, offsets)[1], scoring.LOCAL_MIN)

    def test_both_gates_with_unchanged_extrema(self):
        body = [(-2, 2, 4, 10), (-1, -.5, 0, 4), (.5, 1, 0, 4)]
        split = [(-2, 0, 4, 10), (0, 2, 4, 10)] + body[1:]
        helper = [(15, 20, 0, 1)]
        for missing in (None, "blend", "glb"):
            with self.subTest(missing=missing), TemporaryDirectory() as folder:
                root = Path(folder)
                for name in verify.FILES.values():
                    (root / name).write_text("placeholder")
                (root / "validation_views.json").write_text(json.dumps(VIEWS))
                guide = {"allowed_bounding_box_ranges": {"min_scale_factor": .95, "max_scale_factor": 1.05}}
                (root / "scale_orientation_guide.json").write_text(json.dumps(guide))

                def probe(kind, source, *, query=None, name=None, **kwargs):
                    out = root / (name or kind)
                    out.mkdir()
                    bounds = body if kind == "obj" else split
                    if kind == missing:
                        bounds = bounds[:-1]
                    if kind == "blend":
                        bounds = bounds + helper
                    vertices, triangles = rectangles(bounds)
                    np.savez(out / "geometry.npz", vertices=vertices, triangles=triangles)
                    if query is not None:
                        np.save(out / "query_distance.npy", distances(query, bounds))
                    return {"loaded": True, "objects": len(bounds), "triangles": len(triangles)}, out

                geometry = dict(score=1, fscore=1, size=1, fscore_unscaled=1, fscore_rotated=1,
                                precision=1, recall=1, faces_back=False)
                with patch.multiple(verify, SUBMISSION=root, ASSETS=root), patch.object(verify, "Probe") as stub, \
                     patch.object(scoring, "geometry_score", return_value=geometry), \
                     patch.object(scoring, "bbox_score", return_value={"score": 1}):
                    stub.return_value.run.side_effect = probe
                    result = verify.verify()
                self.assertEqual(result["glb_bbox_offset"], 0)
                if missing:
                    self.assertGreater(result[f"{missing}_coverage"], .9)
                    self.assertEqual(result[f"{missing}_local_coverage_min"], 0)
                    self.assertEqual(result["reward"], 0)
                    self.assertIn(verify.FILES[missing], result["failure"])
                else:
                    self.assertEqual(result["glb_local_coverage_min"], 1)
                    self.assertEqual(result["blend_local_coverage_min"], 1)
                    self.assertEqual(result["reward"], 1)


if __name__ == "__main__":
    unittest.main()
