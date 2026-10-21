"""Compare frozen v1.1 evaluate and ALE verify.main using a simulated session.

Run with --source-repo and --input-dir. Input is copied to a temporary directory;
no VM, Blender, Godot, or actual transport is exercised.
"""
import argparse
import ast
import asyncio
import hashlib
import importlib.util
import json
import logging
import shutil
import subprocess
import sys
import tempfile
import types
from pathlib import Path, PureWindowsPath
from unittest.mock import patch

COMMIT = 'c53bb8d57a8cb456db207377a9901bcefb364ec1'
TASK = 'visual_media/atlas_outpost_graybox_navigation'
REPO = Path(__file__).resolve().parents[3]
MIGRATED = REPO / 'tasks' / TASK
FILES = ['blender/atlas_outpost_blockout.blend', 'exports/atlas_outpost_blockout.gltf',
         'godot/scenes/atlas_outpost_validation.tscn', 'docs/layout_handoff.md']
INPUT_SHA256 = {
    FILES[0]: 'e10dfc6fd04f808c3dbaf7d9e1a686e275140172919431edfe0ac1970e851337',
    FILES[1]: 'b6eb28779192108f7873118569014cdca68441b5e6d5958b8ffdd9b022848abb',
    FILES[2]: 'f58c23e5bb3c8b3f410d72f4e6d9edf47f29567492fed30050b7480254e53d14',
    FILES[3]: 'eaa10902e409af5263c49678d7fbf4c3e156f8f3385801ac85e37841ab9da606',
}


def frozen(source_repo, name):
    return subprocess.check_output(['git', '-C', str(source_repo), 'show',
                                    f'{COMMIT}:tasks/{TASK}/{name}'])


def old_evaluate(source_repo):
    tree = ast.parse(frozen(source_repo, 'main.py'))
    selected = {'_win_join', '_safe_remote_name', '_extract_json_payload', 'evaluate'}
    nodes = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
             and n.name in selected]
    assert {n.name for n in nodes} == selected
    for node in nodes:
        node.decorator_list = []
    module = ast.Module(body=[ast.ImportFrom(module='__future__', names=[ast.alias(name='annotations')], level=0), *nodes], type_ignores=[])
    namespace = {'PureWindowsPath': PureWindowsPath, 'json': json,
                 'logger': logging.getLogger('atlas_probe'),
                 '_read_script_bytes': lambda name: frozen(source_repo, 'scripts/' + name)}
    exec(compile(ast.fix_missing_locations(module), '<frozen v1.1 main.py>', 'exec'), namespace)
    return namespace['evaluate']


class Session:
    def __init__(self, output, temp):
        self.output, self.temp, self.saved = output, temp, {}
        self.interface = self

    async def file_exists(self, path):
        return path in self.saved or Path(path).is_file()

    async def directory_exists(self, path):
        return Path(path).is_dir()

    async def create_dir(self, path):
        pass

    async def write_bytes(self, path, data):
        self.saved[path] = data

    async def read_bytes(self, path):
        return self.saved[path]

    async def run_command(self, command, check=False):
        assert not check and '--submission-dir' in command and '--out' in command
        remote_script = next(key for key in self.saved if key.endswith('remote_score.py'))
        script = self.temp / 'frozen_scorer.py'
        script.write_bytes(self.saved[remote_script])
        result_path = self.temp / 'result.json'
        result_path.unlink(missing_ok=True)
        process = subprocess.run([sys.executable, str(script), '--submission-dir', str(self.output),
                                  '--out', str(result_path)], capture_output=True, text=True)
        remote_result = command.split('--out "', 1)[1].split('"', 1)[0]
        if result_path.exists():
            self.saved[remote_result] = result_path.read_bytes()
        return {'stdout': process.stdout, 'stderr': process.stderr}


def ale_score(output):
    captures = {}
    class CheckResult:
        def __init__(self, value, raw_value):
            self.value = value
    class Verification:
        def check(self, name, result):
            captures[name] = result.value
        def aggregate(self, name, inputs):
            captures[name] = captures[inputs[0]]
        def write(self):
            pass
    ale = types.ModuleType('ale_verify')
    ale.CheckResult, ale.Verification = CheckResult, Verification
    spec = importlib.util.spec_from_file_location('atlas_probe_remote_score', MIGRATED / 'verify/remote_score.py')
    scorer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(scorer)
    spec = importlib.util.spec_from_file_location('atlas_probe_verify', MIGRATED / 'verify/verify.py')
    verifier = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {'ale_verify': ale, 'remote_score': scorer}):
        spec.loader.exec_module(verifier)
        verifier.OUTPUT = output
        verifier.main()
    return captures['overall']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-repo', type=Path, required=True, help='git checkout containing frozen v1.1 commit')
    parser.add_argument('--input-dir', type=Path, required=True, help='variant-0 input directory')
    args = parser.parse_args()
    assert frozen(args.source_repo, 'scripts/remote_score.py') == (MIGRATED / 'verify/remote_score.py').read_bytes()
    evaluate = old_evaluate(args.source_repo)
    with tempfile.TemporaryDirectory(prefix='atlas-scoring-') as directory:
        temp = Path(directory)
        output = temp / 'output'
        for name in FILES:
            dest = output / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(args.input_dir / name, dest)
            if hashlib.sha256(dest.read_bytes()).hexdigest() != INPUT_SHA256[name]:
                raise ValueError(f'unexpected starter input: {name}')
        meta = {'variant_name': 'base', 'remote_output_dir': str(output), 'eval_tmp_dir': 'C:\\probe'}
        for key, name in zip(('output_blend', 'output_gltf', 'output_scene', 'output_handoff'), FILES):
            meta[key] = str(output / name)
        def compare(label, expected):
            original = asyncio.run(evaluate(types.SimpleNamespace(metadata=meta), Session(output, temp)))[0]
            migrated = ale_score(output)
            assert original == migrated == expected, (label, original, migrated, expected)
            print(f'{label}: original={original} ALE={migrated}')
        compare('starter', 0.0)
        subprocess.run([sys.executable, str(MIGRATED / 'oracle/scoring_probe.py'), str(output)], check=True)
        compare('diagnostic oracle', 1.0)
        (output / FILES[0]).unlink()
        compare('missing blend', 0.0)


if __name__ == '__main__':
    main()
