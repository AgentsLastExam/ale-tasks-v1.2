"""Exercise WSI reconstruction with small synthetic inputs and fake transport."""

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock


MATERIALIZER = (
    Path(__file__).resolve().parents[3]
    / "tasks/health_medicine/wsi_tumor_localization_1/image/materialize_assets.py"
)


def sha(data):
    return hashlib.sha256(data).hexdigest()


class WsiMaterializerTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.task = self.root / "task"
        self.image = self.task / "image"
        self.image.mkdir(parents=True)
        (self.task / "verify").mkdir()
        (self.task / "oracle").mkdir()
        self.inputs = {
            "runtime_env/pyproject.toml": b"runtime",
            "tumor_001.tif": b"synthetic slide",
            "wsi_tools.py": b"helper",
        }
        self.reference = {"ground_truth.json": b"{}", "tumor_001.xml": b"<xml/>"}
        self.archive = b"synthetic archive"
        prediction = {"x": 1, "y": 2}
        self.trajectory = json.dumps(
            {"steps": [{"source": "agent", "message": json.dumps(prediction)}]}
        ).encode()
        manifest = {
            "version": 1,
            "inputs": {name: sha(data) for name, data in self.inputs.items()},
            "reference_archive_sha256": sha(self.archive),
            "reference_files": {name: sha(data) for name, data in self.reference.items()},
            "trajectory_sha256": sha(self.trajectory),
            "oracle_sha256": sha((json.dumps(prediction) + "\n").encode()),
        }
        (self.image / "asset-sources.json").write_text(json.dumps(manifest))
        self.input_dir = self.root / "cache"
        for name, data in self.inputs.items():
            path = self.input_dir / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)

        case = self

        class Archive:
            def __init__(self, path, password):
                assert Path(path).read_bytes() == case.archive
                assert password == "test password"

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def getnames(self):
                return list(case.reference)

            def extract(self, path, targets):
                for name in targets:
                    (Path(path) / name).write_bytes(case.reference[name])

        spec = importlib.util.spec_from_file_location("wsi_materializer_test", MATERIALIZER)
        self.module = importlib.util.module_from_spec(spec)
        with mock.patch.dict(sys.modules, {"py7zr": types.SimpleNamespace(SevenZipFile=Archive)}):
            spec.loader.exec_module(self.module)
        self.module.__file__ = str(self.image / "materialize_assets.py")
        self.downloaded = []
        real_run = subprocess.run

        def run(args, **kwargs):
            if args[0] != "gcloud":
                return real_run(args, **kwargs)
            uri = args[-1]
            self.downloaded.append(uri)
            if "/input/" in uri:
                data = self.inputs[uri.split("/input/", 1)[1]]
            elif uri.endswith("reference.7z"):
                data = self.archive
            elif uri.endswith("trajectory.json"):
                data = self.trajectory
            else:
                raise AssertionError(uri)
            kwargs["stdout"].write(data)
            return subprocess.CompletedProcess(args, 0)

        self.run = run

    def reconstruct(self, **env):
        variables = {"ALE_REFERENCE_ARCHIVE_PASSWORD": "test password", **env}
        with mock.patch.dict(os.environ, variables, clear=True), mock.patch.object(
            self.module.subprocess, "run", self.run
        ):
            self.module.main()

    def assert_assets(self):
        for name, data in self.inputs.items():
            self.assertEqual((self.image / "assets/input" / name).read_bytes(), data)
        for name, data in self.reference.items():
            self.assertEqual((self.task / "verify/assets" / name).read_bytes(), data)
            self.assertFalse((self.image / "assets" / name).exists())
        self.assertEqual(
            json.loads((self.task / "oracle/assets/prediction.json").read_text()),
            {"x": 1, "y": 2},
        )

    def assert_no_assets(self):
        self.assertFalse(
            any((self.task / part / "assets").exists() for part in ("image", "verify", "oracle"))
        )

    def test_default_download(self):
        self.reconstruct()
        self.assert_assets()
        self.assertEqual(len(self.downloaded), 5)

    def test_local_copy_and_hardlink(self):
        for link in (False, True):
            with self.subTest(link=link):
                if link:
                    # A new task copy avoids overwriting a prior result.
                    for part in ("image", "verify", "oracle"):
                        shutil.rmtree(self.task / part / "assets")
                self.downloaded.clear()
                self.reconstruct(
                    ALE_V11_WSI_INPUT_DIR=str(self.input_dir),
                    ALE_V11_WSI_LINK_INPUTS=str(int(link)),
                )
                self.assert_assets()
                source = self.input_dir / "tumor_001.tif"
                staged = self.image / "assets/input/tumor_001.tif"
                self.assertEqual(source.samefile(staged), link)
                self.assertEqual(len(self.downloaded), 2)

    def test_bad_cache_and_symlinks_leave_no_assets(self):
        path = self.input_dir / "tumor_001.tif"
        path.write_bytes(b"corrupt")
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            self.reconstruct(ALE_V11_WSI_INPUT_DIR=str(self.input_dir), ALE_V11_WSI_LINK_INPUTS="1")
        self.assert_no_assets()
        path.unlink()
        path.symlink_to(self.input_dir / "wsi_tools.py")
        with self.assertRaisesRegex(ValueError, "symlink"):
            self.reconstruct(ALE_V11_WSI_INPUT_DIR=str(self.input_dir), ALE_V11_WSI_LINK_INPUTS="1")
        self.assert_no_assets()

    def test_symlinked_parent_is_rejected(self):
        runtime = self.input_dir / "runtime_env"
        runtime.rename(self.root / "runtime")
        runtime.symlink_to(self.root / "runtime", target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "symlink"):
            self.reconstruct(ALE_V11_WSI_INPUT_DIR=str(self.input_dir), ALE_V11_WSI_LINK_INPUTS="1")
        self.assert_no_assets()

    def test_link_without_cache_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "requires"):
            self.reconstruct(ALE_V11_WSI_LINK_INPUTS="1")
        self.assert_no_assets()


if __name__ == "__main__":
    unittest.main()
