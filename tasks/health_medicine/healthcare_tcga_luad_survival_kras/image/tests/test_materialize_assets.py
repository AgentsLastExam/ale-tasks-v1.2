"""Check reuse of partial, hash-verified R package caches."""

import hashlib
import importlib.util
import io
import sys
import types
from pathlib import Path
from unittest.mock import patch

import pytest


PATH = Path(__file__).resolve().parents[1] / 'materialize_assets.py'
spec = importlib.util.spec_from_file_location('tcga_materializer', PATH)
materializer = importlib.util.module_from_spec(spec)
# These cases exercise package retrieval, not 7z reference extraction.
with patch.dict(sys.modules, {'py7zr': types.ModuleType('py7zr')}):
    spec.loader.exec_module(materializer)

SOURCE = 'https://packagemanager.posit.co/cran/package.tar.gz'
DATA = b'validated package archive'
DIGEST = hashlib.sha256(DATA).hexdigest()


def test_cached_package_is_linked_and_verified(tmp_path, monkeypatch):
    cached, output = tmp_path / 'cached', tmp_path / 'output'
    cached.write_bytes(DATA)
    monkeypatch.setattr(materializer.urllib.request, 'urlopen', lambda *args, **kwargs: pytest.fail('downloaded cached package'))
    materializer.obtain(SOURCE, DIGEST, output, cached)
    assert output.read_bytes() == DATA
    assert output.stat().st_ino == cached.stat().st_ino


def test_missing_cache_entry_is_downloaded(tmp_path, monkeypatch):
    monkeypatch.setattr(materializer.urllib.request, 'urlopen', lambda *args, **kwargs: io.BytesIO(DATA))
    output = tmp_path / 'output'
    materializer.obtain(SOURCE, DIGEST, output, tmp_path / 'missing')
    assert output.read_bytes() == DATA


def test_corrupt_cache_entry_fails_without_network_fallback(tmp_path, monkeypatch):
    cached = tmp_path / 'cached'
    cached.write_bytes(b'corrupt')
    monkeypatch.setattr(materializer.urllib.request, 'urlopen', lambda *args, **kwargs: pytest.fail('downloaded corrupt cache entry'))
    with pytest.raises(ValueError, match='SHA-256 mismatch'):
        materializer.obtain(SOURCE, DIGEST, tmp_path / 'output', cached)
