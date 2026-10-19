"""Run the v1.1 source review, bounded native replay and delivery scorer."""

import asyncio
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

from ale_verify import CheckResult, Verification

ROOT = Path('/home/user/inner_support_elevation_optimization/base')
SOURCE_ASSETS = Path(__file__).resolve().parent / 'evaluator/assets'


class EvaluationUnavailableError(RuntimeError):
    pass


class LocalDesktopSession:
    """Use the guest's user account for the original DesktopSession operations."""

    async def run_command(self, command: str, *, check: bool = True) -> dict:
        process = await asyncio.create_subprocess_exec(
            'runuser', '-u', 'user', '--', 'bash', '-c', command,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout, stderr = await process.communicate()
        except BaseException:
            process.kill()
            await process.wait()
            raise
        if check and process.returncode:
            raise RuntimeError(stderr.decode(errors='replace'))
        return {
            'return_code': process.returncode,
            'stdout': stdout.decode(errors='replace'),
            'stderr': stderr.decode(errors='replace'),
        }

    async def read_bytes(self, path: str) -> bytes:
        return Path(path).read_bytes()

    async def read_file(self, path: str) -> str:
        return Path(path).read_text()

    async def file_exists(self, path: str) -> bool:
        return Path(path).is_file()


def check_original_sources() -> None:
    hashes = json.loads((SOURCE_ASSETS / 'source_manifest.json').read_text())['sha256']
    for name, expected in hashes.items():
        source = ROOT / 'input' / name
        if not source.is_file() or hashlib.sha256(source.read_bytes()).hexdigest() != expected:
            raise EvaluationUnavailableError(f'Original source changed or missing: {name}')


async def evaluate() -> float:
    check_original_sources()
    # The host-side v1.1 scorer requires NumPy. The replay and source review
    # continue to run in the release's Kratos Python, exactly as before.
    from evaluator.native_task import evaluate_delivery, replay_submission
    from evaluator.scripts.native_resources import ReplayBudgetExceeded
    from evaluator.source_review import review_submission

    metadata = {'input_dir': str(ROOT / 'input'), 'remote_output_dir': str(ROOT / 'output')}
    session = LocalDesktopSession()
    deadline = time.monotonic() + 7150
    review = await review_submission(metadata, session)
    if not review['replay_eligible']:
        return 0.0
    try:
        replay = await replay_submission(metadata, session, review, deadline=deadline - 240)
    except ReplayBudgetExceeded:
        return 0.0
    try:
        result = await asyncio.wait_for(
            evaluate_delivery(metadata, session, review, replay),
            timeout=max(1, deadline - time.monotonic()),
        )
    except TimeoutError as error:
        raise EvaluationUnavailableError('Native delivery assessment exceeded its budget') from error
    return float(result['score'])


def main() -> None:
    # The original reviewer snapshots into user-owned .support-evaluation.
    # Mounting a fresh tmpfs prevents pre-existing solver symlinks or receipts
    # from modifying the independent replay; only the framework controls it.
    with tempfile.TemporaryDirectory(prefix='ale-support-') as directory:
        mountpoint = Path(directory) / 'evidence'
        Path(directory).chmod(0o711)
        mountpoint.mkdir()
        mounted = False
        target = ROOT / '.support-evaluation'
        try:
            subprocess.run(['mount', '-t', 'tmpfs', '-o', 'size=64G,mode=0700', 'tmpfs', str(mountpoint)], check=True)
            mounted = True
            subprocess.run(['chown', 'user:user', str(mountpoint)], check=True)
            if target.is_symlink() or target.is_file():
                target.unlink()
            elif target.exists():
                shutil.rmtree(target)
            target.symlink_to(mountpoint, target_is_directory=True)
            score = asyncio.run(evaluate())
        finally:
            if target.is_symlink() and os.readlink(target) == str(mountpoint):
                target.unlink()
            if mounted:
                subprocess.run(['umount', str(mountpoint)], check=True)
    verification = Verification()
    verification.check('v1_1_score', CheckResult(score, raw_value=score))
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
