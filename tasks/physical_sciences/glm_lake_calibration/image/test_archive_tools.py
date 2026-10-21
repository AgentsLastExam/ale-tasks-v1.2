"""Small deterministic archive and unsafe-member regression tests."""
import hashlib
import io
import tarfile
import tempfile
import unittest
from pathlib import Path

import archive_tools as tools


class ArchiveTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root / "source"
        (self.source / "software").mkdir(parents=True)
        (self.source / "software/run").write_bytes(b"run")
        (self.source / "software/data").write_bytes(b"data")
        self.expected = {"software/run": hashlib.sha256(b"run").hexdigest(),
                         "software/data": hashlib.sha256(b"data").hexdigest()}
        self.executables = frozenset({"software/run"})

    def test_image_and_verifier_helpers_and_manifests_match(self):
        image = Path(__file__).resolve().parent
        verify = image.parent / "verify"
        for name in ("archive_tools.py", "release-file-sha256.json"):
            self.assertEqual((image / name).read_bytes(), (verify / name).read_bytes(), name)

    def test_stable_round_trip_and_refuses_overwrite(self):
        one, two = self.root / "one.tar", self.root / "two.tar"
        # Learn the synthetic expected hash using the same deterministic layout.
        with tarfile.open(one, "w", format=tarfile.PAX_FORMAT) as archive:
            for name in sorted(self.expected):
                source = self.source / name
                member = tarfile.TarInfo(name)
                member.size = source.stat().st_size
                member.mode = 0o755 if name in self.executables else 0o644
                member.uid = member.gid = member.mtime = 0
                member.uname = member.gname = ""
                with source.open("rb") as stream:
                    archive.addfile(member, stream)
        sha = tools.digest(one)
        tools.make_archive(self.source, two, self.expected, self.executables, sha, roots=("software",))
        self.assertEqual(one.read_bytes(), two.read_bytes())
        with self.assertRaises(FileExistsError):
            tools.make_archive(self.source, two, self.expected, self.executables, sha, roots=("software",))
        self.assertEqual(one.read_bytes(), two.read_bytes())
        tools.extract_archive(two, self.root / "output", self.expected, self.executables, sha)
        self.assertEqual((self.root / "output/software/run").read_bytes(), b"run")
        self.assertEqual((self.root / "output/software/run").stat().st_mode & 0o777, 0o755)

    def test_bad_hash_and_unexpected_input(self):
        archive = self.root / "archive"
        (self.source / "software/extra").write_bytes(b"x")
        with self.assertRaisesRegex(ValueError, "file set"):
            tools.make_archive(self.source, archive, self.expected, self.executables, "bad", roots=("software",))
        self.assertFalse(archive.exists())
        (self.source / "software/extra").unlink()
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            tools.make_archive(self.source, archive, self.expected, self.executables, "bad", roots=("software",))
        self.assertFalse(archive.exists())

    def test_rejects_traversal_links_duplicates_and_extra(self):
        for index, kind in enumerate(("traversal", "absolute", "symlink", "hardlink", "duplicate", "extra")):
            path = self.root / f"bad-{index}.tar"
            with tarfile.open(path, "w") as archive:
                names = ["software/run", "software/run"] if kind == "duplicate" else [
                    {"traversal": "../outside", "absolute": "/outside", "symlink": "software/run",
                     "hardlink": "software/run", "extra": "software/extra"}[kind]]
                for name in names:
                    member = tarfile.TarInfo(name)
                    member.mode = 0o755
                    if kind in ("symlink", "hardlink"):
                        member.type = tarfile.SYMTYPE if kind == "symlink" else tarfile.LNKTYPE
                        member.linkname = "/outside"
                        archive.addfile(member)
                    else:
                        member.size = 3
                        archive.addfile(member, io.BytesIO(b"run"))
            destination = self.root / f"out-{index}"
            with self.assertRaises(ValueError):
                tools.extract_archive(path, destination, self.expected, self.executables, tools.digest(path))
            self.assertFalse(destination.exists())


if __name__ == "__main__":
    unittest.main()
