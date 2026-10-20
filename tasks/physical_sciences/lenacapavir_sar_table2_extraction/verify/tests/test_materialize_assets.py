"""The materializer must never overwrite existing task assets."""
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / 'materialize_assets.py'
SPEC = importlib.util.spec_from_file_location('lenacapavir_materializer', SCRIPT)
MATERIALIZER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MATERIALIZER)


class ExistingAssetsTest(unittest.TestCase):
    def test_each_existing_destination_is_rejected_before_archive_access(self):
        for rel in MATERIALIZER.ASSET_PATHS:
            for dangling in (False, True):
                with self.subTest(path=rel, dangling=dangling), tempfile.TemporaryDirectory() as tmp:
                    destination = Path(tmp)
                    target = destination / rel
                    target.parent.mkdir(parents=True)
                    if dangling:
                        target.symlink_to('missing-target')
                    else:
                        target.write_bytes(b'preserve this asset')
                    with patch.object(MATERIALIZER, 'digest_file', side_effect=AssertionError('archive accessed')):
                        with self.assertRaises(FileExistsError):
                            MATERIALIZER.materialize(destination / 'missing.7z', destination, '7z', 'unused')
                    if dangling:
                        self.assertTrue(target.is_symlink())
                    else:
                        self.assertEqual(target.read_bytes(), b'preserve this asset')


if __name__ == '__main__':
    unittest.main()
