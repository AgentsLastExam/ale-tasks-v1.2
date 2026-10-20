"""Exercise Blender archive verification and mirror fallback without network access."""
import hashlib
import importlib.util
import io
import json
import tempfile
from pathlib import Path
from unittest.mock import patch

root = Path(__file__).resolve().parents[3] / 'tasks/engineering/2d_drawings_to_3d_building_model'
source = root / 'image/download_blender.py'
if source.read_bytes() != (root / 'verify/download_blender.py').read_bytes():
    raise AssertionError('Solver and verifier use different downloader code')
spec = importlib.util.spec_from_file_location('blender_download', source)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
assert module.SHA256 == json.loads((root / 'image/asset-sources.json').read_text())['blender_sha256']
valid = b'fixture Blender archive'
urls = []

def fetch(url, timeout):
    urls.append(url)
    return io.BytesIO(b'tampered' if len(urls) == 1 else valid)

with tempfile.TemporaryDirectory() as directory:
    destination = Path(directory) / 'blender.tar.xz'
    with patch.object(module, 'SHA256', hashlib.sha256(valid).hexdigest()), patch.object(module.urllib.request, 'urlopen', fetch):
        module.download(destination)
    assert len(urls) == 2 and destination.read_bytes() == valid
    assert not destination.with_name(destination.name + '.part').exists()
    try:
        module.download(destination)
    except FileExistsError:
        pass
    else:
        raise AssertionError('Existing archive was overwritten')
    destination.unlink()
    with patch.object(module, 'SHA256', '0' * 64), patch.object(module.urllib.request, 'urlopen', fetch):
        try:
            module.download(destination)
        except RuntimeError:
            pass
        else:
            raise AssertionError('Corrupt archives were accepted')
    assert not destination.exists() and not destination.with_name(destination.name + '.part').exists()
print('Blender download probe passed: fallback, hash checks and cleanup')
