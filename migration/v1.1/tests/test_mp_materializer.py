"""Exercise MP checkpoint staging without downloading the release."""

import hashlib
import importlib.util
import json
import os
from pathlib import Path

import py7zr

repo = Path(__file__).resolve().parents[3]
materializer = (
    repo
    / "tasks/computing_math/mp_checkpoint_consolidation_v2/image/materialize_assets.py"
)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def test_single_and_shared_payloads(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("mp_materializer_probe", materializer)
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
    moved_downloads = []

    def record_replace(source, target):
        if Path(source).parent.name == "downloads":
            moved_downloads.append(Path(target).name)
        real_replace(source, target)

    monkeypatch.setattr(module.os, "replace", record_replace)
    module.main()

    root = image.parent
    first = root / "image/assets/input/shared.bin"
    second = root / "verify/assets/shared.bin"
    assert (root / "image/assets/input/single.bin").read_bytes() == remote[single]
    assert (root / "image/assets/input/single.bin").stat().st_mode & 0o111
    assert first.read_bytes() == second.read_bytes() == remote[shared]
    assert first.stat().st_ino != second.stat().st_ino
    assert (root / "verify/assets/reference.bin").read_bytes() == b"protected fixture"
    assert (root / "oracle/assets/reference.bin").read_bytes() == b"protected fixture"
    assert moved_downloads == ["single.bin"]
    assert not list(root.glob(".checkpoint-assets-*"))
