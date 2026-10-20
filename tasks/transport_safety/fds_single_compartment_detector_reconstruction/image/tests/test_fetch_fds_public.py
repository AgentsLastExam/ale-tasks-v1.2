import hashlib
import importlib.util
import io
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('fds_fetch',Path(__file__).resolve().parents[1] / 'fetch-fds-public.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)


def installer(path, entries):
    archive=io.BytesIO()
    with tarfile.open(fileobj=archive,mode='w:gz') as packed:
        for name,kind,data,mode in entries:
            item=tarfile.TarInfo(name);item.mode=mode;item.type=kind;item.size=len(data)
            packed.addfile(item,io.BytesIO(data) if item.isfile() else None)
    path.write_bytes(b'installer header\n__TARFILE_FOLLOWS__\n'+archive.getvalue())


class DistributionTests(unittest.TestCase):
    def test_extract_and_tree_digest(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); package=root/'installer'
            installer(package,[('.',tarfile.DIRTYPE,b'',0o755),('bin',tarfile.DIRTYPE,b'',0o755),('bin/fds',tarfile.REGTYPE,b'hello',0o755),('readme',tarfile.REGTYPE,b'world',0o644)])
            module.unpack(package,root/'dist')
            self.assertEqual((root/'dist/bin/fds').read_bytes(),b'hello')
            expected=hashlib.sha256()
            for name,data,flag in [('bin/fds',b'hello',b'x'),('readme',b'world',b'-')]:
                expected.update(name.encode()+b'\0'+flag+b'\0'+hashlib.sha256(data).digest())
            self.assertEqual(module.tree_digest(root/'dist'),(2,expected.hexdigest()))

    def test_rejects_unsafe_paths_and_links(self):
        for name,kind in [('../escape',tarfile.REGTYPE),('/absolute',tarfile.REGTYPE),('link',tarfile.SYMTYPE)]:
            with self.subTest(name=name),tempfile.TemporaryDirectory() as d:
                root=Path(d); package=root/'installer';installer(package,[(name,kind,b'',0o644)])
                with self.assertRaises(ValueError): module.unpack(package,root/'dist')

    def test_fetch_rejects_hash_mismatch(self):
        class Opener:
            def open(self,request,timeout):return io.BytesIO(b'bad archive')
        with tempfile.TemporaryDirectory() as d:
            dest=Path(d)/'data'
            with patch.object(module.urllib.request,'build_opener',return_value=Opener()),self.assertRaises(ValueError):
                module.fetch((module.FDS,'0'*64,dest))
            self.assertEqual(list(Path(d).iterdir()),[])

    def test_url_allowlist(self):
        module.check_url(module.FDS)
        module.check_url('https://release-assets.githubusercontent.com/a?signature=x',redirect=True)
        for url in ('https://evil.invalid/a','http://github.com/a','https://github.com/a?x=y','https://release-assets.githubusercontent.com/a'):
            with self.subTest(url=url),self.assertRaises(ValueError):module.check_url(url)


if __name__=='__main__':unittest.main()
