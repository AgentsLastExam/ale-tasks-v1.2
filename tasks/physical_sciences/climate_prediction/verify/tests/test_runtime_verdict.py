"""Exercise the original entrypoint's score parsing and ALE result transfer."""

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

VERIFY = Path(__file__).resolve().parents[1] / "verify.py"
spec = importlib.util.spec_from_file_location("climate_verify", VERIFY)
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)


@pytest.mark.parametrize(
    ("return_code", "stdout", "expected"),
    [
        (0, '{"score": 0.75}\n', 0.75),
        (0, 'progress\n{"score": 0.25}\n', 0.25),
        (1, '{"score": 0.75}\n', 0.0),
        (0, '', 0.0),
        (0, 'not json\n', 0.0),
        (0, '{}\n', 0.0),
        (0, '{"score": "bad"}\n', 0.0),
    ],
)
def test_verdict_transfer(tmp_path, monkeypatch, return_code, stdout, expected):
    monkeypatch.setattr(
        verify.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(returncode=return_code, stdout=stdout),
    )
    monkeypatch.setenv("ALE_VERIFICATION_PATH", str(tmp_path / "verification.json"))
    monkeypatch.setenv("ALE_VERDICT_PATH", str(tmp_path / "rewards.json"))
    verify.main()
    assert json.loads((tmp_path / "rewards.json").read_text())["rewards"]["overall"] == expected


def test_nonfinite_metric_keeps_finite_original_score(tmp_path, monkeypatch):
    monkeypatch.setattr(
        verify.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(
            returncode=0, stdout='{"score": 0.6, "skill": NaN}\n'
        ),
    )
    monkeypatch.setenv("ALE_VERIFICATION_PATH", str(tmp_path / "verification.json"))
    monkeypatch.setenv("ALE_VERDICT_PATH", str(tmp_path / "rewards.json"))
    verify.main()
    assert json.loads((tmp_path / "rewards.json").read_text())["rewards"]["overall"] == 0.6


def test_interpreter_unavailable(tmp_path, monkeypatch):
    def unavailable(*args, **kwargs):
        raise FileNotFoundError("missing interpreter")

    monkeypatch.setattr(verify.subprocess, "run", unavailable)
    monkeypatch.setenv("ALE_VERIFICATION_PATH", str(tmp_path / "verification.json"))
    monkeypatch.setenv("ALE_VERDICT_PATH", str(tmp_path / "rewards.json"))
    verify.main()
    assert json.loads((tmp_path / "rewards.json").read_text())["rewards"]["overall"] == 0.0
