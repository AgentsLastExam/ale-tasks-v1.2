import hashlib
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('materialize_oracle', Path(__file__).with_name('materialize_assets.py'))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class MaterializeTest(unittest.TestCase):
    def test_verified_local_source_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'source'
            source.mkdir()
            (source / 'example').write_bytes(b'fixture')
            manifest = {'example': ('1', 7, hashlib.sha256(b'fixture').hexdigest())}
            with patch.object(module, 'FILES', manifest):
                module.materialize(root / 'assets', source)
                self.assertEqual((root / 'assets/example').read_bytes(), b'fixture')
                with self.assertRaises(FileExistsError):
                    module.materialize(root / 'assets', source)
                (source / 'example').write_bytes(b'bad')
                with self.assertRaises(ValueError):
                    module.materialize(root / 'failed', source)
                self.assertFalse((root / 'failed').exists())


if __name__ == '__main__':
    unittest.main()
