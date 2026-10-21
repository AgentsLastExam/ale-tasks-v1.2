"""Compare missing SimGlucose submissions against the frozen evaluator."""

import ast
import asyncio
import importlib.util
import json
import logging
import math
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

from ale.core.sandbox import OperatingSystem
from ale.run.episode import _Artifacts

repo = Path(__file__).resolve().parents[3]
task = repo / 'tasks/health_medicine/simglucose_safe_basal_control_instance_1'
source_repo = Path(os.environ['ALE_V11_SOURCE_REPO']).resolve(strict=True)
expected = json.loads((repo / 'migration/v1.1/inventory.json').read_text())['source_commit']
actual = subprocess.check_output(['git', '-C', str(source_repo), 'rev-parse', 'HEAD'], text=True).strip()
if actual != expected:
    raise ValueError('Source checkout does not match the frozen v1.1 commit')
source = source_repo / 'tasks/health_medicine/simglucose_safe_basal_control_instance_1'
if (source / 'scripts/score_hidden_summary.py').read_bytes() != (task / 'verify/score_hidden_summary.py').read_bytes():
    raise ValueError('SimGlucose scorer differs from the frozen release')
sys.path.insert(0, str(task / 'verify'))
from score_hidden_summary import score_hidden_summary

spec = importlib.util.spec_from_file_location('simglucose_verify', task / 'verify/verify.py')
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)
tree = ast.parse((source / 'main.py').read_text())
node = next(node for node in tree.body if isinstance(node, ast.AsyncFunctionDef) and node.name == 'evaluate')
node.decorator_list = []
module = ast.Module(
    body=[ast.ImportFrom(module='__future__', names=[ast.alias(name='annotations')], level=0), node],
    type_ignores=[],
)
ast.fix_missing_locations(module)
summary = {'episodes': 72, 'mean_tir_70_180': 0.5, 'catastrophic_episode_count': 0}


async def fake_hidden_eval(_session, _meta):
    return {'summary': summary}


logger = logging.getLogger('simglucose_missing_artifact_probe')
logger.disabled = True
namespace = {'logger': logger, 'math': math, 'json': json, '_run_hidden_eval': fake_hidden_eval,
             'score_hidden_summary': score_hidden_summary, '_score_reason': lambda _value: 'stub'}
exec(compile(module, str(source / 'main.py'), 'exec'), namespace)  # noqa: S102


class Sandbox:
    request = SimpleNamespace(os=OperatingSystem.LINUX)

    async def file_exists(self, path):
        return Path(path).is_file()

    async def directory_exists(self, path):
        return Path(path).is_dir()

    async def exec(self, argv, **_kwargs):
        process = await asyncio.create_subprocess_exec(
            *argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=30)
        return SimpleNamespace(ok=process.returncode == 0, stdout=stdout.decode(), stderr=stderr.decode())

    async def download_dir(self, source, destination):
        shutil.copytree(source, destination, dirs_exist_ok=True)

    async def upload_dir(self, source, destination):
        shutil.copytree(source, destination, dirs_exist_ok=True)


async def check_case(name, *, missing, expected_score):
    with tempfile.TemporaryDirectory(prefix='ale-simglucose-missing-', dir='/dev/shm') as tmp:
        root = Path(tmp)
        base = root / 'base'
        input_dir, output = base / 'input', base / 'output'
        if 'input' not in missing:
            input_dir.mkdir(parents=True)
            (input_dir / '.venv').symlink_to('/missing-runtime')
        if 'output' not in missing:
            output.mkdir(parents=True)
            if 'submission' not in missing:
                submission = output / 'submission'
                submission.mkdir()
                if 'controller' not in missing:
                    (submission / 'controller.py').write_text('pass\n')
                if 'metadata' not in missing:
                    (submission / 'metadata.json').write_text('{}\n')
        submission = output / 'submission'
        meta = {'submission_dir': str(submission), 'controller_output': str(submission / 'controller.py'),
                'metadata_output': str(submission / 'metadata.json'), 'remote_output_dir': str(output)}
        sandbox = Sandbox()
        original = (await namespace['evaluate'](SimpleNamespace(metadata=meta), sandbox))[0]
        sink = _Artifacts(root / 'run')
        for directory in ('input', 'output'):
            await sink.collect(sandbox, str(base / directory), directory,
                               excludes=('.venv', '__pycache__', '.cache'), allow_missing=True)
        if base.exists():
            shutil.rmtree(base)
        for directory in ('input', 'output'):
            (base / directory).mkdir(parents=True)
            (base / directory / 'stale').write_text('must disappear')
        await sink.restore(sandbox)
        for directory in missing & {'input', 'output'}:
            assert not (base / directory).exists(), (name, directory)
        verify.ROOT, verify.SUBMISSION, verify.REFERENCE = base, submission, root / 'reference'
        verify.Path = lambda path: root / 'summary.json' if path == '/tmp/simglucose-hidden-summary.json' else Path(path)
        real_run = subprocess.run

        def run_stub(command, *args, **kwargs):
            if isinstance(command, list) and command[0] == '/opt/simglucose-eval/.venv/bin/python':
                Path(command[-1]).write_text(json.dumps({'summary': summary}))
                return SimpleNamespace(returncode=0)
            return real_run(command, *args, **kwargs)

        old_env = {key: os.environ.get(key) for key in ('ALE_VERIFICATION_PATH', 'ALE_VERDICT_PATH')}
        try:
            os.environ['ALE_VERIFICATION_PATH'] = str(root / 'verification.json')
            os.environ['ALE_VERDICT_PATH'] = str(root / 'rewards.json')
            subprocess.run = run_stub
            verify.main()
            migrated = json.loads((root / 'rewards.json').read_text())['rewards']['overall']
        finally:
            subprocess.run = real_run
            for key, value in old_env.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
        assert original == migrated == expected_score, (name, original, migrated)
        print(f'{name}: original={original}, ALE={migrated}')


async def main():
    await check_case('missing_output', missing={'output'}, expected_score=0.0)
    await check_case('missing_input_and_output', missing={'input', 'output'}, expected_score=0.0)
    await check_case('missing_submission', missing={'submission'}, expected_score=0.0)
    await check_case('missing_controller', missing={'controller'}, expected_score=0.0)
    await check_case('missing_metadata', missing={'metadata'}, expected_score=0.0)
    await check_case('complete_with_stubbed_simulator', missing=set(), expected_score=0.5)


if __name__ == '__main__':
    asyncio.run(main())
