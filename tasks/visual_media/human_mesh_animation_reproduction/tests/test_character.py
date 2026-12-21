"""Local regression checks. Set TEST_BLENDER to exercise the probe on original toy geometry."""

import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest

import numpy as np


HERE = Path(__file__).resolve().parent
VERTICES = np.array([[0, 0, 0], [0, 1, 0], [1, 1, 0], [1, 0, 0], [2, 1, 0], [2, 0, 0],
                     [0, 0, 1], [0, 1, 1], [1, 1, 1], [1, 0, 1]], float)
QUADS = np.array([[0, 1, 2, 3], [3, 2, 4, 5], [6, 7, 8, 9]])
LIMITS = np.ones(len(VERTICES), int)


def make_probe():
    import bpy

    output, kind = sys.argv[-2:]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = 30
    bpy.ops.object.armature_add()
    rig = bpy.context.object
    bone = rig.pose.bones[0]
    control = bpy.data.objects.new('control', None)
    scene.collection.objects.link(control)
    constraint = bone.constraints.new('COPY_LOCATION')
    constraint.target = control
    for frame, offset in [(101, 0), (130, 0.5), (160, 0)]:
        control.location.z = offset
        control.keyframe_insert('location', frame=frame)
    anim = control.animation_data
    action = anim.action
    anim.action = None
    anim.nla_tracks.new().strips.new('retimed', 1, action)
    if kind == 'unrelated':
        constraint.mute = True
        bone.driver_add('location', 1).driver.expression = 'frame * 0.01'
    mesh = bpy.data.meshes.new('panels')
    mesh.from_pydata(VERTICES.tolist(), [], QUADS.tolist())
    obj = bpy.data.objects.new('panels', mesh)
    scene.collection.objects.link(obj)
    obj.shape_key_add(name='Basis')
    key = obj.shape_key_add(name='Correction')
    key.data[0].co.z += 0.1
    for frame, value in [(1, 0), (30, 1), (60, 0)]:
        key.value = value
        key.keyframe_insert('value', frame=frame)
    weights = obj.vertex_groups.new(name=bone.name)
    weights.add([6, 7] if kind == 'accessory' else [4, 5], 1.0, 'REPLACE')
    modifier = obj.modifiers.new('bind', 'ARMATURE')
    modifier.object = rig
    if kind == 'rigid':
        constraint.mute = True
        obj.parent = rig
        key.mute = True
        bone.location.y = .3
        for frame, angle in [(1, 0), (30, 1), (60, 0)]:
            rig.rotation_euler.x = angle
            rig.keyframe_insert('rotation_euler', frame=frame)
    if kind == 'ineffective':
        weights.name = 'unused'
    if kind == 'render':
        modifier.show_viewport = False
        sub = obj.modifiers.new('detail', 'SUBSURF')
        sub.levels, sub.render_levels = 0, 1
    if kind == 'triangulate':
        obj.modifiers.new('diagonals', 'TRIANGULATE').quad_method = 'SHORTEST_DIAGONAL'
    bpy.ops.mesh.primitive_plane_add(location=(10, 10, 10))
    if kind == 'linked':
        library = str(Path(output) / 'library.blend')
        bpy.data.libraries.write(library, {bpy.context.object.data})
        with bpy.data.libraries.load(library, link=True) as (available, linked):
            linked.meshes = available.meshes
        bpy.context.object.data = linked.meshes[0]
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    for frame in range(1, 61):
        scene.frame_set(frame)
        bpy.ops.wm.obj_export(filepath=str(Path(output) / f'frame_{frame:04d}.obj'),
                              export_selected_objects=True, export_materials=False,
                              forward_axis='Y', up_axis='Z', export_triangulated_mesh=True,
                              export_eval_mode='DAG_EVAL_RENDER' if kind == 'render' else 'DAG_EVAL_VIEWPORT')
    saved = str(Path(output) / 'final.blend')
    if kind == 'retimed':
        obj.hide_viewport = True
    bpy.ops.wm.save_as_mainfile(filepath=saved)
    bpy.ops.wm.open_mainfile(filepath=saved, use_scripts=False)
    runpy.run_path(str(HERE / 'scene_probe.py'), run_name='__main__')


class CharacterTests(unittest.TestCase):
    def test_reordering_and_seams(self):
        import character

        mapping = np.array([3, 0, 9, 1, 6, 2, 4, 8, 7, 5, 2])
        reordered = np.argsort(mapping[:10])[QUADS]
        reordered[1, 1] = 10
        faces = character.triangles(np.roll(reordered, 1, axis=1))[::-1]
        limits = LIMITS.copy()
        limits[2] = 2
        pristine = VERTICES, QUADS, limits
        np.testing.assert_array_equal(character.bind_map(pristine, VERTICES[mapping], reordered, [np.eye(3)]),
                                      mapping)
        posed = VERTICES, QUADS, np.zeros(10, int)
        self.assertTrue(character.export_matches(posed, np.arange(10), limits, VERTICES[mapping], faces, .002))
        self.assertFalse(character.export_matches(posed, np.arange(10), LIMITS, VERTICES[mapping], faces, .002))

    def test_disconnected_identical_surface(self):
        import character

        faces = character.triangles(QUADS)
        loose = np.arange(faces.size).reshape(-1, 3)
        points = VERTICES[faces.ravel()]
        self.assertFalse(character.export_matches((VERTICES, QUADS, None), np.arange(10), LIMITS,
                                                  points, loose, .002))
        self.assertIsNone(character.bind_map((VERTICES, QUADS, LIMITS), points,
                                             loose[:, [0, 1, 2, 2]], [np.eye(3)]))
        faces[-1] = faces[2]
        self.assertFalse(character.tiled(QUADS, faces))

    def test_rigid_and_tiny_motion(self):
        import character

        start = (VERTICES, VERTICES)
        rigid = np.roll(VERTICES, 1, axis=1) + 1
        self.assertFalse(character.deformation([start, (rigid, VERTICES)])['ok'])
        bent = VERTICES.copy()
        bent[0, 2] += .002
        self.assertTrue(character.deformation([start, (bent, VERTICES)])['ok'])

    def test_root_rotation_with_posed_start(self):
        import character

        rest = VERTICES[:6]
        bent = rest.copy()
        bent[0, 2] = .7
        start = bent, rest
        rotated = np.roll(bent, 1, axis=1) + 1
        off = np.roll(rest, 1, axis=1) + 1
        rigid = character.deformation([start, (rotated, off)])
        self.assertFalse(rigid['ok'])
        self.assertAlmostEqual(rigid['modifier_change_rms_m'], 0)
        self.assertFalse(character.deformation([start, (bent, bent)])['ok'])
        rotated[4, 0] += .1
        self.assertTrue(character.deformation([start, (rotated, off)])['ok'])

    def test_correspondence_and_continuity_diagnostics(self):
        import character

        target = np.repeat(VERTICES[None, :6], 3, axis=0)
        same = character.motion_diagnostics(target, target)
        self.assertEqual(same['mean_corresponding_body_error_m'], 0)
        self.assertEqual(same['mean_body_step_vector_error_m'], 0)
        changed = target.copy()
        changed[-1, [0, 1]] = target[-1, [1, 0]]
        result = character.motion_diagnostics(changed, target)
        self.assertAlmostEqual(result['mean_corresponding_body_error_m'], 2 / 18)
        self.assertAlmostEqual(result['mean_body_step_vector_error_m'], 2 / 12)
        self.assertEqual(result['step_from_frame'], 2)
        self.assertEqual(result['max_body_step_m'], 1)
        self.assertEqual(result['reference_max_step_at_same_transition_m'], 0)

    @unittest.skipUnless(os.environ.get('TEST_BLENDER'), 'TEST_BLENDER not set')
    def test_blender(self):
        import meshscore
        import verify

        for kind in ('retimed', 'ineffective', 'accessory', 'unrelated', 'render', 'linked', 'triangulate', 'rigid'):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as directory:
                path = Path(directory)
                proc = subprocess.run([os.environ['TEST_BLENDER'], '--background', '--factory-startup',
                                       '--disable-autoexec', '-t', '2', '--python-exit-code', '1',
                                       '--python', str(Path(__file__).resolve()), '--', directory, kind],
                                      env={'HOME': directory, 'TMPDIR': directory, 'PATH': '/usr/bin:/bin'},
                                      capture_output=True, text=True, timeout=180)
                self.assertEqual(proc.returncode, 0, proc.stderr[-1500:] + proc.stdout[-300:])
                scene = json.loads((path / 'scene.json').read_text())
                self.assertEqual(scene['keyframes_in_1_60'], [] if kind == 'unrelated' else [1, 30, 60])
                self.assertEqual(scene['linked_libraries'], int(kind == 'linked'))
                frames = [meshscore.read_obj(path / verify.frame_name(frame)) for frame in meshscore.FRAMES]
                probe = verify.ProbeFrames(path)
                pristine = VERTICES, QUADS, LIMITS
                result = verify.character_check(scene, probe, frames, np.eye(3), pristine, None)
                self.assertTrue(result['complete'], result)
                self.assertEqual(result['effective_rig'], kind not in ('ineffective', 'accessory', 'unrelated', 'rigid'), result)
                if kind == 'rigid':
                    effect = result['modes']['viewport']['deformation']
                    self.assertLess(effect['modifier_change_rms_m'], effect['minimum_m'])
                if kind == 'render':
                    self.assertEqual(result['mode'], 'render')
                if kind == 'retimed':
                    points, faces = frames[22]
                    frames[22] = points, faces[np.all(faces < 6, axis=1)]
                    self.assertFalse(verify.character_check(scene, probe, frames, np.eye(3),
                                                            pristine, None)['complete'])


if __name__ == '__main__':
    if '--' in sys.argv:
        make_probe()
    else:
        unittest.main()
