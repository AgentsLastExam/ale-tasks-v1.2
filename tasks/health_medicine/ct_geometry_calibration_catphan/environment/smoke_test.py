"""Build check, run as the agent user: the stack imports at the pinned versions, the staged
reconstruct.py runs (LEAP FBP through leaptorch, PNG preview through imageio) and gives v1.1's
nominal result, g++ builds an OpenMP program, and the LEAP source is in place.

usage: python smoke_test.py <task base directory>
"""

import subprocess
import sys
import tempfile
from pathlib import Path

import imageio
import matplotlib
import numpy as np
import PIL
import scipy
import skimage
import torch
from skimage.metrics import structural_similarity

import leapctype  # noqa: F401
from leaptorch import Projector  # noqa: F401

base = Path(sys.argv[1])
versions = {"torch": torch.__version__, "numpy": np.__version__, "scipy": scipy.__version__,
            "skimage": skimage.__version__, "imageio": imageio.__version__, "PIL": PIL.__version__,
            "matplotlib": matplotlib.__version__}
expected = {"torch": "2.11.0+cpu", "numpy": "2.5.4", "scipy": "1.18.1", "skimage": "0.26.0",
            "imageio": "2.38.2", "PIL": "13.0.0", "matplotlib": "3.11.2"}
assert versions == expected, versions
assert not torch.cuda.is_available()
import matplotlib.pyplot  # noqa: E402,F401

with tempfile.TemporaryDirectory() as tmp:
    out = Path(tmp) / "nominal_recon.npy"
    subprocess.run([sys.executable, str(base / "input/reconstruct.py"), str(base / "input/sinogram.npy"),
                    "--output", str(out)], check=True)
    recon = np.load(out)
    assert recon.shape == (512, 512) and recon.dtype == np.float32, (recon.shape, recon.dtype)
    assert out.with_suffix(".png").is_file()
    ref = np.load(base / "input/reference_image.npy")
    ssim = structural_similarity(ref, recon, data_range=ref.max() - ref.min())
    mse = float(np.mean((ref.astype(np.float64) - recon.astype(np.float64)) ** 2))
    # v1.1's nominal baseline (R00 step 375): SSIM 0.38613, MSE 1.80086e-05
    assert abs(ssim - 0.38613) < 1e-4 and abs(mse - 1.80086e-05) < 1e-9, (ssim, mse)

    src = Path(tmp) / "omp.cpp"
    src.write_text('#include <omp.h>\n#include <cstdio>\nint main(){int n=0;\n#pragma omp parallel reduction(+:n)\nn+=1;\nstd::printf("%d\\n", n>0);}\n')
    subprocess.run(["g++", "-O2", "-fopenmp", str(src), "-o", str(Path(tmp) / "omp")], check=True)
    assert subprocess.run([str(Path(tmp) / "omp")], capture_output=True, text=True, check=True).stdout.strip() == "1"

so = Path(leapctype.__file__).with_name("libleapct.so")
assert b"1.26" in subprocess.run(["strings", str(so)], capture_output=True, check=True).stdout
for path in ("/opt/LEAP-1.26/src/leapctype.py", "/opt/LEAP-1.26/docs/source/index.rst", "/opt/LEAP-1.26/README.md"):
    assert Path(path).is_file(), path
print(f"smoke test passed: {versions}; nominal reconstruct.py SSIM {ssim:.5f}, MSE {mse:.5e}")
