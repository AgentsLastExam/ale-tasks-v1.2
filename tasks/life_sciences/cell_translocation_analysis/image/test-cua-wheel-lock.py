#!/usr/bin/env python3
"""Check the CUA wheels and installed metadata offline, without a container."""
import argparse
import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path


HERE = Path(__file__).resolve().parent
VERSIONS = {"python-dateutil": "2.9.0.post0", "six": "1.17.0"}
CUA_VERSIONS = {"numpy": "2.4.4", "pandas": "3.0.2", "Pillow": "12.2.0"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel-dir", type=Path, required=True)
    parser.add_argument("--python", type=Path, required=True, help="existing Python executable")
    parser.add_argument("--uv", type=Path, required=True, help="uv executable")
    parser.add_argument("--scratch-dir", type=Path, help="tmpfs parent for disposable venv")
    parser.add_argument("--uv-cache-dir", type=Path, help="existing uv cache for the optional full stack")
    parser.add_argument("--full-stack", action="store_true", help="also check the three CUA packages from an offline uv cache")
    args = parser.parse_args()
    packages = json.loads((HERE / "cellprofiler.lock.json").read_text())["packages"]
    selected = {p["name"]: p for p in packages if p["name"] in VERSIONS}
    if set(selected) != set(VERSIONS):
        raise ValueError("dateutil or six missing from CellProfiler lock")
    wheels = []
    for name, version in VERSIONS.items():
        entry = selected[name]
        if entry["version"] != version or not entry["file"].endswith("-none-any.whl"):
            raise ValueError(f"unexpected CUA wheel: {name}")
        wheel = args.wheel_dir / entry["file"]
        if hashlib.sha256(wheel.read_bytes()).hexdigest() != entry["sha256"]:
            raise ValueError(f"wheel SHA-256 mismatch: {name}")
        wheels.append(str(wheel.resolve()))
    env = dict(os.environ, UV_NO_PROGRESS="1", UV_NO_PYTHON_DOWNLOADS="1")
    env.pop("PYTHONPATH", None)
    with tempfile.TemporaryDirectory(prefix="cell-cua-test-", dir=args.scratch_dir) as tmp:
        root = Path(tmp)
        env["UV_CACHE_DIR"] = str(args.uv_cache_dir.resolve() if args.uv_cache_dir else root / "cache")
        target = root / "env"
        subprocess.run([str(args.uv), "venv", "--offline", "--python", str(args.python), str(target)], env=env, check=True)
        python = target / "bin/python"
        subprocess.run([str(args.uv), "pip", "install", "--offline", "--no-index", "--no-deps", "--python", str(python), *wheels], env=env, check=True)
        if args.full_stack:
            requirements = [f"{name}=={version}" for name, version in CUA_VERSIONS.items()]
            subprocess.run([str(args.uv), "pip", "install", "--offline", "--no-deps", "--python", str(python), *requirements], env=env, check=True)
        subprocess.run([str(args.uv), "pip", "check", "--offline", "--python", str(python)], env=env, check=True)
        expected = VERSIONS | CUA_VERSIONS if args.full_stack else VERSIONS
        code = "import importlib.metadata as m,json,sys; print(json.dumps({n:m.version(n) for n in sys.argv[1:]}))"
        versions = subprocess.check_output([str(python), "-c", code, *expected], env=env, text=True)
        if json.loads(versions) != expected:
            raise AssertionError("installed versions differ from locked versions")
    print(f"{len(expected)} CUA packages installed offline with consistent metadata")


if __name__ == "__main__":
    main()
