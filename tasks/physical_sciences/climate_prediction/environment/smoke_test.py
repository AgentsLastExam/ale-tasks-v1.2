"""Build check: the runtime is uv.lock's at the locked versions with one NumPy, the two
software/ wrappers work offline, data.zarr opens as the instruction reads it (with its 2-D lon
corrected), and PyTorch Lightning fits a small model on the CPU.

usage: python smoke_test.py <task base directory>
"""

import importlib.metadata as md
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import xarray as xr

LOCKED = {
    "aiohappyeyeballs": "2.6.1", "aiohttp": "3.13.5", "aiosignal": "1.4.0", "asciitree": "0.3.3",
    "attrs": "26.1.0", "cftime": "1.6.5", "click": "8.3.2", "cloudpickle": "3.1.2", "dask": "2025.12.0",
    "deprecated": "1.3.1", "einops": "0.8.2", "fasteners": "0.20", "filelock": "3.28.0", "frozenlist": "1.8.0",
    "fsspec": "2026.3.0", "idna": "3.11", "importlib-metadata": "9.0.0", "jinja2": "3.1.6",
    "lightning": "2.6.1", "lightning-utilities": "0.15.3", "locket": "1.0.0", "markupsafe": "3.0.3",
    "mpmath": "1.3.0", "multidict": "6.7.1", "networkx": "3.6.1", "numcodecs": "0.15.1", "numpy": "1.26.4",
    "packaging": "26.1", "pandas": "2.3.3", "partd": "1.4.2", "propcache": "0.4.1", "pyarrow": "19.0.1",
    "python-dateutil": "2.9.0.post0", "pytorch-lightning": "2.6.1", "pytz": "2026.1.post1", "pyyaml": "6.0.3",
    "six": "1.17.0", "sympy": "1.13.1", "toolz": "1.1.0", "torch": "2.6.0+cpu", "torchmetrics": "1.9.0",
    "tqdm": "4.67.3", "typing-extensions": "4.15.0", "tzdata": "2026.1", "wrapt": "2.1.2",
    "xarray": "2025.12.0", "yarl": "1.23.0", "zarr": "2.18.7", "zipp": "3.23.1",
}
ADDED = {"setuptools": "82.0.1", "scipy": "1.15.3", "scikit-learn": "1.7.2", "joblib": "1.5.3",
         "threadpoolctl": "3.6.0"}

base = Path(sys.argv[1])
assert len(LOCKED) == 49
for name, version in {**LOCKED, **ADDED}.items():
    assert md.version(name) == version, (name, md.version(name), version)
numpys = [d for d in md.distributions() if (d.metadata["Name"] or "").lower() == "numpy"]
assert len(numpys) == 1 and np.__version__ == "1.26.4", [d.version for d in numpys]
assert sys.version_info[:2] == (3, 12)

for wrapper, args in (("bootstrap_runtime.sh", []), ("python_with_task_deps.sh", ["-c", "import xarray, torch; print('ok')"])):
    run = subprocess.run([str(base / "software" / wrapper), *args], capture_output=True, text=True, check=True)
    print(wrapper, "->", run.stdout.strip().splitlines()[-1])
assert not any((base / "output").iterdir()), "the wrappers must not write into output/"
summary = json.loads((base / "input/metadata.json").read_text())
assert "normalization" not in summary and summary["target_member_id"] == 0

ds = xr.open_zarr(base / "input/data.zarr", decode_times=xr.coders.CFDatetimeCoder(use_cftime=True))
assert list(ds.ssp.values) == ["ssp126", "ssp245", "ssp370", "ssp585"]
assert ds.tas.shape == (4, 1021, 3, 48, 72) and ds.time.values[0].calendar == "noleap"
i245 = list(ds.ssp.values).index("ssp245")
for var in ("tas", "pr"):
    a = ds[var].values
    assert np.isnan(a[i245]).all(), var
    assert np.isfinite(np.delete(a, i245, axis=0)).all(), var
assert (str(ds.time.values[901])[:7], str(ds.time.values[1020])[:7]) == ("2090-02", "2100-01")
# The 2-D lat/lon (dims x, y) equal the 1-D y/x everywhere: lon's first column is the override's.
assert np.array_equal(ds.lon.values, np.broadcast_to(ds.x.values[:, None], (72, 48)))
assert np.array_equal(ds.lat.values, np.broadcast_to(ds.y.values[None, :], (72, 48)))

import lightning as L  # noqa: E402
import scipy.linalg  # noqa: E402,F401
import sklearn.linear_model  # noqa: E402,F401
import torch  # noqa: E402

torch.manual_seed(0)
x = torch.randn(256, 5, 8, 8)
y = x[:, :2] * 2.0 + 1.0


class Net(L.LightningModule):
    def __init__(self):
        super().__init__()
        self.conv = torch.nn.Conv2d(5, 2, 1)

    def training_step(self, batch, _):
        xb, yb = batch
        return torch.nn.functional.mse_loss(self.conv(xb), yb)

    def configure_optimizers(self):
        return torch.optim.Adam(self.parameters(), lr=0.05)


net = Net()
loader = torch.utils.data.DataLoader(torch.utils.data.TensorDataset(x, y), batch_size=32)
L.Trainer(max_epochs=30, accelerator="cpu", logger=False, enable_checkpointing=False,
          enable_progress_bar=False, enable_model_summary=False).fit(net, loader)
loss = float(torch.nn.functional.mse_loss(net.conv(x), y))
assert loss < 0.05, loss
print(f"smoke test passed: numpy {np.__version__}, xarray {xr.__version__}, torch {torch.__version__}, "
      f"lightning {L.__version__}, fit loss {loss:.4f}")
