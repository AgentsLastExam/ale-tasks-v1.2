import hashlib
import importlib.util
import io
import json
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('sap_fetch', Path(__file__).resolve().parents[1] / 'fetch-r-sources.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
data = b'locked archive'
sha = hashlib.sha256(data).hexdigest()
url = 'https://packagemanager.posit.co/cran/test.tar.gz'


class Opener:
    def __init__(self, outcomes): self.outcomes = outcomes
    def open(self, request, timeout):
        result = self.outcomes.pop(0)
        if isinstance(result, Exception): raise result
        return io.BytesIO(result)


class FetchTests(unittest.TestCase):
    def test_transient_retry_and_hash(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'test.tar.gz'
            err = urllib.error.HTTPError(url, 503, 'temporary', {}, None)
            with patch.object(module.urllib.request, 'build_opener', return_value=Opener([err, data])), patch.object(module.time, 'sleep') as sleep:
                module.fetch((url, sha, path))
            self.assertEqual(path.read_bytes(), data)
            self.assertFalse(path.with_name(path.name + '.part').exists())
            sleep.assert_called_once_with(1)

    def test_bad_hash_never_creates_output(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'test.tar.gz'
            with patch.object(module.urllib.request, 'build_opener', return_value=Opener([data])), self.assertRaises(ValueError):
                module.fetch((url, '0'*64, path))
            self.assertEqual(list(Path(d).iterdir()), [])

    def test_url_rules_and_signed_release_redirect(self):
        module.check_url(url)
        module.check_url('https://release-assets.githubusercontent.com/file?signature=abc', redirect=True)
        for bad in ('https://evil.invalid/file', 'https://packagemanager.posit.co/file?x=y', 'http://packagemanager.posit.co/file'):
            with self.subTest(url=bad), self.assertRaises(ValueError): module.check_url(bad)
        with self.assertRaises(ValueError): module.check_url('https://release-assets.githubusercontent.com/file?signature=abc')

    def test_complete_inventory(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            lock = {'packages': [{'name': 'Pkg'+str(i), 'version':'1.0', 'source':url, 'sha256':sha} for i in range(72)]}
            static = {'v8_static': {'filename':'v8-rocky-8-amd64.tar.gz', 'source':'https://github.com/jeroen/build-v8-static/releases/download/12.4.254.21/v8-rocky-8-amd64.tar.gz', 'sha256':sha}}
            (root/'lock').write_text(json.dumps(lock))
            (root/'static').write_text(json.dumps(static))
            def fake(job): job[2].write_bytes(data)
            with patch.object(sys, 'argv', ['fetcher', str(root/'lock'), str(root/'static'), str(root/'sources')]), patch.object(module, 'fetch', side_effect=fake):
                module.main()
            self.assertEqual(len(list((root/'sources/r-src').iterdir())), 72)
            self.assertEqual((root/'sources/v8/v8-rocky-8-amd64.tar.gz').read_bytes(), data)

if __name__ == '__main__': unittest.main()
