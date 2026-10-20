"""Exercise interrupted archive downloads without network or Blender."""
import hashlib
import http.client
import importlib.util
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

IMAGE = Path(__file__).resolve().parents[1]
SOURCE = IMAGE / 'download_blender.py'
spec = importlib.util.spec_from_file_location('download_blender', SOURCE)
downloader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(downloader)


class Interrupted:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, size):
        raise http.client.IncompleteRead(b'partial', 42)


class DownloadTest(unittest.TestCase):
    def test_interrupted_mirror_falls_back(self):
        self.assertEqual(SOURCE.read_bytes(), (IMAGE.parent / 'verify/download_blender.py').read_bytes())
        payload = b'archive fixture'
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / 'blender.tar.xz'
            with patch.object(downloader, 'SHA256', hashlib.sha256(payload).hexdigest()), \
                 patch.object(downloader.urllib.request, 'urlopen', side_effect=[Interrupted(), io.BytesIO(payload)]) as fetch:
                downloader.download(target)
            self.assertEqual(fetch.call_count, 2)
            self.assertEqual(target.read_bytes(), payload)
            self.assertFalse(target.with_name(target.name + '.part').exists())

    def test_all_interrupted_mirrors_leave_no_partial(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / 'blender.tar.xz'
            with patch.object(downloader.urllib.request, 'urlopen', side_effect=[Interrupted(), Interrupted()]) as fetch:
                with self.assertRaises(RuntimeError):
                    downloader.download(target)
            self.assertEqual(fetch.call_count, 2)
            self.assertFalse(target.exists())
            self.assertFalse(target.with_name(target.name + '.part').exists())


if __name__ == '__main__':
    unittest.main()
