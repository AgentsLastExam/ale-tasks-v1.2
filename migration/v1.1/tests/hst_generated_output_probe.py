"""Compare the frozen HST evaluator with ALE's generated-output capture.

This local probe runs a synthetic reducer and the real scorers; it does not
replace a Docker validation or compare a model trajectory.
"""

import ast
import asyncio
import csv
import importlib.util
import json
import logging
import math
import os
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path
from types import ModuleType, SimpleNamespace

repo = Path(__file__).resolve().parents[3]
task = repo / 'tasks/physical_sciences/hst_acs_wfc_visit_reduction'
source_repo = Path(os.environ['ALE_V11_SOURCE_REPO']).resolve(strict=True)
expected = json.loads((repo / 'migration/v1.1/inventory.json').read_text())['source_commit']
actual = subprocess.check_output(['git', '-C', str(source_repo), 'rev-parse', 'HEAD'], text=True).strip()
if actual != expected:
    raise ValueError('Source checkout does not match the frozen v1.1 commit')
source = source_repo / 'tasks/physical_sciences/hst_acs_wfc_visit_reduction'
if (source / 'scripts/score_outputs.py').read_bytes() != (task / 'verify/score_outputs.py').read_bytes():
    raise ValueError('HST scorer differs from the frozen release')

sys.path.insert(0, str(task / 'verify'))
import score_outputs

stub = ModuleType('ale_verify')
stub.CheckResult = object
stub.Verification = object
sys.modules['ale_verify'] = stub
spec = importlib.util.spec_from_file_location('hst_verify', task / 'verify/verify.py')
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)

tree = ast.parse((source / 'main.py').read_text())
names = {'_shell_quote', '_write_tree_from_mapping', '_pull_tree', 'evaluate'}
definitions = [
    node for node in tree.body
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in names
]
if {node.name for node in definitions} != names:
    raise ValueError('Missing frozen evaluator functions')
for node in definitions:
    node.decorator_list = []
module = ast.Module(
    body=[ast.ImportFrom(module='__future__', names=[ast.alias(name='annotations')], level=0), *definitions],
    type_ignores=[],
)
ast.fix_missing_locations(module)


class CandidateReductionFailure(RuntimeError):
    pass


async def candidate_output(_session, meta):
    return meta['generated']


logger = logging.getLogger('hst_generated_output_probe')
logger.disabled = True
namespace = {
    'Path': Path, 'shlex': shlex, 'tempfile': tempfile, 'asyncio': asyncio,
    'subprocess': subprocess, 'sys': sys, 'json': json, 'math': math, 'logger': logger,
    'STATIC_OUTPUT_DIRS': set(), 'CandidateReductionFailure': CandidateReductionFailure,
    '_run_candidate': candidate_output, 'SCRIPTS_DIR': source / 'scripts',
}
exec(compile(module, str(source / 'main.py'), 'exec'), namespace)  # noqa: S102


class Session:
    async def directory_exists(self, path):
        return Path(path).is_dir()

    async def read_bytes(self, path):
        return Path(path).read_bytes()

    async def run_command(self, command, **_kwargs):
        process = await asyncio.create_subprocess_shell(
            command, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=30)
        return {'return_code': process.returncode, 'stdout': stdout.decode(), 'stderr': stderr.decode()}


def make_reference(root):
    visit = root / 'visible/visit-a'
    visit.mkdir(parents=True)
    for filename, fields, row in (
        ('source_catalog.csv', score_outputs.SOURCE_FIELDS, ['s1', 1, 1, 10, 10, 100, 15, 10, 0, 0]),
        ('alignment_solution.csv', score_outputs.ALIGN_FIELDS, ['e1', 0, 0, 0.1, 5]),
    ):
        with (visit / filename).open('w', newline='') as stream:
            writer = csv.writer(stream)
            writer.writerow(fields)
            writer.writerow(row)
    (visit / 'photometry_qc.json').write_text(json.dumps({
        'num_sources': 1, 'background_median_e_s': 1, 'cosmic_ray_pixels_masked': 0,
        'hot_pixels_masked': 0, 'aperture_radius_pix': 3, 'pixfrac': 0.8,
        'final_scale_arcsec_per_pix': 0.05, 'astrometric_rms_pix': 0.1,
    }))
    (visit / 'drizzled_image.csv').write_text('1,2\n3,4\n')
    return visit


CASES = {
    'regular': ('', 1.0),
    'missing_required': ("(visit / 'reduction_report.md').unlink()", 0.0),
    'linked_required': (
        ("p = visit / 'reduction_report.md'; target = output.parent / 'report'; "
         "p.rename(target); p.symlink_to(target)"), 0.0,
    ),
    'linked_visit': (
        "target = output.parent / 'visit'; visit.rename(target); visit.symlink_to(target)", 0.0,
    ),
    'linked_root': (
        "target = output.parent / 'moved-output'; output.rename(target); output.symlink_to(target)", 0.0,
    ),
    'missing_root': ("shutil.rmtree(output)", 0.0),
    'nested_outputs': ("(output / 'outputs').mkdir(); visit.rename(output / 'outputs' / visit.name)", 1.0),
    'ignored_special_files': (
        "(output / 'dangling').symlink_to(output / 'absent'); os.mkfifo(output / 'pipe')", 1.0,
    ),
    'blank_name': ("(output / '   ').write_text('ignored')", 1.0),
    'newline_name': ("(output / 'bad\\nname').write_text('broken listing')", None),
    'padded_name': ("(output / ' padded ').write_text('broken listing')", None),
    'padded_name_with_target': (
        "(output / ' padded ').write_text('unread'); (output / 'padded').write_text('read')", 1.0,
    ),
}


async def run_case(case, mutation, expected_score, root):
    case_root = root / case
    case_root.mkdir()
    reference = case_root / 'reference_outputs'
    visit_reference = make_reference(reference)
    base = case_root / 'base'
    (base / 'output').mkdir(parents=True)
    (base / 'input/acs_visit_f606w_lockman').mkdir(parents=True)
    (base / 'software').mkdir()
    hidden = case_root / 'hidden'
    hidden.mkdir()
    (hidden / 'hidden-visit').mkdir()
    wrapper = base / 'software/python_with_task_deps.sh'
    wrapper.write_text('#!/bin/sh\nexec ' + shlex.quote(sys.executable) + ' "$@"\n')
    wrapper.chmod(0o755)
    candidate = base / 'output/reduce_visit.py'
    candidate.write_text(
        'import os, shutil, sys\nfrom pathlib import Path\n'
        "output = Path(sys.argv[sys.argv.index('--output') + 1])\n"
        f"visit = output / 'visit-a'\nshutil.copytree({str(visit_reference)!r}, visit)\n"
        "(visit / 'reduction_report.md').write_text("
        "'calacs style astrodrizzle style astrometric rms cosmic rays')\n"
        + mutation + '\n'
    )
    verify.BASE = base
    verify.REFERENCE = reference
    verify.HIDDEN = hidden
    verify.RUN = case_root / 'candidate_run'
    verify.own_tree = lambda _path: None
    verify.pwd.getpwnam = lambda _name: SimpleNamespace(pw_uid=os.getuid(), pw_gid=os.getgid())
    # Host probe runs as the current unprivileged user; keep the actual sudo
    # invocation in production and merely remove it for this local test.
    real_run = subprocess.run

    def host_run(command, *args, **kwargs):
        if isinstance(command, list) and command[:6] == ['sudo', '-n', '-H', '-u', 'user', '--']:
            command = command[6:]
        if kwargs.get('cwd') == '/home/user':
            kwargs['cwd'] = str(case_root)
        return real_run(command, *args, **kwargs)

    subprocess.run = host_run
    try:
        try:
            migrated = verify.evaluate()['score']
            migrated_error = None
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            migrated = None
            migrated_error = exc
        generated = verify.RUN / 'generated_output'
        meta = {
            'reference_outputs_dir': str(reference), 'remote_output_dir': str(base / 'output'),
            'generated': str(generated),
        }
        try:
            original = (await namespace['evaluate'](SimpleNamespace(metadata=meta), Session()))[0]
            original_error = None
        except (OSError, RuntimeError, ValueError) as exc:
            original = None
            original_error = exc
    finally:
        subprocess.run = real_run
    if expected_score is None:
        assert original_error and migrated_error, (case, original, migrated, original_error, migrated_error)
    else:
        assert original_error is None and migrated_error is None, (case, str(original_error), str(migrated_error))
        assert original == migrated == expected_score, (case, original, migrated, expected_score)
        if case == 'linked_required':
            assert score_outputs.evaluate_output_directory(generated, reference)['score'] == 1.0
    print(f'{case}: original={original} migrated={migrated} expected={expected_score}')


async def main():
    with tempfile.TemporaryDirectory(prefix='ale-hst-probe-', dir='/dev/shm') as tmp:
        for case, (mutation, expected_score) in CASES.items():
            await run_case(case, mutation, expected_score, Path(tmp))


if __name__ == '__main__':
    asyncio.run(main())
