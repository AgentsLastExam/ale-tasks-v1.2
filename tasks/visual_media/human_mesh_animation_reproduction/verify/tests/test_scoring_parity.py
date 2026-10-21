"""Compare the ALE wrapper with the frozen v1.1 entrypoint using tiny local OBJ files.

Set V11_SOURCE_REPO to the git repository containing the frozen commit. Blender
and Windows file access are simulated, not exercised by this test.
"""
import ast
import asyncio
import importlib.util
import logging
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

import numpy as np
from scipy.spatial import cKDTree

VERIFY_DIR = Path(__file__).resolve().parents[1]
v11_spec = importlib.util.spec_from_file_location('human_mesh_v11_eval', VERIFY_DIR / 'v11_eval.py')
v11_eval = importlib.util.module_from_spec(v11_spec)
with patch.dict(sys.modules, {'human_mesh_v11_eval': v11_eval}):
    v11_spec.loader.exec_module(v11_eval)

spec = importlib.util.spec_from_file_location('human_mesh_verify', VERIFY_DIR / 'verify.py')
wrapper = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, {
    'ale_verify': types.SimpleNamespace(CheckResult=object, Verification=object),
    'v11_eval': v11_eval,
}):
    spec.loader.exec_module(wrapper)

COMMIT = 'c53bb8d57a8cb456db207377a9901bcefb364ec1'
SOURCE = 'tasks/visual_media/human_mesh_animation_reproduction/main.py'


def frozen_entrypoint():
    repo = os.environ.get('V11_SOURCE_REPO')
    if not repo:
        raise unittest.SkipTest('set V11_SOURCE_REPO to the frozen source git repository')
    source = subprocess.check_output(['git', '-C', repo, 'show', f'{COMMIT}:{SOURCE}'], text=True)
    parsed = ast.parse(source)
    names = {node.name for node in ast.parse((VERIFY_DIR / 'v11_eval.py').read_text()).body
             if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    names |= {'evaluate', '_submission_layouts', '_remote_obj_count', '_remote_file_size', '_ps_quote'}
    selected = [node for node in parsed.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name in names]
    for node in selected:
        node.decorator_list = [] if node.name == 'evaluate' else node.decorator_list
    module = types.ModuleType('frozen_human_mesh')
    from dataclasses import dataclass
    import math
    module.__dict__.update(np=np, cKDTree=cKDTree, dataclass=dataclass, math=math,
                           logger=logging.getLogger('frozen_test'), FRAME_START=1, FRAME_END=2,
                           FRAME_COUNT=2, SURFACE_SAMPLE_COUNT_TARGET=64,
                           VERTEX_SAMPLE_FALLBACK_TARGET=64, CHAMFER_PAIRWISE_FALLBACK_TARGET=64)
    tree = ast.Module(body=[ast.ImportFrom(module='__future__', names=[ast.alias(name='annotations')], level=0), *selected], type_ignores=[])
    with patch.dict(sys.modules, {module.__name__: module}):
        exec(compile(ast.fix_missing_locations(tree), '<frozen v1.1>', 'exec'), module.__dict__)
    module._remote_child = lambda base, *parts: str(Path(base).joinpath(*parts))
    return module


class Session:
    def __init__(self):
        self.denied = None

    async def file_exists(self, path):
        return Path(path).is_file()

    async def directory_exists(self, path):
        return Path(path).is_dir()

    async def read_file(self, path):
        return Path(path).read_bytes()

    async def run_command(self, command, check=False):
        path = Path(command.split("$p = '", 1)[1].split("'", 1)[0])
        if path == self.denied:
            return {'stdout': '', 'stderr': 'simulated access denied', 'return_code': 1}
        if not path.exists():
            value = '__MISSING__'
        elif 'Get-ChildItem' in command:
            value = str(sum(p.is_file() and p.suffix.lower() == '.obj' for p in path.iterdir()))
        else:
            value = str(path.stat().st_size)
        return {'stdout': value, 'return_code': 0}


class ScoringParity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = frozen_entrypoint()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.output = self.root / 'output'
        self.submission = self.output / 'submission'
        self.sequence = self.submission / 'mesh_seq'
        self.reference = self.root / 'reference'
        self.sequence.mkdir(parents=True)
        self.reference.mkdir()
        (self.root / 'input').mkdir()
        self.blend = self.submission / 'final.blend'
        self.blend.write_bytes(b'blend')
        mesh = 'v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n'
        (self.root / 'input' / 'character.obj').write_text(mesh)
        for directory in (self.sequence, self.reference):
            for number in (1, 2):
                (directory / f'frame_{number:04}.obj').write_text(mesh)
        self.session = Session()
        self.meta = dict(variant_name='base', output_blend=str(self.blend),
                         output_mesh_seq_dir=str(self.sequence), remote_output_dir=str(self.output),
                         reference_mesh_seq_dir=str(self.reference), input_obj=str(self.root / 'input' / 'character.obj'),
                         blender_launcher_candidates=['dummy'], blender_runtime_version_approved='5.0.1')
        self.original._find_first_existing_path = self.find_blender
        self.original._blender_can_open_blend = self.open_blender
        self.original.SURFACE_SAMPLE_COUNT_TARGET = 64
        self.patches = [patch.object(wrapper, 'ROOT', self.root), patch.object(wrapper, 'OUTPUT', self.output),
                        patch.object(wrapper, 'REFERENCE', self.reference), patch.object(wrapper, 'FRAME_COUNT', 2),
                        patch.object(wrapper, 'FRAME_END', 2), patch.object(wrapper, 'blender_candidates', return_value=[str(self.root)]),
                        patch.object(wrapper, 'can_open_blend', return_value=True),
                        patch.object(v11_eval, 'SURFACE_SAMPLE_COUNT_TARGET', 64)]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)

    async def find_blender(self, session, paths):
        return 'dummy'

    async def open_blender(self, session, **kwargs):
        return True, '', ''

    def compare(self):
        original = asyncio.run(self.original.evaluate(types.SimpleNamespace(metadata=self.meta), self.session))[0]
        migrated = asyncio.run(wrapper.score())
        self.assertAlmostEqual(original, migrated, places=12)
        return migrated

    def test_identical_shifted_missing_and_invalid(self):
        self.assertEqual(self.compare(), 1.0)
        shifted = 'v 1 0 0\nv 2 0 0\nv 1 1 0\nf 1 2 3\n'
        (self.sequence / 'frame_0001.obj').write_text(shifted)
        score = self.compare()
        self.assertGreater(score, 0.0)
        self.assertLess(score, 1.0)
        (self.sequence / 'frame_0001.obj').write_text('invalid')
        self.assertEqual(self.compare(), 0.0)
        (self.sequence / 'frame_0001.obj').unlink()
        self.assertEqual(self.compare(), 0.0)

    def test_unreadable_sequence(self):
        for directory in (self.sequence, self.reference):
            with self.subTest(directory=directory):
                self.session.denied = directory
                original = asyncio.run(self.original.evaluate(types.SimpleNamespace(metadata=self.meta), self.session))[0]
                real_iterdir = Path.iterdir
                def denied(path):
                    if path == directory:
                        raise PermissionError('simulated access denied')
                    return real_iterdir(path)
                with patch.object(Path, 'iterdir', denied):
                    migrated = asyncio.run(wrapper.score())
                self.assertEqual((original, migrated), (0.0, 0.0))

    def test_unreadable_blend_size(self):
        self.session.denied = self.blend
        original = asyncio.run(self.original.evaluate(types.SimpleNamespace(metadata=self.meta), self.session))[0]
        real_stat = Path.stat
        calls = 0
        def denied(path, *args, **kwargs):
            nonlocal calls
            if path == self.blend:
                calls += 1
                if calls == 3:
                    raise PermissionError('simulated access denied')
            return real_stat(path, *args, **kwargs)
        with patch.object(Path, 'stat', denied):
            migrated = asyncio.run(wrapper.score())
        self.assertEqual(calls, 3)
        self.assertEqual((original, migrated), (0.0, 0.0))

    def test_missing_blend_and_output_root_fallback(self):
        self.blend.unlink()
        self.assertEqual(self.compare(), 0.0)
        self.sequence.rename(self.output / 'mesh_seq')
        (self.output / 'final.blend').write_bytes(b'blend')
        self.assertEqual(self.compare(), 1.0)

    def test_blender_rejection_and_infrastructure_error(self):
        async def rejected(session, **kwargs):
            return False, '', ''
        self.original._blender_can_open_blend = rejected
        with patch.object(wrapper, 'can_open_blend', return_value=False):
            self.assertEqual(self.compare(), 0.0)

        async def broken(session, **kwargs):
            raise RuntimeError('simulated Blender launch failure')
        self.original._blender_can_open_blend = broken
        with self.assertRaises(RuntimeError):
            asyncio.run(self.original.evaluate(types.SimpleNamespace(metadata=self.meta), self.session))
        with patch.object(wrapper, 'can_open_blend', side_effect=RuntimeError('simulated Blender launch failure')):
            with self.assertRaises(RuntimeError):
                asyncio.run(wrapper.score())


if __name__ == '__main__':
    unittest.main()
