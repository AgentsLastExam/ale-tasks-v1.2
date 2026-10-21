"""Existing destinations must be preserved before reading a reference archive."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / 'materialize_assets.py'
SPEC = importlib.util.spec_from_file_location('humanmesh_materializer', SCRIPT)
MATERIALIZER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MATERIALIZER)


class ExistingAssetsTest(unittest.TestCase):
    def test_each_existing_destination_is_rejected_before_archive_access(self):
        for name in MATERIALIZER.ASSETS:
            for dangling in (False, True):
                with self.subTest(path=name, dangling=dangling), tempfile.TemporaryDirectory() as tmp:
                    destination = Path(tmp)
                    target = destination / name
                    target.parent.mkdir(parents=True)
                    if dangling:
                        target.symlink_to('missing-target')
                    else:
                        target.write_bytes(b'preserve')
                    with patch.object(MATERIALIZER, 'digest', side_effect=AssertionError('archive accessed')):
                        with self.assertRaises(FileExistsError):
                            MATERIALIZER.materialize(destination / 'missing.7z', destination, '7z', 'unused')
                    self.assertTrue(target.is_symlink() if dangling else target.read_bytes() == b'preserve')


if __name__ == '__main__':
    unittest.main()
