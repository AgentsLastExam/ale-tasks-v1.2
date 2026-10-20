"""Check Linux VM entries invoke the interpreter selected by ALE."""

from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
TASKS = (
    "business_finance/bpmn_category_governance_restructuring_l3",
    "business_finance/bpmn_supply_disruption_l3",
    "computing_math/k8s_migration_1",
    "engineering/cailian_road_highway_alignment_2",
    "engineering/gcode",
    "engineering/inner_support_elevation_optimization",
    "engineering/openroad_sky130_ibex_pnr_signoff",
    "psychology_neuro/scene2_resample",
)


class LinuxVmVerifyEntryTest(unittest.TestCase):
    def test_entries_use_selected_interpreter_and_require_it(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bin_dir = root / "bin"
            bin_dir.mkdir()
            # k8s prepares Helm in a guest path; intercept its commands in this probe.
            for name in ("mkdir", "cp"):
                path = bin_dir / name
                path.write_text("#!/bin/sh\nexit 0\n")
                path.chmod(0o755)
            selected = bin_dir / "selected-python"
            selected.write_text('#!/bin/sh\nprintf "%s" "$*" > "$PROBE_RESULT"\n')
            selected.chmod(0o755)
            result = root / "result"
            env = {
                **os.environ,
                "PATH": f"{bin_dir}:/usr/bin:/bin",
                "ALE_VERIFY_PYTHON": str(selected),
                "PROBE_RESULT": str(result),
            }
            for task in TASKS:
                with self.subTest(task=task):
                    entry = ROOT / "tasks" / task / "verify/run.sh"
                    subprocess.run(["/bin/bash", "-n", str(entry)], check=True)
                    subprocess.run(["/bin/bash", str(entry)], cwd=root, env=env, check=True)
                    self.assertEqual(result.read_text(), "verify.py")
                    result.unlink()
                    without_selection = {k: v for k, v in env.items() if k != "ALE_VERIFY_PYTHON"}
                    completed = subprocess.run(
                        ["/bin/bash", str(entry)], cwd=root, env=without_selection,
                        capture_output=True, text=True, check=False,
                    )
                    self.assertNotEqual(completed.returncode, 0)
                    self.assertIn("ALE did not select a verifier Python", completed.stderr)
                    self.assertFalse(result.exists())


if __name__ == "__main__":
    unittest.main()
