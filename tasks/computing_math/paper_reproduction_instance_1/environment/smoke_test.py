"""Build check for the Task image, run as the agent with a scratch HOME (usage: smoke_test.py BASE).

It exercises what the instruction names, the way an agent would: the package versions,
software/python, unzip of codebase.zip (without the committed run outputs), the codebase's own
modules (main.py's import chain: ml_collections, hier/networkx, create_hierarchy/sklearn,
draw_plot/seaborn/statsmodels, utils/), the torch.save cache, one correlation through the
codebase's compute_correlation, a seaborn figure saved headless, and pdftotext on the paper.
No reference value is used or printed.
"""

import importlib
import os
import subprocess
import sys
import tempfile
from pathlib import Path

base = Path(sys.argv[1])
EXPECTED = {
    "torch": "2.11.0+cpu", "numpy": "2.5.4", "scipy": "1.18.1", "pandas": "3.1.1",
    "sklearn": "1.9.1", "statsmodels": "0.14.6", "matplotlib": "3.11.2", "seaborn": "0.13.2",
    "tqdm": "4.70.1", "networkx": "3.7",
}
for name, version in EXPECTED.items():
    module = importlib.import_module(name)
    assert module.__version__ == version, (name, module.__version__)
import ml_collections  # noqa: E402,F401  (1.1.0 has no __version__)
print("versions ok:", ", ".join(f"{k} {v}" for k, v in EXPECTED.items()), "ml_collections")

out = subprocess.run([str(base / "software/python"), "-c", "import sys, torch; print(sys.executable)"],
                     check=True, capture_output=True, text=True).stdout.strip()
assert out.startswith("/opt/python/"), out
print("software/python ->", out)

work = Path(tempfile.mkdtemp())
subprocess.run(["unzip", "-q", str(base / "input/codebase.zip"), "-d", str(work)], check=True)
repo = work / "LCA-on-the-line-main"
for gone in ("logger.txt", "coefficient_metric_dict_ICML_dict", "results"):
    assert not (repo / gone).exists(), gone
for kept in ("ICML_dict_result_metric_dict", "main.py", "draw_plot.py", "wordNet_tree.npy"):
    assert (repo / kept).exists(), kept
assert len(list(repo.glob("ICML_dict_agreement_dict_*.npy"))) == 6

os.chdir(repo)
sys.path.insert(0, str(repo))
os.environ["MPLBACKEND"] = "Agg"
import torch  # noqa: E402

import main  # noqa: E402,F401  (top-level imports only; the pipeline runs under __main__)
import draw_plot  # noqa: E402

cache = torch.load("ICML_dict_result_metric_dict", weights_only=False)
assert set(cache) == {"objectnet_", "imagenet_sketch_", "imagenet_a_", "imagenet_r_", "imagenetv2_", "imagenet"}
assert all(len(models) == 75 for models in cache.values()), {k: len(v) for k, v in cache.items()}
names = sorted(cache["imagenet"])
x = [cache["imagenet"][m]["leaf_top1_acc"] for m in names]
y = [cache["imagenet"][m]["leaf_top5_acc"] for m in names]
pearson, kendall, spearman, r2, mae = draw_plot.compute_correlation(x, y)
assert 0 <= abs(pearson) <= 1 and 0 <= r2 <= 1
print(f"cache: 6 sets x 75 models; compute_correlation ran (ID top-1 vs ID top-5 only)")

import matplotlib.pyplot as plt  # noqa: E402
import seaborn as sns  # noqa: E402

fig, ax = plt.subplots()
sns.regplot(x=x, y=y, ax=ax)
fig.savefig(work / "smoke.png")
assert (work / "smoke.png").stat().st_size > 0

for page, table in (("6", "Table 2"), ("22", "Table 11")):
    text = subprocess.run(["pdftotext", "-layout", "-f", page, "-l", page, str(base / "input/paper.pdf"), "-"],
                          check=True, capture_output=True, text=True).stdout
    assert f"{table}." in text, (page, table)
    print(f"pdftotext: page {page} has {table}")
subprocess.run(["rm", "-rf", str(work)], check=True)
print("smoke test ok")
