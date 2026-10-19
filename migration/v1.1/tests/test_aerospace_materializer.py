"""Exercise low-thrust staging without downloading or exposing release assets."""

import hashlib
import importlib.util
import json
import os
from pathlib import Path

import py7zr

repo = Path(__file__).resolve().parents[3]
materializer = (
    repo
    / "tasks/engineering/aerospace_low_thrust_trajectory/image/materialize_assets.py"
)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def test_single_and_shared_payloads(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location(
        "aerospace_materializer_probe", materializer
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    image = tmp_path / "task/image"
    image.mkdir(parents=True)
    (image.parent / "verify").mkdir()
    (image.parent / "oracle").mkdir()
    monkeypatch.setattr(module, "__file__", str(image / "materialize_assets.py"))
    monkeypatch.setenv("ALE_REFERENCE_ARCHIVE_PASSWORD", "synthetic-password")

    archive = tmp_path / "reference.7z"
    with py7zr.SevenZipFile(archive, "w", password="synthetic-password") as writer:
        writer.writestr(b"protected fixture", "reference.bin")
    remote = {
        module.RELEASE + "single": b"one payload",
        module.RELEASE + "shared": b"shared payload",
        module.RELEASE + "reference.7z": archive.read_bytes(),
    }

    def asset(source, destination, **kwargs):
        return {
            "source": source,
            "sha256": sha256(remote[source]),
            "destination": destination,
            **kwargs,
        }

    single = module.RELEASE + "single"
    shared = module.RELEASE + "shared"
    hidden = module.RELEASE + "reference.7z"
    assets = [
        asset(single, "image/assets/input/single.bin", executable=True),
        asset(shared, "image/assets/input/shared.bin"),
        asset(shared, "verify/assets/shared.bin"),
        asset(
            hidden,
            "verify/assets/reference.bin",
            format="7z",
            member="reference.bin",
            output_sha256=sha256(b"protected fixture"),
        ),
        asset(
            hidden,
            "oracle/assets/reference.bin",
            format="7z",
            member="reference.bin",
            output_sha256=sha256(b"protected fixture"),
        ),
    ]
    (image / "asset-sources.json").write_text(
        json.dumps({"version": 1, "assets": assets})
    )

    def fake_gcloud(argv, *, stdout, check):
        assert argv[:3] == ["gcloud", "storage", "cat"] and check
        stdout.write(remote[argv[3]])

    monkeypatch.setattr(module.subprocess, "run", fake_gcloud)
    real_replace = os.replace
    moved_assets = []

    def record_replace(source, target):
        if Path(source).parent.name in {"downloads", "reference"}:
            moved_assets.append(
                Path(target).relative_to(Path(target).parents[2]).as_posix()
            )
        real_replace(source, target)

    monkeypatch.setattr(module.os, "replace", record_replace)
    module.main()

    root = image.parent
    single_path = root / "image/assets/input/single.bin"
    first = root / "image/assets/input/shared.bin"
    second = root / "verify/assets/shared.bin"
    hidden_first = root / "verify/assets/reference.bin"
    hidden_second = root / "oracle/assets/reference.bin"
    assert single_path.read_bytes() == remote[single]
    assert single_path.stat().st_mode & 0o111
    assert first.read_bytes() == second.read_bytes() == remote[shared]
    assert first.stat().st_ino != second.stat().st_ino
    assert (
        hidden_first.read_bytes() == hidden_second.read_bytes() == b"protected fixture"
    )
    assert hidden_first.stat().st_ino != hidden_second.stat().st_ino
    assert moved_assets == [
        "assets/input/single.bin",
        "verify/assets/shared.bin",
        "oracle/assets/reference.bin",
    ]
    assert not list(root.glob(".aerospace-assets-*"))
