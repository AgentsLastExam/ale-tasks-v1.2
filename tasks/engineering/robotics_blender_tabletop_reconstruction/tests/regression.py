"""Offline component regressions. Optionally pass the task asset root as TASK_FIXTURES."""

import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import numpy as np
from PIL import Image

import scoring

with patch.dict(sys.modules, {name: Mock() for name in
                              ('bpy', 'mathutils', 'mathutils.bvhtree', 'orbit_verify')}):
    import blender_probe
    import verify


FIXTURES = Path(os.environ.get('TASK_FIXTURES', Path(__file__).resolve().parents[1]))
INPUT = FIXTURES / 'tests/assets/input'
TABLE = np.array([[-.4, -.6, .42], [.4, .6, .42]])


def camera(width=2.2):
    matrix = np.eye(4)
    matrix[2, 3] = 2
    return dict(type='ORTHO', ortho_scale=width, resolution=[1920, 1080, 100], pixel_aspect=[1, 1],
                clip=[.1, 100], matrix=matrix, projection=np.diag([2/width, 32/(9*width), 1, 1]))


def encoded(writer, *args, **kwargs):
    buffer = io.BytesIO()
    writer(buffer, *args, **kwargs)
    return buffer.getvalue()


class Ports(list):
    def get(self, name):
        return next((port for port in self if port.name == name), None)

    def __getitem__(self, index):
        return self.get(index) if isinstance(index, str) else super().__getitem__(index)


def port(name, upstream=None):
    links = [Mock(is_valid=True, is_muted=False, from_socket=upstream)] if upstream else []
    socket = Mock(is_output=False, enabled=True, identifier=name, links=links, is_linked=bool(links))
    socket.name = name
    return socket


def output(kind, *inputs, name='Color', shader=False, **attributes):
    node = Mock(type=kind, inputs=Ports(inputs), mute=False, **attributes)
    socket = Mock(node=node, is_output=True, type='SHADER' if shader else 'RGBA', identifier=name)
    socket.name = name
    return socket


class ComponentTests(unittest.TestCase):
    def test_faces(self):
        square = np.array([[0., 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]])
        faces = np.array([[0, 1, 2], [0, 2, 3]])
        parts = {'table': (square, faces), 'can': (square * .05 + .5, faces)}
        vertices = np.concatenate([square, parts['can'][0], square[:1]])
        alternate = [[8, 1, 3], [1, 2, 3]]
        for prop_faces, valid in [([[4, 5, 6], [4, 6, 7]], True), ([], False),
                                  ([[4, 1, 6], [4, 2, 7]], False),
                                  ([[4, 5, 6], [4, 6, 7], [0, 4, 2]], False)]:
            scores = scoring.export_surfaces(parts, vertices, np.array(alternate + prop_faces), .002)
            self.assertEqual(all(min(item.values()) >= .95 for item in scores.values()), valid)
        partial = scoring.export_surfaces({'prop': parts['table']}, square, faces[:1], .002)
        self.assertLess(partial['prop']['covers_scene'], .55)

    def test_camera_depth(self):
        parts = {'table': TABLE, 'mug': np.array([[-.2, -.1, .42], [-.1, 0, .55]])}
        for width in (1.6, 2.2):
            saved = camera(width)
            self.assertTrue(verify.camera_check(saved)['ok'])
            self.assertTrue(scoring.workspace_view(saved, parts)['ok'])
            for clip in ([1.50, 20], [.1, 1.56]):
                self.assertFalse(scoring.workspace_view(dict(saved, clip=clip), parts)['ok'])
        self.assertFalse(scoring.workspace_view(camera(.12), parts)['ok'])

    def test_table_patch(self):
        saved = np.full((270, 480, 3), 160.)
        changed = saved.copy()
        changed[60:80, 210:240] = 100
        result = scoring.local_agreement(changed, saved, {'table': [.32, .01, .68, .99]})
        self.assertLess(result['regions']['table']['mean_de'], 2.5)
        self.assertFalse(result['ok'])

    def test_active_group_and_shader_paths(self):
        scan = output('TEX_IMAGE', port('Vector'), image='packed_scan')
        position = output('NEW_GEOMETRY', name='Position')
        projected = output('TEX_IMAGE', port('Vector', position), image='reference')
        factor = port('Fac', output('GROUP_INPUT', name='weight'))
        amount = port('weight')
        amount.default_value = .5
        group_in = output('GROUP_INPUT', name='used')
        mix = output('MIX_RGB', factor, port('A', group_in), port('B', projected), blend_type='MIX')
        group_out = Mock(type='GROUP_OUTPUT', is_active_output=True,
                         inputs=[port('Color', mix), port('Unused', projected)])
        group = output('GROUP', port('used', scan), port('unused', projected), amount,
                       node_tree=Mock(nodes=[group_out]))
        shader = output('BSDF_PRINCIPLED', port('Base Color', group), port('Roughness', projected),
                        shader=True)
        surface = port('Surface', shader)
        self.assertEqual(blender_probe.linked_images(surface),
                         {'packed_scan': {'implicit UV'}, 'reference': {'NEW_GEOMETRY:Position'}})
        amount.default_value = 0
        self.assertEqual(set(blender_probe.linked_images(surface)), {'packed_scan'})
        glossy = output('BSDF_GLOSSY', port('Color', projected), shader=True)
        weight = port('Weight')
        weight.default_value = .75
        combined = output('MIX_SHADER', weight, port('A', shader), port('B', glossy), shader=True)
        self.assertEqual(set(blender_probe.linked_images(combined)), {'packed_scan', 'reference'})

    def test_decoded_packed_pixels(self):
        samples = np.random.default_rng(4).random((256, 256, 4)).astype('float32')

        class Pixels:
            def __len__(self):
                return samples.size

            def foreach_get(self, target):
                target[:] = samples.ravel()

        grid = blender_probe.image_grid(Mock(size=(256, 256), pixels=Pixels(), packed_file=True))
        expected = samples.reshape(128, 2, 128, 2, 4).mean(axis=(1, 3))[..., :3]
        np.testing.assert_allclose(grid, expected, atol=1e-6)

    def test_pose_and_texture_gate(self):
        rng = np.random.default_rng(14)
        original = rng.normal(size=(800, 3)) * [.01, .02, .05]
        source = Mock(vertices=original, tree=scoring.cKDTree(original), low=original.min(0),
                      high=original.max(0))
        expected = scoring.rotation_z(45)
        origin = [.15, .2, .44]
        placed = original @ expected.T + origin
        backwards = scoring.fit_pose(source, original[::-1] @ scoring.rotation_z(225).T + origin)
        self.assertGreater(scoring.angle_difference(backwards['yaw_deg'], 45), 179)
        scan = rng.random((128, 128, 3))
        rgba = np.dstack([scan, np.ones(scan.shape[:2])])
        name = verify.PROPS[0]
        reference = {'sources.npz': encoded(np.savez, **{name: scan}),
                     'ref_albedo_1.npy': encoded(np.save, rgba)}
        mask = Image.new('RGB', (128, 128), tuple(scoring.MASK_COLOURS[1]))
        files = {'albedo_1.npy': encoded(np.save, rgba), 'mask_1.png': encoded(mask.save, 'PNG'),
                 'sources.npz': encoded(np.savez, own=scan ** 1.5, other=scan[::-1])}
        status = {'albedo_crops': {name: [0, 0, 128, 128]}, 'colour_sources': {name: [{'key': 'own'}]}}
        poses = {prop: {'pose': {'shape_ok': False}} for prop in verify.PROPS}
        blender = Mock()
        blender.run.return_value = ({'albedo_ref_done': True}, reference, None)
        with tempfile.TemporaryDirectory(dir='.') as folder:
            root = Path(folder)
            result = {}
            for points in (placed, placed[np.lexsort(placed.T)]):
                poses[name]['pose'] = scoring.fit_pose(source, points)
                self.assertTrue(verify.texture_checks(result, poses, status, files, blender, root)[name])
                spec = json.loads((root / 'albedo_spec.json').read_text())['props'][name]
                np.testing.assert_allclose(spec['rotation'], expected, atol=1e-10)
                np.testing.assert_allclose(spec['origin'], origin, atol=1e-10)
            status['colour_sources'][name].append({'key': 'other'})
            self.assertFalse(verify.texture_checks(result, poses, status, files, blender, root)[name])
            self.assertAlmostEqual(result['texture'][name]['fine'], 1)
            self.assertFalse(result['texture']['mug']['tested'])


@unittest.skipUnless(INPUT.is_dir(), 'requires staged assets')
class FixtureTests(unittest.TestCase):
    @staticmethod
    def folder(label):
        return next((FIXTURES / 'calibration' / label / 'assets/files').rglob('output'))

    def test_bottle_half_turn(self):
        source = scoring.SourceMesh(INPUT / 'meshes/006_mustard_bottle/textured.obj')
        for yaw in (45, 225):
            placed = source.vertices @ scoring.rotation_z(yaw).T + [.15, .20, .44]
            for points in (placed, placed[np.lexsort(placed.T)], placed[placed[:, 2].argsort()]):
                pose = scoring.fit_pose(source, points)
                self.assertTrue(pose['shape_ok'])
                np.testing.assert_allclose(pose['origin'], [.15, .20, .44], atol=1e-9)
                np.testing.assert_allclose(pose['rotation'], scoring.rotation_z(yaw), atol=1e-9)
                self.assertEqual(scoring.angle_difference(45, pose['yaw_deg']) <= verify.ANGLE_TOL, yaw == 45)

    def test_scan_and_projection(self):
        def grid(path):
            with Image.open(path) as image:
                return np.asarray(image.convert('RGB').resize((128, 128), Image.Resampling.BOX)) / 255

        projected = grid(INPUT / 'reference_render.png')
        for name, directory in verify.MESH_DIRS.items():
            scan = grid(INPUT / 'meshes' / directory / 'texture_map.png')
            small = grid(self.folder('texture-1024') / f'{name}_texture_1024.png')
            self.assertTrue(scoring.scan_source(small ** 1.75, scan)['ok'])
            self.assertFalse(scoring.scan_source(projected, scan)['ok'])
            self.assertFalse(scoring.scan_source(.5 * (projected + scan), scan)['ok'])

    def test_gate(self):
        rng = np.random.default_rng(11)
        for label in ('valid-runtime-missing', 'alt-floorplan-camera', 'alt-eevee-render', 'run_sol_r2'):
            folder = self.folder(label)
            parts = {name: scoring.read_obj(folder / f'{name}.obj')[0] for name in verify.PROPS}
            view = scoring.workspace_view(camera(1.6 if label == 'alt-floorplan-camera' else 2.2),
                                          dict(parts, table=TABLE))
            result = {'camera': {'workspace': view}}
            filename = '_final_reopen_render.png' if label == 'run_sol_r2' else 'verification_render.png'
            with Image.open(folder / filename) as image:
                small = np.asarray(image.convert('RGB').resize((960, 540), Image.Resampling.BOX))
            noisy = np.clip(small + rng.normal(0, 5, small.shape), 0, 255).astype('uint8')
            files = {'gate.png': encoded(Image.fromarray(noisy).save, 'PNG')}
            with patch.object(verify, 'OUTPUT', folder):
                self.assertTrue(verify.gate_check(result, {}, files, None), result['gate'])
            if label == 'valid-runtime-missing':
                for stale in ('position-off-3cm', 'missing-texture-props'):
                    with patch.object(verify, 'OUTPUT', self.folder(stale)):
                        self.assertFalse(verify.gate_check(result, {}, files, None))
                        self.assertLess(result['gate']['mean_de'], verify.GATE_MAX_DE)


if __name__ == '__main__':
    unittest.main()
