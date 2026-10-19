"""Check v1.1 center-point scoring and invalid-input handling."""

import importlib.util
import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest


VERIFY_DIR = Path(__file__).resolve().parents[1]
scorer_spec = importlib.util.spec_from_file_location("wsi_score", VERIFY_DIR / "score.py")
scorer = importlib.util.module_from_spec(scorer_spec)
scorer_spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location("wsi_verify", VERIFY_DIR / "verify.py")
verify = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, {"score": scorer}):
    spec.loader.exec_module(verify)

ANNOTATION = (
    '<Annotations><Coordinate X="0" Y="0"/><Coordinate X="10" Y="0"/>'
    '<Coordinate X="10" Y="10"/><Coordinate X="0" Y="10"/></Annotations>'
)


@pytest.fixture
def files(tmp_path, monkeypatch):
    output = tmp_path / "prediction.json"
    assets = tmp_path / "assets"
    assets.mkdir()
    monkeypatch.setattr(verify, "OUTPUT", output)
    monkeypatch.setattr(verify, "ASSETS", assets)
    monkeypatch.setenv("ALE_VERIFICATION_PATH", str(tmp_path / "verification.json"))
    monkeypatch.setenv("ALE_VERDICT_PATH", str(tmp_path / "rewards.json"))
    return output, assets, tmp_path / "rewards.json"


def score(files):
    verify.main()
    return json.loads(files[2].read_text())["rewards"]["overall"]


def set_valid_assets(assets):
    (assets / "ground_truth.json").write_text('{"tolerance_pixels": 10}')
    (assets / "tumor_001.xml").write_text(ANNOTATION)


def test_missing_output_and_reference_scores_zero(files):
    assert score(files) == 0.0


@pytest.mark.parametrize(
    "invalid", ["missing_reference", "bad_reference", "missing_annotation", "bad_annotation", "bad_prediction"]
)
def test_invalid_inputs_score_zero(files, invalid):
    output, assets, _ = files
    set_valid_assets(assets)
    output.write_text('{"x": 5, "y": 5}')
    if invalid == "missing_reference":
        (assets / "ground_truth.json").unlink()
    elif invalid == "bad_reference":
        (assets / "ground_truth.json").write_text("{")
    elif invalid == "missing_annotation":
        (assets / "tumor_001.xml").unlink()
    elif invalid == "bad_annotation":
        (assets / "tumor_001.xml").write_text("<Annotations>")
    else:
        output.write_text("{")
    assert score(files) == 0.0


@pytest.mark.parametrize("x, expected", [(5, 1.0), (12, 0.8), (25, 0.0)])
def test_polygon_distance_score(files, x, expected):
    output, assets, _ = files
    set_valid_assets(assets)
    output.write_text(json.dumps({"x": x, "y": 5}))
    assert score(files) == pytest.approx(expected)
