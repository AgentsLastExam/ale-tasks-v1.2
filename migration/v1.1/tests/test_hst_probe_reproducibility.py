"""Check reproducibility and behavior of the HST reference-replay probe."""

import ast
import base64
import io
import subprocess
import sys
import zipfile
from pathlib import Path
from unittest.mock import patch


def test_reference_probe_is_reproducible_and_selects_requested_visit(tmp_path):
    repo = Path(__file__).resolve().parents[3]
    source = (
        repo / "tasks/physical_sciences/hst_acs_wfc_visit_reduction/image/materialize_assets.py"
    )
    tree = ast.parse(source.read_text())
    function = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "create_probe"
    )
    module = ast.Module(body=[function], type_ignores=[])
    ast.fix_missing_locations(module)
    namespace = {"Path": Path, "base64": base64, "io": io, "zipfile": zipfile}
    exec(compile(module, str(source), "exec"), namespace)

    references = tmp_path / "verify/assets/reference_outputs"
    expected = {"hidden_visit": b"hidden reference", "visible_visit": b"visible reference"}
    for side, visit in (("hidden", "hidden_visit"), ("visible", "visible_visit")):
        file = references / side / visit / "shifts.csv"
        file.parent.mkdir(parents=True)
        file.write_bytes(expected[visit])

    probe = tmp_path / "oracle/assets/reduce_visit.py"
    outputs = []
    for year in (2020, 2024):
        with patch.object(zipfile.time, "localtime", return_value=(year, 1, 1, 0, 0, 0, 0, 1, -1)):
            namespace["create_probe"](tmp_path)
        outputs.append(probe.read_bytes())
    assert outputs[0] == outputs[1]

    for visit, content in expected.items():
        input_dir, output_dir = tmp_path / (visit + "-input"), tmp_path / (visit + "-output")
        (input_dir / visit).mkdir(parents=True)
        subprocess.run(
            [sys.executable, str(probe), "--input", str(input_dir), "--output", str(output_dir)],
            check=True,
        )
        assert (output_dir / visit / "shifts.csv").read_bytes() == content
        assert {path.name for path in output_dir.iterdir()} == {visit}
