"""Check reward schemas through early-zero and simulated judged paths."""

import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

root = Path(__file__).resolve().parents[3]
verify_dir = root / "tasks/engineering/2d_drawings_to_3d_building_model/verify"
sys.path.insert(0, str(verify_dir))
spec = importlib.util.spec_from_file_location("building_verify", verify_dir / "verify.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

with tempfile.TemporaryDirectory(prefix="building-schema-") as directory:
    temp = Path(directory)
    output = temp / "output"
    reference = temp / "reference"
    output.mkdir()
    (reference / "reference_renders_linux").mkdir(parents=True)
    config = {
        "task_description": "Synthetic building schema probe",
        "judge_questions": list(module.CRITERION_VIEWS),
    }
    (reference / "eval_config.json").write_text(json.dumps(config))
    for name in module._load_config(reference / "eval_config.json")["view_names"]:
        (reference / "reference_renders_linux" / f"{name}.png").touch()

    def judge(verification, _kind, name, **_kwargs):
        return verification.check(name, module.CheckResult(1.0))

    def run(args, **_kwargs):
        if "validate_native.py" in args:
            Path(args[args.index("--report") + 1]).write_text('{"valid": true}')
        else:
            rendered = Path(args[args.index("--out") + 1])
            for name in module._load_config(reference / "eval_config.json")["view_names"]:
                (rendered / f"{name}.png").touch()
        return type("Completed", (), {"returncode": 0})()

    environment = {
        "ALE_VERIFICATION_PATH": str(temp / "verification.json"),
        "ALE_VERDICT_PATH": str(temp / "verdict.json"),
    }
    with patch.dict(os.environ, environment), patch.object(module, "OUTPUT", output), \
         patch.object(module, "REFERENCE", reference), patch.object(module.Verification, "judge", judge), \
         patch.object(module.subprocess, "run", run):
        module.main()
        missing = json.loads((temp / "verdict.json").read_text())["rewards"]
        (output / "model.obj").touch()
        (output / "model.blend").touch()
        module.main()
        judged = json.loads((temp / "verdict.json").read_text())["rewards"]
        (output / "bad.DWG").touch()
        module.main()
        forbidden = json.loads((temp / "verdict.json").read_text())["rewards"]
    names = {*(f"criterion_{i}" for i in range(1, 9)), "overall"}
    assert set(missing) == set(judged) == set(forbidden) == names
    assert set(missing.values()) == set(forbidden.values()) == {0.0}
    assert set(judged.values()) == {1.0}
    print("missing, forbidden DWG and simulated judged paths: identical reward names; scores 0, 0, 1")
