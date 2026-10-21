"""Exercise offline reconstruction and executable-mode preservation."""

import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

IMAGE = Path(__file__).resolve().parent


@pytest.fixture
def staged_task(tmp_path):
    image = tmp_path / "image"
    image.mkdir()
    shutil.copyfile(IMAGE / "materialize_assets.py", image / "materialize_assets.py")
    source_dir = tmp_path / "sources"
    source_dir.mkdir()
    manifest = {"version": 1, "assets": []}
    sources = {}
    for stage, name, executable in (
        ("image", "python.sh", True),
        ("image", "input.txt", False),
        ("verify", "reference.txt", False),
        ("oracle", "answer.txt", False),
    ):
        data = f"synthetic {stage} {name}\n".encode()
        source = source_dir / name
        source.write_bytes(data)
        uri = f"gs://synthetic/{name}"
        sources[uri] = str(source)
        manifest["assets"].append(
            {
                "source": uri,
                "destination": f"{stage}/assets/{name}",
                "sha256": hashlib.sha256(data).hexdigest(),
                "executable": executable,
            }
        )
    (image / "asset-sources.json").write_text(json.dumps(manifest))
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    gcloud = bin_dir / "gcloud"
    gcloud.write_text(
        f"#!{sys.executable}\n"
        "import json, os, sys\n"
        "assert sys.argv[1:3] == ['storage', 'cat']\n"
        "with open(json.loads(os.environ['PARTICLE_TEST_SOURCES'])[sys.argv[3]], 'rb') as source:\n"
        "    sys.stdout.buffer.write(source.read())\n"
    )
    gcloud.chmod(0o755)
    env = os.environ.copy()
    env["PATH"] = f"{bin_dir}:{env['PATH']}"
    env["PARTICLE_TEST_SOURCES"] = json.dumps(sources)
    return tmp_path, manifest, env


def run_materializer(task, env):
    return subprocess.run(
        [sys.executable, str(task / "image/materialize_assets.py")],
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )


def test_reconstruct_and_refuse_overwrite(staged_task):
    task, manifest, env = staged_task
    result = run_materializer(task, env)
    assert result.returncode == 0, result.stderr
    for item in manifest["assets"]:
        original = Path(json.loads(env["PARTICLE_TEST_SOURCES"])[item["source"]])
        actual = task / item["destination"]
        assert actual.read_bytes() == original.read_bytes()
        assert stat.S_IMODE(actual.stat().st_mode) == (
            0o755 if item.get("executable", False) else 0o644
        )
    result = run_materializer(task, env)
    assert result.returncode != 0
    assert "Refusing to overwrite" in result.stderr


def test_bad_digest_leaves_no_assets(staged_task):
    task, manifest, env = staged_task
    manifest["assets"][-1]["sha256"] = "0" * 64
    (task / "image/asset-sources.json").write_text(json.dumps(manifest))
    result = run_materializer(task, env)
    assert result.returncode != 0
    assert "SHA-256 mismatch" in result.stderr
    assert all(not (task / stage / "assets").exists() for stage in ("image", "verify", "oracle"))
