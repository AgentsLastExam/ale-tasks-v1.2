"""Compare frozen gcode evaluator and ALE using simulated native worker receipts.

Requires ale_verify and --source-repo pointing to a repository containing the
frozen v1.1 commit. Does not execute FreeCAD, LinuxCNC, or a VM.
"""
import argparse
import asyncio
import importlib.util
import json
import os
import subprocess
import tempfile
import types
from pathlib import Path
from unittest.mock import patch

COMMIT = 'c53bb8d57a8cb456db207377a9901bcefb364ec1'
TASK = 'engineering/gcode'
REPO = Path(__file__).resolve().parents[3]
MIGRATED = REPO / 'tasks' / TASK


def original(source_repo, temp):
    source = subprocess.check_output(['git', '-C', str(source_repo), 'show', f'{COMMIT}:tasks/{TASK}/native_task.py'])
    module = types.ModuleType('gcode_frozen_probe')
    module.__file__ = str(temp / 'main.py')
    exec(compile(source, '<frozen native_task.py>', 'exec'), module.__dict__)
    scripts = temp / 'scripts'; scripts.mkdir()
    for name in (*module.PUBLIC_SCRIPTS, 'native_geometry.py', 'score_native.py'):
        (scripts / name).write_text('fixture')
    return module


class Session:
    def __init__(self, runtime, receipt):
        self.runtime, self.receipt, self.launches, self.requests = runtime, receipt, [], []
    async def read_file(self, path):
        return json.dumps(self.runtime)
    async def write_file(self, path, text):
        if path.endswith('/request.json'):
            self.requests.append(json.loads(text))
    async def run_command(self, command, **kwargs):
        if 'subprocess.Popen' in command:
            self.launches.append(command)
            return {'stdout': json.dumps({'pid': 123})}
        if 'terminal=Path' in command:
            return {'stdout': json.dumps(self.receipt)}
        return {'stdout': ''}


def load_ale():
    spec = importlib.util.spec_from_file_location('gcode_real_verify', MIGRATED / 'verify/verify.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-repo', type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='gcode-probe-') as directory:
        temp = Path(directory)
        source = original(args.source_repo, temp)
        ale = load_ale()
        root = temp / 'task'; (root / 'software').mkdir(parents=True)
        reference = temp / 'reference_sim.stl'; reference.write_text('fixture')
        runtime = {'freecad': '/synthetic/freecad', 'interpreter_runtime': '/synthetic/interpreter',
                   'collision_python': '/synthetic/nondefault-python', 'stock_binary': '/synthetic/stock',
                   'source_document': '/wrong/source.FCStd', 'library_root': '/wrong/library',
                   'extra': 'ignored'}
        (root / 'software/preview.json').write_text(json.dumps(runtime))
        ale.ROOT, ale.REFERENCE = root, reference
        metadata = {'task_dir': str(root), 'cam_runtime_config': str(root / 'software/preview.json'),
                    'input_dir': str(root / 'input'), 'output_project': str(root / 'output/machining.FCStd'),
                    'reference_dir': str(temp)}
        cases = [('positive', {'status': 'completed', 'score': 1.0}),
                 ('negative', {'status': 'completed', 'score': 0.0}),
                 ('nonfinite diagnostic', {'status': 'completed', 'score': 0.5, 'detail': float('nan')}),
                 ('large diagnostic', {'status': 'completed', 'score': 0.5, 'detail': 'x' * 70000})]
        for label, receipt in cases:
            session = Session(runtime, receipt)
            expected = asyncio.run(source.evaluate_native_task(metadata, session))[0]
            assert runtime['collision_python'] in session.launches[0]
            assert len(session.requests) == 1
            commands = []
            def fake_run(argv, **kwargs):
                commands.append(argv)
                if argv[0] == 'runuser':
                    assert argv[7] == runtime['collision_python'], argv
                    request_path = Path(argv[-1])
                    request = json.loads(request_path.read_text())
                    assert request['runtime'] == session.requests[0]['runtime']
                    assert request['runtime']['source_document'] == str(root / 'input/blank.FCStd')
                    assert request['runtime']['library_root'] == str(root / 'input/tool-library')
                    assert 'extra' not in request['runtime']
                    assert request['project'] == session.requests[0]['project']
                    assert request['region'] == session.requests[0]['region']
                    assert Path(request['reference']).read_bytes() == Path(session.requests[0]['reference']).read_bytes()
                    (request_path.parent / 'terminal.json').write_text(json.dumps(receipt))
                return types.SimpleNamespace(stderr='')
            verdict = temp / 'verdict.json'; record = temp / 'verification.json'
            with patch.object(ale.subprocess, 'run', fake_run), patch.dict(os.environ, {
                'ALE_VERIFICATION_PATH': str(record), 'ALE_VERDICT_PATH': str(verdict)}):
                ale.main()
            actual = json.loads(verdict.read_text())['rewards']['overall']
            assert actual == expected, (label, expected, actual)
            assert record.is_file() and any(x[0] == 'runuser' for x in commands)
            print(f'{label}: original={expected} ALE={actual}; configured interpreter used')


if __name__ == '__main__':
    main()
