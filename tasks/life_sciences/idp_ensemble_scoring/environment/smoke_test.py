"""Build check of /opt/idp-py37 and the staged inputs, run as the agent with a scratch HOME.

usage: /opt/idp-py37/bin/python -B smoke_test.py <task base dir> <scratch dir> <expected.json>

- the interpreter is 3.7.12 and every package has the version the hash-locked list pins;
- the supplied mkdssp, copied and made executable as the instruction says, prints 2.0.4;
- UCBShift-X (CSpred.build_input at pH 5, then the supplied CachedUCBShiftX with R0/R1) on
  Model1/ab40 conformer 1 gives the 190 shifts an independent audit computed (1e-9);
- the X-EISD JC, NOE and PRE back-calculators (heavy_atom_substitute=False) on two conformers
  and XEISD.calc_scores on them give the audit's arrays and scores (JC 1e-9; NOE and PRE to a
  relative 1e-6, since their distances are float32 differences of Biopython coordinates whose
  dot product goes through OpenBLAS's CPU-specific sdot kernel: a SkylakeX or Haswell kernel
  lands one float32 ulp from the generic one the audit's values came from, 4.8e-7 on NOE's
  3-15 A and 7.6e-6 on PRE's 7-127 A, a relative 1e-7);
- the inputs are v1.1's less CSpred/.git and the nul%00 directories: 5 models x 35 proteins x
  200 conformers, and every path under the task directory has one modification time.
"""

import json
import os
import shutil
import subprocess
import sys

for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[var] = "1"
sys.dont_write_bytecode = True

base, scratch, expected_file = sys.argv[1:4]
inp = os.path.join(base, "input")
expected = json.load(open(expected_file))

assert sys.version.split()[0] == "3.7.12", sys.version
import pkg_resources  # noqa: E402

PINS = {
    "biopython": "1.74", "cycler": "0.11.0", "joblib": "0.17.0", "kiwisolver": "1.4.5",
    "matplotlib": "3.3.0", "numpy": "1.19.0", "pandas": "1.1.0", "pillow": "9.5.0",
    "pyparsing": "3.1.4", "python-dateutil": "2.9.0.post0", "pytz": "2026.3.post1",
    "scikit-learn": "0.22", "scipy": "1.5.4", "six": "1.17.0", "tqdm": "4.66.1",
    "typing-extensions": "4.7.1",
}
for name, version in PINS.items():
    found = pkg_resources.get_distribution(name).version
    assert found == version, (name, found, version)

# The private dssp, as the instruction describes it.
bindir = os.path.join(scratch, "bin")
os.makedirs(bindir)
shutil.copy(os.path.join(inp, "CSpred", "bins", "mkdssp"), os.path.join(bindir, "mkdssp"))
os.chmod(os.path.join(bindir, "mkdssp"), 0o755)
os.symlink("mkdssp", os.path.join(bindir, "dssp"))
os.environ["PATH"] = bindir + ":" + os.environ["PATH"]
version = subprocess.run(["dssp", "--version"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout
assert b"2.0.4" in version, version

sys.path[:0] = [inp, os.path.join(inp, "CSpred")]
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import CSpred  # noqa: E402
from cached_cspred import CachedUCBShiftX, experimental_shifts  # noqa: E402
from xeisd.calculator import BACK_Calculators  # noqa: E402
from xeisd.optimizer import XEISD  # noqa: E402
from xeisd.parser import read_bc_data  # noqa: E402


def close(got, want, what, rel=0.0):
    want = np.array(want, dtype=float)
    got = np.asarray(got, dtype=float)
    assert got.shape == want.shape, (what, got.shape, want.shape)
    assert np.isfinite(got).all(), what
    diff = np.abs(got - want)
    assert (diff <= 1e-9 + rel * np.abs(want)).all(), (what, float(np.max(diff)))
    print("ok", what, "max |diff|", float(np.max(diff)))


def pdb(model, protein, i):
    return os.path.join(inp, "Ensembles", model, protein, "%d_validated.pdb" % i)


os.chdir(scratch)
frame = CSpred.build_input(pdb("Model1", "ab40", 1), pH=5)
predictor = CachedUCBShiftX(CSpred, prediction_jobs=4)
predictor.load_models()
(predicted,) = predictor.predict_features([frame])
experiment = pd.read_csv(os.path.join(inp, "Experimental_Data", "ab40", "ab40_cs_exp.txt"))
close(experimental_shifts(predicted, experiment), expected["cs_Model1_ab40_conf1"], "CS Model1/ab40/1")

for obs, protein in (("jc", "ab40"), ("noe", "ab40"), ("pre", "asyn")):
    exp = os.path.join(inp, "Experimental_Data", protein, "%s_%s_exp.txt" % (protein, obs))
    options = {} if obs == "jc" else {"heavy_atom_substitute": False}
    array = BACK_Calculators[obs](exp, [pdb("Model1", protein, 1), pdb("Model1", protein, 2)], **options)
    rel = 0.0 if obs == "jc" else 1e-6  # float32 distances (see above)
    close(array, expected["%s_Model1_%s_conf1_2" % (obs, protein)], "%s Model1/%s/1-2" % (obs, protein), rel)
    with open(pdb("Model1", protein, 1)) as handle:
        nres = len({line[22:27] for line in handle if line.startswith("ATOM") and line[21] == "A"})
    assert nres == expected["%s_Model1_%s_nres" % (obs, protein)]
    scores = XEISD({obs: exp}, {obs: read_bc_data(array, obs)}, nres, pool_size=2).calc_scores([obs], [0, 1])
    close(scores[obs][:2], expected["%s_Model1_%s_conf1_2_score" % (obs, protein)], "%s score" % obs, rel)

# The staged inputs.
assert not os.path.lexists(os.path.join(inp, "CSpred", ".git"))
models = sorted(os.listdir(os.path.join(inp, "Ensembles")))
assert models == ["Model%d" % i for i in range(1, 6)], models
for model in models:
    proteins = os.listdir(os.path.join(inp, "Ensembles", model))
    assert len(proteins) == 35 and "nul%00" not in proteins, (model, len(proteins))
    for protein in proteins:
        names = set(os.listdir(os.path.join(inp, "Ensembles", model, protein)))
        assert names == {"%d_validated.pdb" % i for i in range(1, 201)}, (model, protein)
times = set()
for root, dirs, files in os.walk(base):
    for name in dirs + files + ["."]:
        path = os.path.join(root, name)
        times.add(os.lstat(path).st_mtime)
        assert not name.endswith((".pyc", "__pycache__")), path
assert len(times) == 1, sorted(times)[:5]
print("smoke test passed: Python", sys.version.split()[0], "one input mtime", times.pop())
