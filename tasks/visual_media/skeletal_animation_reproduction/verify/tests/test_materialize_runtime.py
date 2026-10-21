import hashlib
import importlib.util
from pathlib import Path
import zipfile

import pytest

MODULE = Path(__file__).resolve().parents[1] / 'materialize_runtime.py'
spec = importlib.util.spec_from_file_location('skeletal_runtime', MODULE)
runtime = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runtime)


def wheel(path, entries):
    with zipfile.ZipFile(path, 'w') as archive:
        for name, content in entries:
            archive.writestr(name, content)
    return path


def test_build_is_reproducible_and_preserves_members(tmp_path):
    first = wheel(tmp_path / 'one.whl', [('numpy/a.py', b'hello')])
    second = wheel(tmp_path / 'two.whl', [('PIL/a.py', b'world')])
    a, b = tmp_path / 'a.zip', tmp_path / 'b.zip'
    runtime.build([first, second], a)
    runtime.build([second, first], b)
    assert a.read_bytes() == b.read_bytes()
    with zipfile.ZipFile(a) as result:
        assert result.read('python_pkgs/numpy/a.py') == b'hello'
        assert result.read('python_pkgs/PIL/a.py') == b'world'
    with pytest.raises(FileExistsError):
        runtime.build([first], a)


@pytest.mark.parametrize('entries', [
    [('../escape.py', b'x')],
    [('PIL/a.py', b'x'), ('pil/A.py', b'y')],
    [('package.data/scripts/tool.exe', b'x')],
])
def test_rejects_unsafe_wheel_without_publishing(tmp_path, entries):
    source = wheel(tmp_path / 'bad.whl', entries)
    output = tmp_path / 'out.zip'
    with pytest.raises(ValueError):
        runtime.build([source], output)
    assert not output.exists()


def test_source_hash_and_ffmpeg_copy(tmp_path):
    source = tmp_path / 'ffmpeg.7z'
    source.write_bytes(b'ffmpeg source')
    sha = hashlib.sha256(source.read_bytes()).hexdigest()
    with pytest.raises(ValueError):
        runtime.checked_sources(tmp_path, {'ffmpeg.7z': ('0' * 64, '')})
    output = tmp_path / 'published.7z'
    with pytest.raises(ValueError):
        runtime.copy_ffmpeg(source, output, '0' * 64)
    assert not output.exists()
    runtime.copy_ffmpeg(source, output, sha)
    assert output.read_bytes() == source.read_bytes()
    with pytest.raises(FileExistsError):
        runtime.copy_ffmpeg(source, output, sha)
