"""Generic numeric geometry; no Blender, submission programs or Judge calls."""

import unittest

import numpy as np

from tower_geometry import tower_outline
from tower_levels import tower_levels


def box(low, high):
    corners = np.array([[east, north, up] for east in (low[0], high[0])
                        for north in (low[1], high[1]) for up in (low[2], high[2])], dtype=float)
    quads = [(0, 2, 6, 4), (1, 5, 7, 3), (0, 4, 5, 1),
             (2, 3, 7, 6), (0, 1, 3, 2), (4, 6, 7, 5)]
    return corners[np.array([(face[0], face[1], face[2]) for face in quads] +
                            [(face[0], face[2], face[3]) for face in quads])]


def shell(width=18000, depth=9000, top=40000):
    return np.concatenate([box([0, 0, 0], [width, 200, top]),
                           box([0, depth - 200, 0], [width, depth, top]),
                           box([0, 0, 0], [200, depth, top]),
                           box([width - 200, 0, 0], [width, depth, top])])


def mesh(triangles):
    return triangles.reshape(-1, 3), np.arange(triangles.size // 3).reshape(-1, 3)


def distractors():
    ramp = box([-18000, 0, 0], [0, 2600, 350])
    ramp[:, :, 2] += 37000 + ramp[:, :, 0] * 0.6
    return np.concatenate([ramp, box([-18000, 0, 0], [-17600, 400, 28000]),
                           box([-11000, 0, 0], [-10600, 400, 32000]),
                           box([-9000, 22000, 0], [-5000, 26000, 66000])])


def area(hull):
    local = hull - hull[0]
    return abs(np.sum(local[:, 0] * np.roll(local[:, 1], -1) -
                      local[:, 1] * np.roll(local[:, 0], -1))) / 2


class TowerGeometry(unittest.TestCase):
    def test_other_high_geometry_and_placement(self):
        tower = shell()
        model = np.concatenate([tower, distractors()])
        for degrees in (0, 17, 90, 143):
            angle = np.deg2rad(degrees)
            rotation = np.array([[np.cos(angle), -np.sin(angle)], [np.sin(angle), np.cos(angle)]])
            moved = model.copy()
            moved[:, :, :2] = moved[:, :, :2] @ rotation.T + [317125, -284350]
            outline = tower_outline(moved)
            restored = (outline - [317125, -284350]) @ rotation
            np.testing.assert_allclose(restored.min(axis=0), [0, 0], atol=400)
            np.testing.assert_allclose(restored.max(axis=0), [18000, 9000], atol=400)
            self.assertAlmostEqual(area(outline) / area(tower_outline(tower)), 1, delta=0.03)

    def test_representation_and_disconnected_panels(self):
        tower = shell()
        centers = tower.mean(axis=1)
        split = np.concatenate([np.stack((tower[:, side], tower[:, (side + 1) % 3], centers), axis=1)
                                for side in range(3)])
        model = np.concatenate([split[::-1, ::-1], distractors()])
        np.testing.assert_allclose(tower_outline(model), tower_outline(tower), atol=1)
        detached = tower.copy()
        detached[24:36, :, 0] += 50
        detached[36:, :, 0] -= 50
        np.testing.assert_allclose(tower_outline(detached).min(axis=0), [0, 0], atol=50)
        np.testing.assert_allclose(tower_outline(detached).max(axis=0), [18000, 9000], atol=50)

    def test_stepped_envelope_and_separate_high_deck(self):
        annex = shell(width=3000, depth=4000) + [18050, 5000, 0]
        tower = np.concatenate([shell(), annex])
        model = np.concatenate([tower, box([-35000, 15000, 28000], [-5000, 25000, 28300]),
                                box([-20000, -15000, 0], [-12000, -7000, 60000])])
        outline = tower_outline(model)
        np.testing.assert_allclose(outline.min(axis=0), [0, 0], atol=1)
        np.testing.assert_allclose(outline.max(axis=0), [21050, 9000], atol=1)
        self.assertGreater(area(outline), area(tower_outline(shell())))

    def test_absent_and_wrong_geometry(self):
        for model in (np.empty((0, 3, 3)), distractors(), box([0, 0, 35000], [18000, 9000, 35300])):
            self.assertEqual(len(tower_outline(model)), 0)
            self.assertFalse(tower_levels(*mesh(model))['passed'])
        for top in (33000, 48000, 65000):
            model = np.concatenate([shell(top=top), distractors()])
            np.testing.assert_allclose(tower_outline(model), tower_outline(shell()))
        for width in (14000, 24000, 31000):
            self.assertAlmostEqual(np.ptp(tower_outline(shell(width=width))[:, 0]), width)

    def test_floor_coverage_and_partial_failures(self):
        tower = shell()
        self.assertGreater(area(tower_outline(tower)), 100_000_000)
        self.assertFalse(tower_levels(*mesh(tower))['passed'])
        for fraction, levels, expected in [(0.6, [20000, 24000], True),
                                            (0.21, [20000, 24000], True),
                                            (0.19, [20000, 24000], False),
                                            (0.6, [20000], False),
                                            (0.6, [36000, 38000], False)]:
            plates = [box([0, 0, level - 200], [18000 * fraction, 9000, level]) for level in levels]
            model = np.concatenate([tower, *plates, distractors()])
            self.assertEqual(tower_levels(*mesh(model))['passed'], expected, (fraction, levels))


if __name__ == '__main__':
    unittest.main()
