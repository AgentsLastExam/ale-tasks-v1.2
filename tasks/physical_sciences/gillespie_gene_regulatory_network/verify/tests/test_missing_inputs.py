"""Check missing input behavior preserved from the v1.1 entrypoint."""

import importlib.util
import json
import sys
from pathlib import Path

TASK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TASK / "verify"))
spec = importlib.util.spec_from_file_location("gillespie_verify", TASK / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)


def test_missing_reference_returns_zero(tmp_path, monkeypatch):
    monkeypatch.setattr(verify, "REFERENCE", tmp_path / "missing")
    monkeypatch.setattr(verify, "OUTPUT", tmp_path / "output")
    monkeypatch.setenv("ALE_VERIFICATION_PATH", str(tmp_path / "verification.json"))
    monkeypatch.setenv("ALE_VERDICT_PATH", str(tmp_path / "rewards.json"))

    verify.main()

    assert json.loads((tmp_path / "rewards.json").read_text())["rewards"]["overall"] == 0.0
