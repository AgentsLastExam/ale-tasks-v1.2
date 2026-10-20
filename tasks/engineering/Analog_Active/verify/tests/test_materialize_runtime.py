import hashlib
import importlib.util
import io
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path

spec = importlib.util.spec_from_file_location('materialize', Path(__file__).resolve().parents[1] / 'materialize_runtime.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class RuntimeTest(unittest.TestCase):
    def test_deterministic_pack_and_hash_checks(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            wheel = root / 'sample.whl'
            with zipfile.ZipFile(wheel, 'w') as archive:
                archive.writestr('sample/__init__.py', b'pass\n')
            sdist = root / module.SDIST
            with tarfile.open(sdist, 'w:gz') as archive:
                for name in module.SDIST_FILES:
                    info = tarfile.TarInfo(name)
                    info.size = 4
                    archive.addfile(info, io.BytesIO(b'test'))
            sources = {p.name: (hashlib.sha256(p.read_bytes()).hexdigest(), '') for p in (wheel, sdist)}
            paths = module.checked_sources(root, sources)
            first, second = root / 'first.zip', root / 'second.zip'
            module.build(paths, first)
            module.build(paths, second)
            self.assertEqual(first.read_bytes(), second.read_bytes())
            with zipfile.ZipFile(first) as archive:
                self.assertEqual(archive.read('python_pkgs/sample/__init__.py'), b'pass\n')
                self.assertEqual(archive.read('python_pkgs/ltspice/ltspice.py'), b'test')
                self.assertEqual(archive.read('python_pkgs/licenses/ltspice/LICENSE.txt'), b'test')
            with self.assertRaises(FileExistsError):
                module.build(paths, first)
            wheel.write_bytes(b'corrupt')
            with self.assertRaises(ValueError):
                module.checked_sources(root, sources)

    def test_unsafe_and_colliding_wheel_paths_fail_without_output(self):
        for names in (['../escape'], ['a.py', 'A.py'], ['bad.data/scripts/tool']):
            with self.subTest(names=names), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                wheel = root / 'fixture.whl'
                with zipfile.ZipFile(wheel, 'w') as archive:
                    for name in names:
                        archive.writestr(name, b'data')
                target = root / 'out.zip'
                with self.assertRaises(ValueError):
                    module.build([wheel], target)
                self.assertFalse(target.exists())

    def test_fonttools_manpage_install_path(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            wheel = root / 'fixture.whl'
            with zipfile.ZipFile(wheel, 'w') as archive:
                archive.writestr('fonttools-4.67.0.data/data/share/man/man1/ttx.1', b'manpage')
            output = root / 'out.zip'
            module.build([wheel], output)
            with zipfile.ZipFile(output) as archive:
                self.assertEqual(archive.read('python_pkgs/share/man/man1/ttx.1'), b'manpage')


if __name__ == '__main__':
    unittest.main()
