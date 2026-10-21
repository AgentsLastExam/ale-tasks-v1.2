"""Small offline checks for the annual-report archive reconstruction."""

import hashlib
import importlib.util
import json
import zipfile
from pathlib import Path

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / "runtime/package_ar_reports.py"
spec = importlib.util.spec_from_file_location("package_ar_reports", SCRIPT)
package_reports = importlib.util.module_from_spec(spec)
spec.loader.exec_module(package_reports)


@pytest.fixture
def reports(tmp_path):
    directory = tmp_path / "reports"
    directory.mkdir()
    contents = {"a.pdf": b"%PDF-a", "年报.pdf": b"%PDF-b"}
    manifest = {}
    for name, content in contents.items():
        (directory / name).write_bytes(content)
        manifest[name] = {
            "size": len(content),
            "hash": hashlib.md5(content, usedforsecurity=False).hexdigest(),
        }
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    return directory, contents, manifest, manifest_path


def test_archive_is_deterministic_and_round_trips(reports, tmp_path):
    directory, contents, _, manifest_path = reports
    first, second = tmp_path / "first.zip", tmp_path / "second.zip"
    package_reports.package(manifest_path, directory, first)
    package_reports.package(manifest_path, directory, second)
    assert first.read_bytes() == second.read_bytes()
    with zipfile.ZipFile(first) as archive:
        assert archive.namelist() == sorted(contents)
        for info in archive.infolist():
            assert info.flag_bits & 0x800
            assert info.compress_type == zipfile.ZIP_STORED
            assert archive.read(info) == contents[info.filename]


def test_hash_failure_removes_partial_archive(reports, tmp_path):
    directory, _, manifest, manifest_path = reports
    manifest["年报.pdf"]["hash"] = "0" * 32
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    output = tmp_path / "bad.zip"
    with pytest.raises(ValueError, match="size or MD5 mismatch"):
        package_reports.package(manifest_path, directory, output)
    assert not output.exists()


def test_rejects_colliding_names(reports, tmp_path):
    directory, _, manifest, manifest_path = reports
    manifest["A.pdf"] = manifest["a.pdf"]
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match="filename collision"):
        package_reports.package(manifest_path, directory, tmp_path / "output.zip")


def test_preserves_existing_output(reports, tmp_path):
    directory, _, _, manifest_path = reports
    output = tmp_path / "existing.zip"
    output.write_bytes(b"leave unchanged")
    with pytest.raises(FileExistsError):
        package_reports.package(manifest_path, directory, output)
    assert output.read_bytes() == b"leave unchanged"


@pytest.mark.parametrize("name", ["../a.pdf", "CON.pdf", "a?.pdf", "report.pdf "])
def test_rejects_unsafe_windows_names(name):
    with pytest.raises(ValueError, match="unsafe Windows filename"):
        package_reports.validate_name(name)
