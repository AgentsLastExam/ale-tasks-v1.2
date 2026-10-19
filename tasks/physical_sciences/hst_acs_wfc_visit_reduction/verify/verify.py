"""Run the submitted reducer on the original visible and hidden visits."""
import os
import pwd
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from ale_verify import CheckResult, Verification
from score_outputs import evaluate_output_directory

BASE = Path('/home/user/hst_acs_wfc_visit_reduction/base')
REFERENCE = Path('assets/reference_outputs')
HIDDEN = Path('assets/hidden_input')
RUN = Path('/tmp/agenthle_eval/hst_acs_wfc_visit_reduction/candidate_run')


def own_tree(path: Path) -> None:
    account = pwd.getpwnam('user')
    for root, dirs, files in os.walk(path):
        os.chown(root, account.pw_uid, account.pw_gid)
        for name in dirs + files:
            os.chown(Path(root) / name, account.pw_uid, account.pw_gid, follow_symlinks=False)


def evaluate() -> dict:
    if not any(REFERENCE.rglob('*.csv')) or not HIDDEN.is_dir():
        raise RuntimeError('HST evaluator reference or hidden inputs are missing')
    candidate = BASE / 'output/reduce_visit.py'
    wrapper = BASE / 'software/python_with_task_deps.sh'
    visible = BASE / 'input/acs_visit_f606w_lockman'
    if not candidate.is_file():
        return {'score': 0.0, 'error': 'missing candidate script'}
    if not wrapper.is_file() or not visible.is_dir():
        raise RuntimeError('HST evaluator runtime wrapper or visible input is missing')

    shutil.rmtree(RUN, ignore_errors=True)
    combined = RUN / 'combined_input'
    generated = RUN / 'generated_output'
    combined.mkdir(parents=True)
    generated.mkdir()
    shutil.copytree(visible, combined / visible.name)
    for visit in HIDDEN.iterdir():
        if visit.is_dir():
            shutil.copytree(visit, combined / visit.name)
    own_tree(BASE)
    own_tree(RUN)

    # The original evaluator runs the candidate with the task wrapper as the
    # desktop user. Its runtime may use files the agent left in input/output.
    command = [
        'sudo', '-n', '-H', '-u', 'user', '--', 'env',
        'PATH=/opt/cua-server/.venv/bin:/home/user/.local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin',
        'UV_PYTHON=3.11.15', str(wrapper), str(candidate),
        '--input', str(combined), '--output', str(generated),
    ]
    try:
        result = subprocess.run(command, cwd='/home/user', text=True, capture_output=True,
                                timeout=540, check=False)
    except subprocess.TimeoutExpired:
        return {'score': 0.0, 'error': 'candidate execution timed out'}
    if result.returncode:
        return {'score': 0.0, 'error': 'candidate reduction failed',
                'returncode': result.returncode, 'stdout_tail': result.stdout[-1000:],
                'stderr_tail': result.stderr[-1000:]}
    # v1.1 pulls only regular files through find before scoring. In
    # particular, files and directories that are symlinks are not followed.
    # Run the pull as the desktop user, just like the candidate and VM shell.
    with tempfile.TemporaryDirectory(prefix='ale-hst-output-') as tmp:
        account = pwd.getpwnam('user')
        os.chown(tmp, account.pw_uid, account.pw_gid)
        captured = Path(tmp) / 'output'
        subprocess.run(
            ['sudo', '-n', '-H', '-u', 'user', '--', sys.executable, '-',
             str(generated), str(captured)],
            input=Path(__file__).with_name('capture_outputs.py').read_text(encoding='utf-8'),
            cwd='/home/user', check=True, capture_output=True, text=True,
        )
        return evaluate_output_directory(captured, REFERENCE)


def main() -> None:
    result = evaluate()
    verification = Verification()
    verification.check('v1_1_score', CheckResult(result['score'], raw_value=result))
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
