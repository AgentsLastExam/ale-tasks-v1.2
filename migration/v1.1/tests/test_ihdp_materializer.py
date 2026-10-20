"""Exercise IHDP asset staging without downloading protected data."""

import hashlib
import importlib.util
import json
from collections import Counter
from pathlib import Path

import py7zr
import pytest

MATERIALIZER = (
    Path(__file__).resolve().parents[3]
    / "tasks/health_medicine/causal_ihdp_ite_estimation_6a_v1/image/materialize_assets.py"
)


def digest(data):
    return hashlib.sha256(data).hexdigest()


@pytest.fixture
def staged(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("ihdp_materializer_probe", MATERIALIZER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    image = tmp_path / "task/image"
    image.mkdir(parents=True)
    for stage in ("verify", "oracle"):
        (image.parent / stage).mkdir()
    monkeypatch.setattr(module, "__file__", str(image / "materialize_assets.py"))
    monkeypatch.setenv("ALE_REFERENCE_ARCHIVE_PASSWORD", "synthetic-password")

    archive = tmp_path / "reference.7z"
    with py7zr.SevenZipFile(archive, "w", password="synthetic-password") as writer:
        writer.writestr(b"protected gold", "gold.csv")
        writer.writestr(b"protected test", "hidden.csv")
    prefix = module.SOURCE_PREFIX
    objects = {
        prefix + "input.csv": b"visible input",
        prefix + "tool.sh": b"#!/bin/sh\n",
        prefix + "reference.7z": archive.read_bytes(),
    }
    calls = Counter()

    def asset(name, destination, **extra):
        source = prefix + name
        return {
            "source": source,
            "sha256": digest(objects[source]),
            "destination": destination,
            **extra,
        }

    assets = [
        asset("input.csv", "image/assets/input/input.csv"),
        asset("tool.sh", "image/assets/software/tool.sh", executable=True),
        asset(
            "reference.7z",
            "verify/assets/reference/gold.csv",
            format="7z",
            member="gold.csv",
            output_sha256=digest(b"protected gold"),
        ),
        asset(
            "reference.7z",
            "oracle/assets/gold.csv",
            format="7z",
            member="gold.csv",
            output_sha256=digest(b"protected gold"),
        ),
        asset(
            "reference.7z",
            "verify/assets/reference/hidden.csv",
            format="7z",
            member="hidden.csv",
            output_sha256=digest(b"protected test"),
        ),
    ]

    def fake_gcloud(argv, *, stdout, check):
        assert argv[:3] == ["gcloud", "storage", "cat"] and check
        calls[argv[3]] += 1
        stdout.write(objects[argv[3]])

    monkeypatch.setattr(module.subprocess, "run", fake_gcloud)
    return module, image, assets, calls


def run(staged):
    module, image, assets, calls = staged
    (image / "asset-sources.json").write_text(json.dumps({"version": 1, "assets": assets}))
    module.main()
    return image.parent, calls


def test_stages_shared_reference_and_preserves_executable(staged):
    root, calls = run(staged)
    assert (root / "image/assets/input/input.csv").read_bytes() == b"visible input"
    assert (root / "image/assets/software/tool.sh").stat().st_mode & 0o111
    assert (root / "verify/assets/reference/gold.csv").read_bytes() == b"protected gold"
    assert (root / "oracle/assets/gold.csv").read_bytes() == b"protected gold"
    assert (root / "verify/assets/reference/hidden.csv").read_bytes() == b"protected test"
    assert not (root / "image/assets/reference").exists()
    assert calls[staged[0].SOURCE_PREFIX + "reference.7z"] == 1


@pytest.mark.parametrize("change", ["path", "duplicate", "member", "digest", "format"])
def test_rejects_invalid_assets_without_publishing_partial_stages(staged, change):
    _, image, assets, _ = staged
    if change == "path":
        assets[0]["destination"] = "image/assets/../escape"
    elif change == "duplicate":
        assets[1]["destination"] = assets[0]["destination"]
    elif change == "member":
        assets[2]["member"] = "../escape"
    elif change == "digest":
        assets[2]["output_sha256"] = "0" * 64
    else:
        assets[0]["format"] = "tar.gz"
    with pytest.raises(ValueError):
        run(staged)
    assert all(
        not (image.parent / stage / "assets").exists() for stage in ("image", "verify", "oracle")
    )
