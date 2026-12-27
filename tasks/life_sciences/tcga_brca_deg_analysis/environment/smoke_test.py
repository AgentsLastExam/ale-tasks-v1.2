"""Build check: the locked packages import at their versions, and a small Welch + BH + PCA + plot run
on the staged inputs works headless. usage: smoke_test.py <input dir> <scratch dir>"""

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy
import pandas
import PIL
import scipy
import seaborn
import sklearn
import statsmodels
from scipy import stats
from sklearn.decomposition import PCA
from statsmodels.stats.multitest import multipletests

inp, scratch = Path(sys.argv[1]), Path(sys.argv[2])
versions = {"python": sys.version.split()[0], "numpy": numpy.__version__, "pandas": pandas.__version__,
            "scipy": scipy.__version__, "statsmodels": statsmodels.__version__,
            "matplotlib": matplotlib.__version__, "scikit-learn": sklearn.__version__,
            "seaborn": seaborn.__version__, "pillow": PIL.__version__}
expected = {"numpy": "2.4.6", "pandas": "3.0.3", "scipy": "1.17.1", "statsmodels": "0.14.6",
            "matplotlib": "3.11.0", "scikit-learn": "1.9.0", "seaborn": "0.13.2", "pillow": "12.2.0"}
assert sys.prefix == "/opt/python", (sys.executable, sys.prefix)
assert versions["python"].startswith("3.12."), versions
assert all(versions[k] == v for k, v in expected.items()), versions

expr = pandas.read_csv(inp / "expression_matrix.tsv.gz", sep="\t", index_col=0, nrows=300)
clin = pandas.read_csv(inp / "clinical_matrix.tsv", sep="\t", dtype=str, low_memory=False)
kind = clin.set_index("sampleID")["sample_type"]
tumor = [c for c in expr.columns if kind.get(c) == "Primary Tumor"]
normal = [c for c in expr.columns if kind.get(c) == "Solid Tissue Normal"]
assert (len(tumor), len(normal)) == (1097, 114), (len(tumor), len(normal))
test = stats.ttest_ind(expr[tumor], expr[normal], axis=1, equal_var=False)
p = numpy.asarray(test.pvalue)
padj = multipletests(p[numpy.isfinite(p)], method="fdr_bh")[1]
pcs = PCA(n_components=2).fit_transform(expr[tumor + normal].T.to_numpy())
fig, ax = plt.subplots(figsize=(8, 6))
ax.scatter(pcs[:, 0], pcs[:, 1], s=4)
fig.savefig(scratch / "pca.png", dpi=100)
assert (scratch / "pca.png").stat().st_size > 10_000
print("smoke ok", versions, f"{len(padj)} genes tested on a 300-gene slice")
