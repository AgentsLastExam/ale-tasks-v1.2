"""Synthetic checks only; never point these tests at a VM image."""

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1]
SCRIPT = BASE / "runtime/slim_linux_task_tree.py"
INVENTORY = BASE / "inventory.json"
spec = importlib.util.spec_from_file_location("slim_linux", SCRIPT)
slim = importlib.util.module_from_spec(spec)
spec.loader.exec_module(slim)


class SlimLinuxTaskTreeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.tree = self.root / "task-tree"
        self.tree.mkdir()
        self.tasks = slim.inventory_tasks(INVENTORY)
        self.linux = sorted(k for k, v in self.tasks.items() if v == "linux-vm")
        self.docker = next(k for k, v in self.tasks.items() if v == "docker")
        for name in (*self.linux, self.docker, "unknown_domain/unknown_task"):
            path = self.tree / name
            path.mkdir(parents=True, exist_ok=True)
            (path / "data").write_text(name)
        for name, paths in slim.REQUIRED_SOURCE_DIRS.items():
            for relative in paths:
                (self.tree / name / relative).mkdir(parents=True)

    def command(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--tree", str(self.tree), "--inventory", str(INVENTORY), *args],
            text=True, capture_output=True,
        )

    def test_default_plan_and_unknown_are_non_destructive(self):
        result = self.command()
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["missing_linux_tasks"], [])
        self.assertEqual(report["missing_linux_source_dirs"], [])
        actions = {entry["task"]: entry["action"] for entry in report["actions"]}
        self.assertEqual(actions[self.docker], "remove")
        self.assertEqual(actions["unknown_domain/unknown_task"], "retain")
        self.assertTrue((self.tree / self.docker / "data").exists())

    @unittest.skipUnless(slim.shutil.rmtree.avoids_symlink_attacks, "requires safe rmtree")
    def test_apply_removes_link_only_and_is_repeatable(self):
        outside = self.root / "outside"
        outside.mkdir()
        (outside / "protected").write_text("keep")
        (self.tree / self.docker / "external-link").symlink_to(outside, target_is_directory=True)
        result = self.command("--apply-disposable-tree", str(self.tree))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((self.tree / self.docker).exists())
        self.assertEqual((outside / "protected").read_text(), "keep")
        self.assertTrue((self.tree / "unknown_domain/unknown_task/data").is_file())
        self.assertEqual(self.command("--apply-disposable-tree", str(self.tree)).returncode, 0)

    def test_missing_linux_stops_apply_before_deletion(self):
        slim.shutil.rmtree(self.tree / self.linux[0])
        result = self.command("--apply-disposable-tree", str(self.tree))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(self.linux[0], json.loads(result.stdout)["missing_linux_tasks"])
        self.assertTrue((self.tree / self.docker / "data").is_file())

    def test_missing_setup_source_stops_apply_before_deletion(self):
        name = "computing_math/k8s_migration_1/base/input"
        slim.shutil.rmtree(self.tree / name)
        result = self.command("--apply-disposable-tree", str(self.tree))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(name, json.loads(result.stdout)["missing_linux_source_dirs"])
        self.assertTrue((self.tree / self.docker / "data").is_file())

    @unittest.skipUnless(slim.shutil.rmtree.avoids_symlink_attacks, "requires safe rmtree")
    def test_staged_supply_does_not_require_old_image_inputs(self):
        supply = self.tree / "business_finance/bpmn_supply_disruption_l3"
        self.assertFalse((supply / "base").exists())
        result = self.command("--apply-disposable-tree", str(self.tree))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["missing_linux_source_dirs"], [])
        self.assertTrue((supply / "data").is_file())
        self.assertFalse((self.tree / self.docker).exists())

    @unittest.skipUnless(slim.shutil.rmtree.avoids_symlink_attacks, "requires safe rmtree")
    def test_staged_scene2_keeps_software_without_old_image_inputs(self):
        scene = self.tree / "psychology_neuro/scene2_resample/base"
        self.assertFalse((scene / "input").exists())
        self.assertTrue((scene / "software").is_dir())
        result = self.command("--apply-disposable-tree", str(self.tree))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["missing_linux_source_dirs"], [])
        self.assertTrue((scene / "software").is_dir())
        self.assertFalse((self.tree / self.docker).exists())

    @unittest.skipUnless(slim.shutil.rmtree.avoids_symlink_attacks, "requires safe rmtree")
    def test_staged_k8s_keeps_inputs_without_old_image_software(self):
        k8s = self.tree / "computing_math/k8s_migration_1/base"
        self.assertFalse((k8s / "software").exists())
        self.assertTrue((k8s / "input").is_dir())
        result = self.command("--apply-disposable-tree", str(self.tree))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["missing_linux_source_dirs"], [])
        self.assertTrue((k8s / "input").is_dir())
        self.assertFalse((self.tree / self.docker).exists())

    def test_setup_source_symlink_to_removed_task_is_rejected(self):
        source = self.tree / "computing_math/k8s_migration_1/base/input"
        slim.shutil.rmtree(source)
        source.symlink_to(self.tree / self.docker, target_is_directory=True)
        result = self.command("--apply-disposable-tree", str(self.tree))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("setup source symlink requires manual review", result.stderr)
        self.assertTrue((self.tree / self.docker / "data").is_file())

    def test_task_root_symlink_and_wrong_confirmation_fail(self):
        path = self.tree / self.docker
        slim.shutil.rmtree(path)
        path.symlink_to(self.root, target_is_directory=True)
        self.assertNotEqual(self.command().returncode, 0)
        path.unlink()
        path.mkdir()
        self.assertNotEqual(self.command("--apply-disposable-tree", str(self.tree) + "/other").returncode, 0)
        self.assertTrue(path.is_dir())

    def test_same_device_bind_mount_is_rejected(self):
        target = self.tree / self.docker
        bound = target / "mounted"
        bound.mkdir()
        with patch.object(slim, "mountpoints", return_value={Path("/"), bound}):
            with self.assertRaisesRegex(ValueError, "mount at or below"):
                slim.plan(self.tree, self.tasks)
        self.assertTrue((target / "data").exists())

    def test_mountinfo_decodes_escaped_path(self):
        mountinfo = "1 0 0:1 / / rw - tmpfs tmpfs rw\n2 1 0:1 / /tmp/test\\040mount rw - tmpfs tmpfs rw\n"
        with patch.object(Path, "read_text", return_value=mountinfo):
            self.assertIn(Path("/tmp/test mount"), slim.mountpoints())

    def test_tree_with_parent_component_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "must not contain"):
            slim.plan(self.tree / ".." / self.tree.name, self.tasks)


if __name__ == "__main__":
    unittest.main()
