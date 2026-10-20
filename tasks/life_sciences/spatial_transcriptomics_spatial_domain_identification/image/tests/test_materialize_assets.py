"""Exercise local source reuse without the large release inputs."""

import hashlib
import importlib.util
import json
import os
from pathlib import Path

import pytest


script = Path(__file__).resolve().parents[1] / "materialize_assets.py"
spec = importlib.util.spec_from_file_location("spatial_materializer", script)
materializer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(materializer)


def write(root, name, content, mode=0o644):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    path.chmod(mode)
    return hashlib.sha256(content).hexdigest()


def fixture(tmp_path, monkeypatch):
    source, target = tmp_path / "source", tmp_path / "target"
    image, reference = source / "image/assets", source / "verify/assets"
    slices = [(str(151500 + number), "7" if number < 8 else "5") for number in range(12)]
    config = "slice_id,subject_id,n_clusters\n" + "".join(
        f"{slice_id},subject,{clusters}\n" for slice_id, clusters in slices
    )
    release = {
        "input/data/slice_config.csv": write(image, "input/data/slice_config.csv", config.encode()),
        "input/data/tiny.txt": write(image, "input/data/tiny.txt", b"synthetic input\n"),
        "software/uv": write(image, "software/uv", b"#!/bin/sh\n", 0o755),
        "software/python3.12": write(image, "software/python3.12", b"#!/bin/sh\n", 0o755),
    }
    references = {}
    for slice_id, _ in slices:
        name = f"manual_annotations/{slice_id}_manual_annotations.tsv"
        references[name] = write(reference, name, b"barcode\tlayer\nspot1\tL1\nspot2\tNA\n")
    (target / "image").mkdir(parents=True)
    (target / "verify").mkdir()
    (target / "oracle").mkdir()
    (target / "oracle/fixture-umap.csv").write_text("synthetic umap\n")
    (target / "oracle/fixture-overlay.png").write_bytes(b"synthetic overlay")
    manifest = {"version": 1, "task": target.name, "release_files": release, "reference_files": references}
    (target / "image/asset-sources.json").write_text(json.dumps(manifest))
    monkeypatch.setattr(materializer, "__file__", str(target / "image/materialize_assets.py"))
    monkeypatch.setenv("ALE_V11_SPATIAL_ASSET_SOURCE", str(source))
    monkeypatch.delenv("ALE_REFERENCE_ARCHIVE_PASSWORD", raising=False)
    return source, target


def test_reuses_verified_assets_and_regenerates_oracle(tmp_path, monkeypatch):
    source, target = fixture(tmp_path, monkeypatch)
    materializer.main()
    for name in ("input/data/tiny.txt", "software/uv", "software/python3.12"):
        original = source / "image/assets" / name
        linked = target / "image/assets" / name
        assert os.stat(original).st_ino == os.stat(linked).st_ino
        assert original.read_bytes() == linked.read_bytes()
    source_ref = source / "verify/assets/manual_annotations/151500_manual_annotations.tsv"
    target_ref = target / "verify/assets/manual_annotations/151500_manual_annotations.tsv"
    assert os.stat(source_ref).st_ino == os.stat(target_ref).st_ino
    assert (target / "oracle/assets/per_slice/151500_labels.csv").read_text().splitlines() == [
        "barcode,predicted_label", "spot1,L1", "spot2,L1"
    ]
    assert (target / "oracle/assets/per_slice/151508_labels.csv").read_text().splitlines()[-1] == "spot2,L3"
    assert len(list((target / "oracle/assets/per_slice").glob("*_labels.csv"))) == 12
    assert not (target / "image/assets/manual_annotations").exists()


@pytest.mark.parametrize("problem", ["corrupt", "extra", "symlink", "mode"])
def test_invalid_source_is_rejected_without_publishing_roots(tmp_path, monkeypatch, problem):
    source, target = fixture(tmp_path, monkeypatch)
    image = source / "image/assets"
    if problem == "corrupt":
        (image / "input/data/tiny.txt").write_text("changed")
    elif problem == "extra":
        (image / "input/data/extra.txt").write_text("extra")
    elif problem == "symlink":
        path = image / "input/data/tiny.txt"
        path.unlink()
        path.symlink_to("slice_config.csv")
    else:
        (image / "software/uv").chmod(0o644)
    with pytest.raises(ValueError):
        materializer.main()
    assert all(not (target / stage / "assets").exists() for stage in ("image", "verify", "oracle"))
