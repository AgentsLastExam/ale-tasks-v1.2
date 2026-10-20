"""Document v1.1's non-finite prediction score without changing its semantics."""

import importlib.util
import json
from pathlib import Path
import tempfile

import numpy as np


root = Path(__file__).resolve().parents[3]
scorer = root / "tasks/physical_sciences/climate_prediction/verify/verify_climate.py"
spec = importlib.util.spec_from_file_location("climate_scorer", scorer)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

with tempfile.TemporaryDirectory(prefix="climate-nan-") as directory:
    root = Path(directory)
    output, reference, inputs = root / "output", root / "reference", root / "input"
    (output / "processed").mkdir(parents=True)
    (output / "submissions").mkdir()
    (reference / "processed").mkdir(parents=True)
    inputs.mkdir()
    shapes = {"train_inputs": [1, 1], "train_outputs": [1, 2, 1, 1], "test_inputs": [1, 1]}
    (inputs / "metadata.json").write_text(json.dumps({"shapes": shapes}))
    (output / "processed/metadata.json").write_text("{}")
    (output / "submissions/kaggle_submission.csv").write_text("stub")
    for name, shape in shapes.items():
        np.save(output / f"processed/{name}.npy", np.zeros(shape, dtype=np.float32))
    prediction_shape = (120, 2, 48, 72)
    np.save(output / "processed/test_predictions.npy", np.full(prediction_shape, np.nan, dtype=np.float32))
    np.save(reference / "processed/test_outputs.npy", np.ones(prediction_shape, dtype=np.float32))
    np.save(reference / "processed/train_outputs.npy", np.zeros(shapes["train_outputs"], dtype=np.float32))
    threshold_names = ("tas_monthly_rmse_max", "tas_mean_map_rmse_max", "pr_monthly_rmse_max", "pr_mean_map_rmse_max")
    (reference / "evaluation_contract.json").write_text(json.dumps({
        "hidden_accuracy_thresholds": dict.fromkeys(threshold_names, 0.1),
    }))
    # Stub the large CSV's validation to exercise its accepted branch cheaply.
    module._check_csv = lambda _output: (True, "stubbed valid CSV")
    result = module.verify(str(output), str(reference), str(inputs))
    assert np.isnan(result["skill"]) and result["score"] == 0.6, result
    print("v1.1 all-NaN predictions score 0.60 with a valid CSV branch")
