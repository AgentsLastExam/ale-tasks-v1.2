"""Build check: the runtime imports at the pinned versions and works without the network
(a small factor regression with statsmodels, a parquet round trip, a zip read), and the
command-line tools a normal route calls are on PATH. Run with a scratch HOME.
"""

import importlib
import io
import shutil
import zipfile

PINNED = {
    "pandas": "2.2.3", "numpy": "2.2.6", "statsmodels": "0.14.5", "scipy": "1.15.3",
    "bs4": "4.13.4", "lxml": "5.3.0", "requests": "2.32.3", "yfinance": "1.8.0",
    "curl_cffi": "0.17.0", "pyarrow": "26.0.1", "matplotlib": "3.11.2",
}
for name, version in PINNED.items():
    module = importlib.import_module(name)
    found = getattr(module, "__version__", None)
    if name == "lxml":
        found = ".".join(map(str, module.etree.LXML_VERSION[:3]))
    assert found == version, (name, found, version)

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import statsmodels.api as sm  # noqa: E402
import yfinance  # noqa: E402,F401
from bs4 import BeautifulSoup  # noqa: E402
from curl_cffi import requests as curl_requests  # noqa: E402,F401

rng = np.random.default_rng(0)
x = rng.normal(size=(120, 2))
y = x @ [0.5, -0.2] + rng.normal(scale=0.1, size=120)
fit = sm.OLS(y, sm.add_constant(x)).fit()
assert abs(fit.params[1] - 0.5) < 0.05, fit.params

frame = pd.DataFrame({"month": pd.period_range("2015-01", periods=3, freq="M").astype(str),
                      "ret": [0.01, -0.02, 0.03]})
buffer = io.BytesIO()
frame.to_parquet(buffer)
assert pd.read_parquet(io.BytesIO(buffer.getvalue())).equals(frame)

archive = io.BytesIO()
with zipfile.ZipFile(archive, "w") as handle:
    handle.writestr("CIK0000000001.json", '{"cik": 1, "facts": {}}')
with zipfile.ZipFile(io.BytesIO(archive.getvalue())) as handle:
    assert handle.namelist() == ["CIK0000000001.json"]

assert BeautifulSoup("<p>ok</p>", "lxml").p.text == "ok"

for tool in ["curl", "wget", "unzip", "sqlite3", "jq", "pdftotext", "python", "python3", "pip"]:
    assert shutil.which(tool), tool
print("smoke test passed:", ", ".join(f"{k} {v}" for k, v in PINNED.items()))
