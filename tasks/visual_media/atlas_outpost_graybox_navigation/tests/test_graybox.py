"""Offline regression cases. Run with python -m unittest discover -s tests."""

import itertools
import unittest
from collections import defaultdict
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np

import atlas_scorer as sc
from project_descriptor import validate_project


def box(low, high):
    corners = np.array(list(itertools.product(*zip(low, high))), dtype=float)
    return corners[[[0, 1, 3], [0, 3, 2], [4, 5, 7], [4, 7, 6],
                    [0, 1, 5], [0, 5, 4], [2, 3, 7], [2, 7, 6],
                    [0, 2, 6], [0, 6, 4], [1, 3, 7], [1, 7, 5]]]


class GeometryTests(unittest.TestCase):
    def test_end_and_pitch_rounding(self):
        for offset in (-0.101, -0.100, 0.100, 0.101):
            points = np.array([[24, 0, 0], [25 + offset, 0, 0], [27, 0, 0], [28, 0, 0]],
                              dtype=np.float32).astype(float)
            chain = sc._chain(points[0], points[-1], points[1:-1])
            self.assertEqual(chain is not None, abs(offset) <= 0.1)

    def test_separation_and_shared_floor(self):
        for separation in (1.5, 1.5 - 2e-6, 1.499):
            centres = np.array([[0., 0, 0], [separation / 2, 0, np.sqrt(4 - (separation/2)**2)],
                                [separation, 0, 0]])
            nodes = []
            for name, point in [('ANCHOR_A', centres[0] - [1, 0, 0]),
                                ('ANCHOR_B', centres[-1] + [1, 0, 0])]:
                world = np.eye(4)
                world[:3, 3] = point
                nodes.append(dict(name=name, world=world, mesh=None, triangles=np.empty((0, 3, 3))))
            for index, point in enumerate(centres):
                tile = box([-.9, -.12, -.9], [.9, .12, .9]) + point
                nodes.append(dict(name=f'TILE_lane__B__A__{index}', world=np.eye(4), mesh=0, triangles=tile))
            with patch.object(sc, 'Gltf') as reader:
                reader.return_value.nodes = nodes
                reader.return_value.world_triangles.side_effect = lambda node: node['triangles']
                checks = sc.measure_gltf(None, None)['checks']
            self.assertEqual(checks['strips_are_chains'], separation > 1.499)
            self.assertTrue(checks['passages_clear'])

    def test_shortest_roof_with_landing(self):
        graph, paths, anchors = defaultdict(list), {}, {}

        def link(start, end, heights):
            points = np.column_stack((np.arange(len(heights)) * 1.5, heights, np.zeros(len(heights))))
            anchors[start], anchors[end] = points[0], points[-1]
            paths[start, end], paths[end, start] = points, points[::-1]
            graph[start].append((end, len(heights) - 2))
            graph[end].append((start, len(heights) - 2))

        insert, switch, checkpoint, lift = sc.ROUTES['roof_reroute']
        link(insert, switch, [4, 4, 4])
        link(switch, checkpoint, [4, 4, 4])
        link(checkpoint, 'Landing', [4, 3.5, 3, 2.5, 2])
        link('Landing', lift, [2, 2, 1, .5, 0])
        link(checkpoint, lift, [4, 4, 4, 4, 0, 0, 0, 0])
        self.assertTrue(sc.roof_profile(anchors, graph, paths)[0])
        paths[switch, checkpoint][1, 1] = 3.3
        self.assertFalse(sc.roof_profile(anchors, graph, paths)[0])
        paths[switch, checkpoint][1, 1] = 4
        paths['Landing', lift][1, 1] = 2.8
        self.assertFalse(sc.roof_profile(anchors, graph, paths)[0])
        for points in paths.values():
            points[:, 1] = 0
        self.assertFalse(sc.roof_profile(anchors, graph, paths)[0])

    def test_obstruction(self):
        start, end = np.zeros(3), np.array([2., 0, 0])
        side = box([.8, 0, -.95], [1, 1.3, -.1])
        across = box([.8, 0, -.1], [1, 1.3, 1])

        def clear(mesh):
            return sc.passage(start, end, 1.8, mesh, ['wall'] * len(mesh))[0] >= sc.PASSAGE_WIDTH

        self.assertTrue(clear(side))
        self.assertFalse(clear(np.concatenate((side, across))))
        self.assertFalse(clear(box([.123, 0, -2], [.124, .55, 2])))
        self.assertTrue(clear(box([0, -.2, -2], [2, .15, 2])))

    def test_cover(self):
        lanes = [(np.zeros(3), np.array([2., 0, 0]), 1.8)]
        side = box([.4, 0, 1.1], [1.2, 1, 2.1])
        self.assertTrue(sc.cover_placement(side, lanes)[0])
        self.assertFalse(sc.cover_placement(side, [])[0])
        for bad in (side + [0, 0, 1.4], side + [0, 2, 0], side * .1):
            self.assertFalse(sc.cover_placement(bad, lanes)[0])

    def test_surface(self):
        corners = np.array([[0, 0, 0], [2, 1, 0], [2, 1, 2], [0, 0, 2]])
        first = corners[[[0, 1, 2], [0, 2, 3]]] + [9, 3, 0]
        other = (corners + [9, 3, 0])[[[0, 1, 3], [1, 2, 3]]]
        self.assertTrue(sc.same_surface(first, other, .01))
        self.assertFalse(sc.same_surface(first, other[:1], .01))
        other[:, :, 1] = 7 - other[:, :, 1]
        self.assertFalse(sc.same_surface(first, other, .01))

    def test_source_eye_ray(self):
        rows = {'ANCHOR_EntryWest': {'origin': [0, 0, 0]}, 'ANCHOR_VaultTerminal': {'origin': [3, 0, 0]}}
        for top in (1.603, 1.597):
            rows['BLOCKER_wall'] = {'triangles': box([1, 0, -1], [2, top, 1])}
            self.assertEqual(sc.source_sightlines(rows)['sniper_west_to_vault'], top > 1.6)

    def test_stale_shape(self):
        transform = np.diag([1., 1.5, .5])
        origin = np.array([4., .5, 7.])
        local = box([-1, -1, -1], [1, 1, 1])
        baked = box([-1, -1.5, -.5], [1, 1.5, .5]) + origin
        self.assertTrue(sc.same_surface(local @ transform + origin, baked[::-1], .01))
        transform[1, 1] = .5
        self.assertFalse(sc.same_surface(local @ transform + origin, baked, .01))


class HandoffTests(unittest.TestCase):
    def setUp(self):
        self.geometry = {'route_lengths_m': dict(sc.ROUTE_TARGETS),
                         'cover_counts': dict(sc.COVER_BUDGETS), 'zone_tiles': dict(sc.ZONE_BUDGETS)}
        self.core = ('## west_infiltration\n- route_length_m (2 m per tile): 48.05 m\n'
                     '## roof_reroute\n| `route_length_m` | **54** |\n'
                     '## escort_egress\nroute_length_m: 44\n')

    def failed(self, text):
        checks, _ = sc.check_handoff(text, self.geometry)
        return {key for key, ok in checks.items() if not ok}

    def test_required_lengths(self):
        self.assertFalse(self.failed(self.core))
        for key in ('**route_length_m:**', '_route_length_m_'):
            self.assertFalse(self.failed(self.core.replace('`route_length_m`', key)))
        self.assertEqual(self.failed(''), {'handoff_' + route for route in sc.ROUTES})
        for replacement in ('', '| note 54', '48', '54.051'):
            self.assertEqual(self.failed(self.core.replace('**54**', replacement)), {'handoff_roof_reroute'})
        self.geometry['route_lengths_m']['west_infiltration'] = None
        self.assertEqual(self.failed(self.core), {'handoff_west_infiltration'})

    def test_optional_counts(self):
        self.assertFalse(self.failed(self.core + '- relay_cover_count:\n| atrium_cover_count | |\n'))
        text = (self.core + '- relay_cover_count: **4**. Flanking cover.\n'
                '| `service_tunnel_tile_count` (2 m per tile) | 8 |\n'
                'atrium_cover_count: 6.0\nextraction_cover_count: 3\n')
        self.assertFalse(self.failed(text))
        self.assertEqual(self.failed(text + '| **relay_cover_count:** | 3 |'), {'handoff_relay_cover_count'})
        for key in ('relay_cover_count', 'service_tunnel_tile_count', 'atrium_cover_count',
                    'extraction_cover_count'):
            self.assertEqual(self.failed(text + f'{key}: 1\n'), {'handoff_' + key})
        for bad in ('6.5', 'unknown'):
            self.assertEqual(self.failed(text.replace('6.0', bad)), {'handoff_atrium_cover_count'})

    def test_counts_follow_geometry_not_budgets(self):
        self.geometry['cover_counts']['relay_bay'] = 3
        self.geometry['zone_tiles']['service_tunnel'] = 7
        self.geometry['tile_labels'] = {'service_tunnel': 8}
        text = self.core + 'relay_cover_count: 4\nservice_tunnel_tile_count: 8\n'
        checks, report = sc.check_handoff(text, self.geometry)
        self.assertFalse(checks['handoff_relay_cover_count'])
        self.assertFalse(checks['handoff_service_tunnel_tile_count'])
        self.assertEqual(report['handoff_counts']['service_tunnel_tile_count'], {'measured': 7, 'stated': [8]})
        self.assertFalse(self.failed(self.core + 'relay_cover_count: 3\nservice_tunnel_tile_count: 7\n'))


class ProjectTests(unittest.TestCase):
    def valid(self, text):
        return validate_project(Mock(read_text=lambda **kwargs: text))[0]

    def test_inert_settings(self):
        starter = Path(__file__).resolve().parents[1] / 'environment/overrides/input/project.godot'
        self.assertTrue(validate_project(starter)[0])
        self.assertTrue(self.valid('config_version=5\n[application]\nconfig/name="Hall; [A]"\n'
                                   '[input]\nmove={\n"deadzone":0.5,\n'
                                   '"events":[Object(InputEventKey,"keycode":97)]\n}'))

    def test_broken_descriptor(self):
        for suffix in ('[application', 'x="cut', 'x=', 'x=PackedStringArray("4.6"', 'x=bad',
                       'x=Color(1,2)', 'x=[1 2]', '[application]\nconfig/features=PackedStringArray("5.0")'):
            self.assertFalse(self.valid('config_version=5\n' + suffix))
        for text in ('', 'config_version=6', 'config_version="5"'):
            self.assertFalse(self.valid(text))
