"""Check WGS reconstruction and staging without downloading task data."""

import hashlib
import importlib.util
import json
import os
from pathlib import Path

import py7zr
import pytest

repo = Path(__file__).resolve().parents[3]
materializer = (
    repo / "tasks/life_sciences/WGS_Variant_Calling/image/materialize_assets.py"
)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def prepare(tmp_path, monkeypatch, *, corrupt_reference=False):
    spec = importlib.util.spec_from_file_location(
        "wgs_materializer_probe", materializer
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
    old_reference = tmp_path / "old-reference.bin"
    old_reference.write_bytes(b"private single")
    os.utime(old_reference, ns=(1_000_000_000, 1_000_000_000))
    with py7zr.SevenZipFile(archive, "w", password="synthetic-password") as writer:
        writer.write(old_reference, "single.bin")
        writer.writestr(b"private shared", "shared.bin")
    remote = {
        module.RELEASE + "single": b"one public payload",
        module.RELEASE + "shared": b"shared public payload",
        module.RELEASE + "reference.7z": archive.read_bytes(),
    }

    def asset(source, destination, **kwargs):
        return {
            "source": source,
            "sha256": digest(remote[source]),
            "destination": destination,
            **kwargs,
        }

    single = module.RELEASE + "single"
    shared = module.RELEASE + "shared"
    hidden = module.RELEASE + "reference.7z"
    private_hash = (
        digest(b"incorrect") if corrupt_reference else digest(b"private single")
    )
    assets = [
        asset(single, "image/assets/input/single.bin", executable=True),
        asset(shared, "image/assets/input/shared.bin"),
        asset(shared, "verify/assets/public-shared.bin"),
        asset(
            hidden,
            "verify/assets/single.bin",
            format="7z",
            member="single.bin",
            output_sha256=private_hash,
        ),
        asset(
            hidden,
            "verify/assets/shared.bin",
            format="7z",
            member="shared.bin",
            output_sha256=digest(b"private shared"),
        ),
        asset(
            hidden,
            "oracle/assets/shared.bin",
            format="7z",
            member="shared.bin",
            output_sha256=digest(b"private shared"),
        ),
    ]
    (image / "asset-sources.json").write_text(
        json.dumps({"version": 1, "assets": assets})
    )

    def fake_gcloud(argv, *, stdout, check):
        assert argv[:3] == ["gcloud", "storage", "cat"] and check
        stdout.write(remote[argv[3]])
        stdout.flush()
        # A moved source must not leak its old timestamp into the new output.
        os.utime(stdout.fileno(), ns=(1_000_000_000, 1_000_000_000))

    monkeypatch.setattr(module.subprocess, "run", fake_gcloud)
    return module, image.parent


def test_single_and_shared_assets_move_on_last_use(tmp_path, monkeypatch):
    module, root = prepare(tmp_path, monkeypatch)
    real_replace = os.replace
    moved = []

    def record_replace(source, target):
        source, target = Path(source), Path(target)
        if source.parent.name in {"downloads", "reference"}:
            moved.append(target.relative_to(root).as_posix())
        real_replace(source, target)

    monkeypatch.setattr(module.os, "replace", record_replace)
    old_mask = os.umask(0o077)
    try:
        module.main()
    finally:
        os.umask(old_mask)

    single = root / "image/assets/input/single.bin"
    public_a = root / "image/assets/input/shared.bin"
    public_b = root / "verify/assets/public-shared.bin"
    private = root / "verify/assets/single.bin"
    private_a = root / "verify/assets/shared.bin"
    private_b = root / "oracle/assets/shared.bin"
    assert single.read_bytes() == b"one public payload"
    assert single.stat().st_mode & 0o777 == 0o755
    assert single.stat().st_mtime_ns > 1_000_000_000
    assert public_a.read_bytes() == public_b.read_bytes() == b"shared public payload"
    assert public_a.stat().st_ino != public_b.stat().st_ino
    assert public_b.stat().st_mtime_ns > 1_000_000_000
    assert private.read_bytes() == b"private single"
    assert private.stat().st_mtime_ns > 1_000_000_000
    assert private_a.read_bytes() == private_b.read_bytes() == b"private shared"
    assert private_a.stat().st_ino != private_b.stat().st_ino
    for path in (public_a, public_b, private, private_a, private_b):
        assert path.stat().st_mode & 0o777 == 0o600
    assert {Path(path).name for path in moved} == {
        "single.bin",
        "public-shared.bin",
        "shared.bin",
    }
    assert len(moved) == 4
    assert not list(root.glob(".wgs-assets-*"))


def test_reference_hash_failure_leaves_no_staged_assets(tmp_path, monkeypatch):
    module, root = prepare(tmp_path, monkeypatch, corrupt_reference=True)
    with pytest.raises(ValueError, match="SHA-256 mismatch for extracted asset"):
        module.main()
    assert not any(
        (root / stage / "assets").exists() for stage in ("image", "verify", "oracle")
    )
    assert not list(root.glob(".wgs-assets-*"))
