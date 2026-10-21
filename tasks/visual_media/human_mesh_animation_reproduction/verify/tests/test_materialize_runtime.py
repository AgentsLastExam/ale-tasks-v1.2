import hashlib
import importlib.util
from pathlib import Path
import tempfile
import unittest
import zipfile

SPEC = importlib.util.spec_from_file_location('humanmesh_runtime', Path(__file__).resolve().parents[1] / 'materialize_runtime.py')
RUNTIME = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(RUNTIME)


class RuntimeTest(unittest.TestCase):
    def test_reproducible_and_verified(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            wheel = root / 'example.whl'
            with zipfile.ZipFile(wheel, 'w') as archive:
                archive.writestr('example/__init__.py', b'pass\n')
            sources = {wheel.name: (hashlib.sha256(wheel.read_bytes()).hexdigest(), '')}
            paths = RUNTIME.checked_sources(root, sources)
            a, b = root / 'a.zip', root / 'b.zip'
            RUNTIME.build(paths, a)
            RUNTIME.build(paths, b)
            self.assertEqual(a.read_bytes(), b.read_bytes())
            with zipfile.ZipFile(a) as result:
                self.assertEqual(result.read('python_pkgs/example/__init__.py'), b'pass\n')
            with self.assertRaises(FileExistsError):
                RUNTIME.build(paths, a)
            wheel.write_bytes(b'corrupt')
            with self.assertRaises(ValueError):
                RUNTIME.checked_sources(root, sources)

    def test_unsafe_and_duplicate_paths_fail(self):
        for names in (['../escape'], ['a.py', 'A.py'], ['bad.data/scripts/tool']):
            with self.subTest(names=names), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                wheel = root / 'example.whl'
                with zipfile.ZipFile(wheel, 'w') as archive:
                    for name in names:
                        archive.writestr(name, b'data')
                output = root / 'output.zip'
                with self.assertRaises(ValueError):
                    RUNTIME.build([wheel], output)
                self.assertFalse(output.exists())


if __name__ == '__main__':
    unittest.main()
