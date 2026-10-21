"""Check missing HST solver directories against the frozen evaluator."""

import ast
import asyncio
import runpy
import shutil
import tempfile
from pathlib import Path
from types import SimpleNamespace

from ale.core.errors import ArtifactTransferError
from ale.core.sandbox import OperatingSystem
from ale.run.episode import _Artifacts

probe = runpy.run_path(str(Path(__file__).with_name('hst_generated_output_probe.py')))
namespace = probe['namespace']
tree = ast.parse((probe['source'] / 'main.py').read_text())
node = next(
    node for node in tree.body if isinstance(node, ast.AsyncFunctionDef) and node.name == '_run_candidate'
)
node.decorator_list = []
module = ast.Module(
    body=[ast.ImportFrom(module='__future__', names=[ast.alias(name='annotations')], level=0), node],
    type_ignores=[],
)
ast.fix_missing_locations(module)
exec(compile(module, str(probe['source'] / 'main.py'), 'exec'), namespace)  # noqa: S102


class Sandbox(probe['Session']):
    request = SimpleNamespace(os=OperatingSystem.LINUX)

    async def file_exists(self, path):
        return Path(path).is_file()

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


async def check_case(name, *, missing, expect_error=False, unrelated_link=False):
    with tempfile.TemporaryDirectory(prefix='ale-hst-missing-', dir='/dev/shm') as tmp:
        root = Path(tmp)
        base = root / 'base'
        for directory in ('input', 'output', 'software'):
            if directory not in missing:
                (base / directory).mkdir(parents=True)
        reference = root / 'reference_outputs'
        probe['make_reference'](reference)
        hidden = root / 'hidden_input'
        hidden.mkdir()
        if 'input' not in missing:
            (base / 'input/acs_visit_f606w_lockman').mkdir()
            (base / 'input/.venv').symlink_to('/missing-runtime')
            if unrelated_link:
                (base / 'input/unrelated-link').symlink_to('/missing-unrelated')
        if 'software' not in missing:
            (base / 'software/python_with_task_deps.sh').write_text('#!/bin/sh\nexit 0\n')
        if 'output' not in missing:
            (base / 'output/reduce_visit.py').write_text('pass\n')
        meta = {
            'reference_outputs_dir': str(reference), 'remote_output_dir': str(base / 'output'),
            'candidate_script': str(base / 'output/reduce_visit.py'),
            'python_wrapper': str(base / 'software/python_with_task_deps.sh'),
            'visible_visit_dir': str(base / 'input/acs_visit_f606w_lockman'),
            'hidden_input_dir': str(hidden),
        }
        sandbox = Sandbox()
        try:
            original = (await namespace['evaluate'](SimpleNamespace(metadata=meta), sandbox))[0]
        except RuntimeError:
            original = 'error'
        assert original == ('error' if expect_error else 0.0), (name, original)

        sink = _Artifacts(root / 'run')
        try:
            for directory in ('input', 'output', 'software'):
                await sink.collect(
                    sandbox, str(base / directory), directory,
                    excludes=('runtime_env/.venv', '.venv', '.uv_cache'), allow_missing=True,
                )
        except ArtifactTransferError:
            assert unrelated_link, name
            print(f'{name}: original={original}, ALE capture error (known remaining gap)')
            return
        assert not unrelated_link, name
        shutil.rmtree(base)
        for directory in ('input', 'output', 'software'):
            (base / directory).mkdir(parents=True)
            (base / directory / 'stale').write_text('must be removed')
        await sink.restore(sandbox)
        for directory in missing:
            assert not (base / directory).exists(), (name, directory)
        verify = probe['verify']
        verify.BASE, verify.REFERENCE, verify.HIDDEN = base, reference, hidden
        try:
            migrated = verify.evaluate()['score']
        except RuntimeError:
            migrated = 'error'
        assert migrated == original, (name, original, migrated)
        print(f'{name}: original={original}, ALE={migrated}')


async def main():
    await check_case('missing_output', missing={'output'})
    await check_case('missing_output_and_input', missing={'output', 'input'})
    await check_case('missing_input', missing={'input'}, expect_error=True)
    await check_case('missing_software', missing={'software'}, expect_error=True)
    await check_case('unrelated_dangling_link', missing={'output'}, unrelated_link=True)


if __name__ == '__main__':
    asyncio.run(main())
