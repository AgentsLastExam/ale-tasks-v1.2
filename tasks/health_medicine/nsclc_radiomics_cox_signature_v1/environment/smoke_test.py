"""Build check: the stack imports at the pinned versions, PyRadiomics' C extensions load and one
full extraction (v1.1's reference configuration: original + wavelet, 722 features) of LUNG1-001
reproduces the v1.1 reference table, and lifelines and scikit-survival fit a survival model.

usage: python smoke_test.py <task base directory>
"""

import logging
import math
import sys
import time
from pathlib import Path

import lifelines
import matplotlib
import numpy as np
import pandas as pd
import radiomics
import scipy
import SimpleITK as sitk
import sklearn
import sksurv
from radiomics import cMatrices, cShape, featureextractor  # noqa: F401

base = Path(sys.argv[1])
versions = {
    "numpy": (np.__version__, "1.26.4"), "scipy": (scipy.__version__, "1.11.4"),
    "pandas": (pd.__version__, "2.2.2"), "scikit-learn": (sklearn.__version__, "1.4.2"),
    "SimpleITK": (sitk.Version_VersionString(), "2.3.1"), "lifelines": (lifelines.__version__, "0.27.8"),
    "scikit-survival": (sksurv.__version__, "0.23.1"), "matplotlib": (matplotlib.__version__, "3.10.9"),
    "pyradiomics": (radiomics.__version__, "3.1.0"),
}
for name, (have, want) in versions.items():
    assert have == want, f"{name} {have} != {want}"

params = {
    "imageType": {"Original": {}, "Wavelet": {}},
    "featureClass": {
        "shape": ["Compactness1", "Compactness2", "Sphericity", "SphericalDisproportion", "SurfaceArea",
                  "SurfaceVolumeRatio", "MeshVolume", "VoxelVolume", "Maximum3DDiameter", "Elongation", "Flatness"],
        "firstorder": None, "glcm": None, "glrlm": None, "glszm": None, "ngtdm": None,
    },
    "setting": {"binWidth": 25, "interpolator": "sitkBSpline", "resampledPixelSpacing": None, "normalize": False,
                "preCrop": True, "geometryTolerance": 0.001, "correctMask": True},
}
logging.getLogger("radiomics").setLevel(logging.ERROR)
extractor = featureextractor.RadiomicsFeatureExtractor(params)
start = time.time()
result = extractor.execute(str(base / "input/images/LUNG1-001.nii.gz"), str(base / "input/masks/LUNG1-001.nii.gz"))
features = {k: float(v) for k, v in result.items() if not k.startswith("diagnostics_")}
assert len(features) == 722 and all(math.isfinite(v) for v in features.values()), len(features)
expected = {  # v1.1 reference features_all_real.csv, LUNG1-001
    "original_firstorder_Energy": 2473235353.0,
    "original_shape_Compactness1": 0.02477936722051955,
    "original_glrlm_GrayLevelNonUniformity": 4634.367919524328,
    "wavelet-HLH_glrlm_GrayLevelNonUniformity": 9035.95140600944,
    "original_shape_MeshVolume": 156058.1922531128,
}
for name, value in expected.items():
    assert math.isclose(features[name], value, rel_tol=1e-9), (name, features[name], value)
elapsed = time.time() - start

from lifelines import CoxPHFitter  # noqa: E402
from sksurv.linear_model import CoxnetSurvivalAnalysis  # noqa: E402
from sksurv.util import Surv  # noqa: E402

rng = np.random.default_rng(0)
x = rng.normal(size=(80, 3))
t = rng.exponential(np.exp(-x[:, 0]))
e = rng.random(80) < 0.8
frame = pd.DataFrame(x, columns=["a", "b", "c"]).assign(T=t, E=e)
cph = CoxPHFitter(penalizer=0.05).fit(frame, "T", "E")
coxnet = CoxnetSurvivalAnalysis(l1_ratio=0.5).fit(x, Surv.from_arrays(e, t))
assert cph.params_["a"] > 0 and coxnet.coef_.shape[0] == 3
matplotlib.use("Agg")
import matplotlib.pyplot  # noqa: E402,F401

print(f"smoke test passed: pyradiomics {radiomics.__version__}, 722 features of LUNG1-001 in {elapsed:.1f} s "
      f"match v1.1's reference table; lifelines and scikit-survival fit")
