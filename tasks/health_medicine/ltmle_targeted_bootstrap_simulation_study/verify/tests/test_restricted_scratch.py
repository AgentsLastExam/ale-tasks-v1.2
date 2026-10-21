"""Verify scratch ownership setup without requiring privileged execution."""

import os
import shutil
import subprocess
import sys
from pathlib import Path


WRAPPER = (
    Path(__file__).resolve().parents[1]
    / "vendor/tasks/health_medicine/ltmle_targeted_bootstrap_simulation_study"
    / "scripts/restricted_hidden.py"
)


def test_scratch_ownership_and_other_directories(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "01.R").write_text("candidate code\n")
    (tmp_path / "verify_hidden_smoke.py").write_text(
        '''\
import os
import pathlib
import pwd
import shutil
import sys
import tempfile
from types import SimpleNamespace

pwd.getpwnam = lambda name: SimpleNamespace(pw_uid=12345, pw_gid=23456)
chowns = []
os.chown = lambda path, uid, gid, **kwargs: chowns.append((pathlib.Path(path), uid, gid))

def main():
    root = pathlib.Path(sys.argv[1])
    unrelated = root / "unrelated"
    unrelated.mkdir()
    before = (unrelated.stat().st_uid, unrelated.stat().st_gid, unrelated.stat().st_mode)
    scratch = pathlib.Path(tempfile.mkdtemp(prefix="scratch_", dir=root))
    output = scratch / "output"
    output.mkdir(parents=True, exist_ok=True)
    shutil.copy2(root / "source/01.R", output / "01.R")
    other = pathlib.Path(tempfile.mkdtemp(prefix="tmp_", dir=root))
    assert chowns == [(scratch, 12345, 23456), (output, 12345, 23456),
                      (output / "01.R", 12345, 23456), (other, 12345, 23456)]
    assert not (other / "output").exists()
    assert (unrelated.stat().st_uid, unrelated.stat().st_gid, unrelated.stat().st_mode) == before
    return 0
'''
    )
    env = dict(os.environ, PYTHONPATH=str(tmp_path), PYTHONDONTWRITEBYTECODE="1")
    bootstrap = (
        "import runpy, sys; import verify_hidden_smoke; "
        "sys.argv = [sys.argv[1], sys.argv[2]]; runpy.run_path(sys.argv[0], run_name='__main__')"
    )
    subprocess.run(
        [sys.executable, "-c", bootstrap, str(WRAPPER), str(tmp_path)],
        env=env,
        check=True,
    )
