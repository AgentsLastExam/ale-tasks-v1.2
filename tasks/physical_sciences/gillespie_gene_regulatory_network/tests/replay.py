"""Trusted supervisor. Only a confined child receives the submitted source."""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import select
import shutil
import subprocess
import tempfile
import time

PYTHON = Path('/opt/python/bin/python3')
STDLIB = Path('/opt/python/lib/python3.12')
WORKER = Path(__file__).with_name('replay_worker.py').resolve()
ENV = dict(OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1', MKL_NUM_THREADS='1', HOME='/')


def signal_from(child, deadline):
    if not select.select([child.stdout], [], [], max(0, deadline - time.monotonic()))[0]:
        raise TimeoutError('replay timed out')
    return os.read(child.stdout.fileno(), 1)


def measure(root, request, deadline):
    if time.monotonic() >= deadline:
        raise TimeoutError('replay budget exhausted')
    deadline = min(deadline, time.monotonic() + 60)
    with tempfile.TemporaryFile() as output:
        command = [PYTHON, '-I', '-B', WORKER, root, str(output.fileno())]
        with subprocess.Popen(command, cwd='/', env=ENV, pass_fds=(output.fileno(),),
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as child:
            try:
                if signal_from(child, deadline) != b'I':
                    raise RuntimeError('could not initialize isolated NumPy replay')
                if signal_from(child, deadline) != b'R':
                    raise ValueError('cannot load replay(request) from collected source')
                payload = json.dumps(request).encode()
                start = time.monotonic()
                child.stdin.write(payload)
                child.stdin.close()
                if signal_from(child, deadline) or child.wait(timeout=max(0, deadline - time.monotonic())):
                    raise ValueError('replay worker failed')
                elapsed = time.monotonic() - start
            except (BrokenPipeError, subprocess.TimeoutExpired) as exc:
                raise ValueError('replay interrupted or timed out') from exc
            finally:
                if child.poll() is None:
                    child.kill()
        output.seek(0)
        try:
            result = json.load(output)
        except (ValueError, RecursionError) as exc:
            raise ValueError('invalid replay output') from exc
        return result, elapsed


@contextmanager
def isolated_runner(source):
    if os.geteuid() != 0:
        raise RuntimeError('replay requires a separate verifier able to drop privileges')
    deadline = time.monotonic() + 480
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        runtime = root / STDLIB.relative_to('/')
        shutil.copytree(STDLIB, runtime, ignore=shutil.ignore_patterns('site-packages', '__pycache__'))
        for package in ('numpy', 'numpy.libs'):
            shutil.copytree(STDLIB / 'site-packages' / package, runtime / 'site-packages' / package)
        (root / 'gillespie_solver.py').write_bytes(source)
        for path in root.rglob('*'):
            path.chmod(0o755 if path.is_dir() else 0o644)
        root.chmod(0o755)
        yield lambda request: measure(root, request, deadline)
