"""The Task's reference recipe, run live: Aerts et al. 2014's four-feature signature.

PyRadiomics extracts, for every training and held-out patient, original first-order Energy,
shape Compactness1, GLRLM gray-level non-uniformity and the wavelet-HLH GLRLM gray-level
non-uniformity (bin width 25 HU, no resampling, B-spline interpolation; a mask on a slightly
different grid is resampled onto its CT within 1e-3 mm). The features are log1p-transformed after
shifting by the training minimum where it is negative, a Cox model with L2 penalizer 0.05
(lifelines) is fit on the training labels, and its log partial hazard is the risk score. This
is v1.1's reference_solution (radiomics_config.yaml, train_cox.py, predict.py) with only the four
features it uses enabled, so extraction takes minutes instead of the 722-feature run's 45.
The extracted table of all 420 patients is written as features.csv, the risk scores as
risk_scores.csv.

usage: python solve.py <task base directory>
"""

import json
import logging
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

PAPER_FEATURES = [
    "original_firstorder_Energy",
    "original_shape_Compactness1",
    "original_glrlm_GrayLevelNonUniformity",
    "wavelet-HLH_glrlm_GrayLevelNonUniformity",
]
PARAMS = {
    "imageType": {"Original": {}, "Wavelet": {}},
    "featureClass": {
        "firstorder": ["Energy"],
        "shape": ["Compactness1"],
        "glrlm": ["GrayLevelNonUniformity"],
    },
    "setting": {
        "binWidth": 25,
        "interpolator": "sitkBSpline",
        "resampledPixelSpacing": None,
        "normalize": False,
        "preCrop": True,
        "geometryTolerance": 0.001,
        "correctMask": True,
    },
}
BASE = Path(sys.argv[1])
INPUT = BASE / "input"
_extractor = None


def init():
    global _extractor
    import SimpleITK as sitk
    from radiomics import featureextractor

    sitk.ProcessObject.SetGlobalDefaultNumberOfThreads(1)
    logging.getLogger("radiomics").setLevel(logging.ERROR)
    _extractor = featureextractor.RadiomicsFeatureExtractor(PARAMS)


def extract(pid):
    result = _extractor.execute(str(INPUT / "images" / f"{pid}.nii.gz"), str(INPUT / "masks" / f"{pid}.nii.gz"))
    return pid, {name: float(result[name]) for name in PAPER_FEATURES}


def log1p_shifted(frame, shift):
    return np.log1p((frame - shift).clip(lower=0))


def main():
    train = pd.read_csv(INPUT / "clinical/train_clinical.csv").set_index("PatientID")
    test_ids = pd.read_csv(INPUT / "prediction_ids.csv")["PatientID"].tolist()
    ids = list(train.index) + test_ids
    start = time.time()
    with Pool(4, initializer=init) as pool:
        features = dict(pool.imap_unordered(extract, ids, chunksize=2))
    print(f"extracted {len(features)} patients in {time.time() - start:.0f} s", flush=True)
    table = pd.DataFrame.from_dict(features, orient="index")[PAPER_FEATURES]

    from lifelines import CoxPHFitter

    shift = table.loc[train.index].min().clip(upper=0)
    data = log1p_shifted(table.loc[train.index], shift)
    data["T"] = train["survival_time_days"]
    data["E"] = train["deadstatus.event"]
    model = CoxPHFitter(penalizer=0.05).fit(data, "T", "E")
    risk = model.predict_log_partial_hazard(log1p_shifted(table.loc[test_ids], shift))
    out = BASE / "output"
    out.mkdir(exist_ok=True)
    table.loc[ids].to_csv(out / "features.csv", index_label="PatientID")
    pd.DataFrame({"PatientID": test_ids, "risk_score": np.asarray(risk, float)}).to_csv(out / "risk_scores.csv", index=False)
    recipe = {"models": [{"features": PAPER_FEATURES, "estimator": "cox", "penalty": 0.05,
                          "transform": "log1p"}]}
    (out / "model.json").write_text(json.dumps(recipe), encoding="utf-8")
    print(f"training C {model.concordance_index_:.4f}; wrote {len(ids)} feature rows and {len(test_ids)} risk scores", flush=True)


if __name__ == "__main__":
    main()
