import importlib.util
import tempfile
import unittest
import zipfile
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "materialize_runtime.py"
spec = importlib.util.spec_from_file_location("materialize_runtime", SCRIPT)
runtime = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runtime)


class MaterializeRuntimeTest(unittest.TestCase):
    def test_pinned_source_hash_is_enforced(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "numpy-2.2.6-cp312-cp312-win_amd64.whl"
            source.write_bytes(b"not the pinned wheel")
            with self.assertRaisesRegex(ValueError, "incorrect cached source"):
                runtime.get_source(source.name, Path(tmp))

    def test_archive_rejects_traversal_and_case_collisions(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "input.zip"
            for names in (("../escape",), ("numpy/x", "numpy/X")):
                with zipfile.ZipFile(path, "w") as archive:
                    for name in names:
                        archive.writestr(name, b"x")
                with zipfile.ZipFile(path) as archive, self.assertRaises(ValueError):
                    runtime.safe_members(archive)

    def test_builds_deterministic_archives_with_expected_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            numpy, opencv, ffmpeg = (tmp / name for name in ("numpy.whl", "opencv.whl", "ffmpeg.zip"))
            for path, files in (
                (numpy, {"numpy/__init__.py": b"numpy"}),
                (opencv, {"cv2/__init__.py": b"opencv"}),
                (ffmpeg, {
                    "ffmpeg-9.0.2-essentials_build/bin/ffprobe.exe": b"ffprobe",
                    "ffmpeg-9.0.2-essentials_build/LICENSE": b"license",
                    "ffmpeg-9.0.2-essentials_build/README.txt": b"readme",
                }),
            ):
                with zipfile.ZipFile(path, "w") as archive:
                    for name, content in files.items():
                        archive.writestr(name, content)
            first, second = tmp / "first", tmp / "second"
            runtime.create_archives(numpy, opencv, ffmpeg, first)
            runtime.create_archives(numpy, opencv, ffmpeg, second)
            for name in ("python_pkgs.zip", "ffprobe.zip"):
                self.assertEqual((first / name).read_bytes(), (second / name).read_bytes())
            with zipfile.ZipFile(first / "python_pkgs.zip") as archive:
                self.assertEqual(archive.read("python_pkgs/numpy/__init__.py"), b"numpy")
                self.assertEqual(archive.read("python_pkgs/cv2/__init__.py"), b"opencv")
            with zipfile.ZipFile(first / "ffprobe.zip") as archive:
                self.assertEqual(archive.read("bin/ffprobe.exe"), b"ffprobe")
                self.assertEqual(archive.read("licenses/ffmpeg/LICENSE"), b"license")


if __name__ == "__main__":
    unittest.main()
