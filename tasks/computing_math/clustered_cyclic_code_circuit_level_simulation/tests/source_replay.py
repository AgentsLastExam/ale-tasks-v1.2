"""Run a bounded source smoke test only in Orbit's fresh, offline verifier."""

import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import tempfile

from shot_audit import InvalidEvidence, read_predictions


def check_responses(payload, expected, returncode=0):
    if returncode:
        raise InvalidEvidence(f"source replay exited {returncode}; check modules and entry point")
    try:
        responses = json.loads(payload)
    except (ValueError, RecursionError):
        raise InvalidEvidence("source replay did not return JSON") from None
    if not isinstance(responses, list) or len(responses) != len(expected):
        raise InvalidEvidence("wrong number of source replay responses")
    for response, (row, digest, predictions) in zip(responses, expected):
        if not isinstance(response, dict) or response.get("sample_sha256") != digest:
            raise InvalidEvidence(f"row {row:03}: source did not reproduce circuit samples")
        returned = read_predictions(response.get("predictions"), len(predictions))
        if returned.tobytes() != predictions:
            raise InvalidEvidence(f"row {row:03}: source did not reproduce its logical predictions")


def run_replay(output, requests, expected):
    stage = Path(os.environ["ORBIT_STAGE_DIR"]).resolve()
    if os.geteuid() or stage != Path.cwd() or stage.stat().st_uid != 0:
        raise RuntimeError("source replay requires the separate root-owned Orbit stage")
    stage.chmod(0o700)
    output.chmod(0o700)
    launch = ["/usr/bin/setpriv", "--reuid=nobody", "--regid=nogroup", "--clear-groups",
              "--no-new-privs", "python3", "-B"]
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        root.chmod(0o755)
        source = root / "source"
        shutil.copytree(output / "source", source, symlinks=True)
        for entry in [source, *source.rglob("*")]:
            if entry.is_symlink():
                raise InvalidEvidence("source contains a link")
            entry.chmod(0o755 if entry.is_dir() or entry.stat().st_mode & 0o111 else 0o644)
            shutil.chown(entry, user="nobody", group="nogroup")
        env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": str(source),
               "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}
        guard = ("import os, sys; assert os.geteuid() != 0; "
                 "assert not any(os.access(path, os.X_OK) for path in sys.argv[1:3]); "
                 "assert not os.access('/logs/verifier', os.W_OK); "
                 "assert os.access(sys.argv[3], os.R_OK)")
        subprocess.run([*launch, "-I", "-c", guard, stage, output,
                        output.parent / "input/simulation_grid.csv"], cwd=root, env=env, check=True)
        with tempfile.TemporaryFile() as response:
            process = subprocess.Popen([*launch, "simulate.py", "--replay"], cwd=source,
                                       env=env, stdin=subprocess.PIPE, stdout=response,
                                       stderr=subprocess.DEVNULL, start_new_session=True)
            try:
                process.communicate(json.dumps(requests).encode(), timeout=60)
            except subprocess.TimeoutExpired:
                raise InvalidEvidence("source replay exceeded 60 seconds") from None
            finally:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.wait()
            response.seek(0)
            check_responses(response.read(65536), expected, process.returncode)
