"""Build reference and partial-oracle assets from pinned original sources.

Set ALE_ONEPAGER_REFERENCE_ARCHIVE and ALE_REFERENCE_ARCHIVE_PASSWORD.
The copied reference output is a partial-credit fixture, not a full oracle.
The verifier dependencies are pinned CPython 3.12 Windows wheels from PyPI.
"""

import hashlib
import io
import os
import shutil
import tempfile
import urllib.request
import zipfile
from pathlib import Path

import py7zr

ARCHIVE_SHA256 = '842d40353c7c1e3d14fedb9832fc85c962e1a881c448f304e5c39363cb0204c2'
REFERENCES = {
    'edited_onepager.png': '328e436d65bd992372a9ee9b385434eda955092f50ba98b3d9d0df6c428d5493',
    'edited_onepager.pptx': '3f9cef32018046c4ab74bea97b91f27fec8058d998016a0216725f19d5533199',
    'edited_regions.json': '131c582a9727f4c0c8b128cd04823d24617feced186bbfbe574d9ba4c6762eae',
    'evaluation_thresholds.json': '47440ee75955d5cc1ea73bca0b90af51ff9a20788eaa02ff04ceaf6f41cd15c6',
    'expected_chart_data.json': 'cc61767d1b385cfb3cfe44fa2ae18badc3a106cbff8fe6078be5cf322921eaf4',
    'expected_numeric_fields.json': 'da17342471ec60d2f1aa3ed16fa9f97e72620b01ea1a2190b1d1b0eb1a30ceaf',
    'expected_text_fields.json': 'db628bac980e060fa85db1397e7edcde59058e0a5a69b887f694b75e4133e6bf',
    'source_manifest.json': '9c0f9b02dc6880e3f8996bc2f91fc10eca9c744f41b3d60427d2f6fd697486e8',
    'structural_constraints.json': 'e39a5166a1f2d7961922632a8a0408c71284082a14440618202e2f3bb2f42090',
}
WHEELS = (
    ('https://files.pythonhosted.org/packages/a6/84/fa11dad3404b7634aaab50733581ce11e5350383311ea7a7010f464c0170/numpy-2.1.3-cp312-cp312-win_amd64.whl',
     '0d30c543f02e84e92c4b1f415b7c6b5326cbe45ee7882b6b77db7195fb971e3a'),
    ('https://files.pythonhosted.org/packages/08/5c/2104299949b9d504baf3f4d35f73dbd14ef31bbd1ddc2c1b66a5b7dfda44/pillow-11.1.0-cp312-cp312-win_amd64.whl',
     'a697cd8ba0383bba3d2d3ada02b34ed268cb548b369943cd349007730c92bddf'),
)


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def make_packages(destination):
    with zipfile.ZipFile(destination, 'w', compression=zipfile.ZIP_DEFLATED) as output:
        seen = set()
        for url, expected in WHEELS:
            with urllib.request.urlopen(url, timeout=120) as response:
                wheel = response.read()
            if hashlib.sha256(wheel).hexdigest() != expected:
                raise ValueError('Dependency wheel SHA-256 mismatch')
            with zipfile.ZipFile(io.BytesIO(wheel)) as source:
                for info in source.infolist():
                    if info.is_dir():
                        continue
                    path = Path(info.filename)
                    if path.is_absolute() or '..' in path.parts or '\\' in info.filename:
                        raise ValueError('Unsafe wheel member')
                    name = 'python_pkgs/' + info.filename
                    if name in seen:
                        raise ValueError('Duplicate wheel member')
                    seen.add(name)
                    item = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
                    item.compress_type = zipfile.ZIP_DEFLATED
                    item.external_attr = 0o100644 << 16
                    output.writestr(item, source.read(info))


def main():
    task = Path(__file__).resolve().parent
    archive = Path(os.environ['ALE_ONEPAGER_REFERENCE_ARCHIVE']).resolve(strict=True)
    password = os.environ.get('ALE_REFERENCE_ARCHIVE_PASSWORD')
    if not password:
        raise ValueError('ALE_REFERENCE_ARCHIVE_PASSWORD is required')
    roots = [task / stage / 'assets' for stage in ('verify', 'oracle')]
    if any(path.exists() for path in roots):
        raise FileExistsError('Refusing to overwrite existing assets')
    if digest(archive) != ARCHIVE_SHA256:
        raise ValueError('Reference archive SHA-256 mismatch')
    with tempfile.TemporaryDirectory(prefix='.onepager-assets-', dir=task) as tmp:
        staging = Path(tmp)
        reference = staging / 'verify/assets/reference'
        reference.mkdir(parents=True)
        with py7zr.SevenZipFile(archive, password=password) as source:
            members = source.list()
            if (len(members) != len(REFERENCES)
                    or {m.filename for m in members} != set(REFERENCES)
                    or any(not m.is_file or m.is_directory for m in members)):
                raise ValueError('Unexpected archive members')
            source.extractall(path=reference)
        for name, expected in REFERENCES.items():
            if digest(reference / name) != expected:
                raise ValueError(f'Reference SHA-256 mismatch: {name}')
        oracle = staging / 'oracle/assets'
        oracle.mkdir(parents=True)
        for name in ('edited_onepager.png', 'edited_onepager.pptx'):
            shutil.copyfile(reference / name, oracle / name)
        make_packages(staging / 'verify/assets/python_pkgs.zip')
        for root in roots:
            os.replace(staging / root.relative_to(task), root)


if __name__ == '__main__':
    main()
