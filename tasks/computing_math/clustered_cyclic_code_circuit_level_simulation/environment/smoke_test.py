"""Build check, run offline as the agent: the pinned runtime and the supplied decoder work.

Checks the versions experiment.md names, then runs the Task's kind of pipeline on a small
hypergraph-product code (not one of the Task's codes): a QUITS cardinal Z-memory circuit, its
full undecomposed DEM, Stim sampling, and decoding with input/fd_wrapper.FastBpOsd (the
bundled fast_decoder.so) and with ldpc's BpOsdDecoder; then fd_wrapper's fallback that
compiles fast_decoder.c with cc, and a Matplotlib plot.
"""

import shutil
import subprocess
import sys
import tempfile
from importlib.metadata import version
from pathlib import Path

base = Path(sys.argv[1])
expected = {
    "stim": "1.15.0", "ldpc": "2.4.1", "quits": "1.0.0", "networkx": "3.6.1", "numpy": "2.5.2",
    "scipy": "1.18.1", "pandas": "3.0.1", "matplotlib": "3.10.8", "pymatching": "2.4.0",
    "sinter": "1.16.0", "tqdm": "4.70.0", "pytest": "9.1.1", "pillow": "12.3.0", "mpmath": "1.3.0",
}
found = {name: version(name) for name in expected}
assert found == expected, found
print("versions", found)

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import stim
assert stim.Circuit.__module__ == "stim._stim_sse2", "Seed replay needs the same Stim SIMD width on both sides"
from ldpc import BpOsdDecoder
from quits import CircuitBuildOptions, ErrorModel
from quits.qldpc_code import HgpCode
from scipy.sparse import csc_matrix

sys.path.insert(0, str(base / "input"))
from fd_wrapper import FastBpOsd  # noqa: E402

h = np.array([[1, 1, 0], [0, 1, 1]])
circuit = HgpCode(h, h).build_circuit(
    strategy="cardinal", error_model=ErrorModel(0.002, 0.002, 0.002, 0.002), num_rounds=3,
    basis="Z", circuit_build_options=CircuitBuildOptions(), seed=1,
)
model = circuit.detector_error_model(decompose_errors=False)
rows, cols, obs_rows, obs_cols, priors = [], [], [], [], []
for instruction in model.flattened():
    if instruction.type == "error":
        column = len(priors)
        priors.append(instruction.args_copy()[0])
        for target in instruction.targets_copy():
            if target.is_relative_detector_id():
                rows.append(target.val), cols.append(column)
            elif target.is_logical_observable_id():
                obs_rows.append(target.val), obs_cols.append(column)
check = csc_matrix((np.ones(len(rows), np.uint8), (rows, cols)), shape=(model.num_detectors, len(priors)))
logical = csc_matrix((np.ones(len(obs_rows), np.uint8), (obs_rows, obs_cols)), shape=(model.num_observables, len(priors)))
dets, actual = circuit.compile_detector_sampler(seed=5).sample(200, separate_observables=True)

fast = FastBpOsd(check, np.asarray(priors), ms_scaling_factor=0.625, max_iter=200, osd_order=5)
corrections = np.array([fast.decode(s.astype(np.uint8))[0] for s in dets], np.uint8)
fast_failures = int(np.any((logical @ corrections.T).T % 2 != actual, axis=1).sum())
ldpc_decoder = BpOsdDecoder(check, error_channel=list(priors), max_iter=200, bp_method="minimum_sum",
                            ms_scaling_factor=0.625, osd_method="osd_cs", osd_order=5)
corrections = np.array([ldpc_decoder.decode(s.astype(np.uint8)) for s in dets], np.uint8)
ldpc_failures = int(np.any((logical @ corrections.T).T % 2 != actual, axis=1).sum())
print("columns", len(priors), "failures fd_wrapper", fast_failures, "ldpc", ldpc_failures, "of 200")
assert circuit.num_detectors > 0 and fast_failures < 100 and ldpc_failures < 100

with tempfile.TemporaryDirectory() as scratch:
    for name in ("fd_wrapper.py", "fast_decoder.c"):
        shutil.copy(base / "input" / name, scratch)
    code = ("import sys; sys.path.insert(0, sys.argv[1]); import fd_wrapper; "
            "assert fd_wrapper._lib._name.endswith('.runtime/fast_decoder.so'), fd_wrapper._lib._name")
    subprocess.run([sys.executable, "-c", code, scratch], check=True)
    plt.plot([1, 2], [3, 4])
    plt.savefig(Path(scratch, "plot.png"))
print("fd_wrapper compiled fast_decoder.c with cc; matplotlib saved a plot")

for program in ("python", "python3", "pip", "pytest", "f2py", "cc", "gcc", "make", "lscpu", "nproc", "free", "ps", "time"):
    assert shutil.which(program), program
print("programs on PATH")
