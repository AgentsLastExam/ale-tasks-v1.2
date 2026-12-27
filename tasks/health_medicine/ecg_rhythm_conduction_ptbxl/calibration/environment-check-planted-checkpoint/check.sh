#!/usr/bin/env bash
# Runs as the agent after solve.sh has put the gold labels in place as predictions.csv; any failed
# check deletes it, so this case earns 1 only when the image is as the instruction and the decision
# say: the agent's Python and packages, 4 threads, no network, no ECG model or checkpoint anywhere,
# the staged files with one modification time, and no test patient's row and no test waveform in
# the training corpus.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
base=/media/user/data/agenthle/health_medicine/ecg_rhythm_conduction_ptbxl/ptbxl_2263
out=$base/output/predictions.csv
fail() { echo "environment check failed: $*" >&2; rm -f "$out"; exit 0; }
[ "$(id -un)" = user ] || fail "not running as the agent user"
for p in python python3; do
  [ "$(readlink -f "$(command -v $p)")" = "$(readlink -f /opt/python/bin/python3)" ] || fail "$p is not /opt/python"
done
for p in pip torchrun f2py tqdm; do command -v "$p" >/dev/null || fail "$p not on PATH"; done
[ "${OMP_NUM_THREADS:-}" = 4 ] && [ "${MKL_NUM_THREADS:-}" = 4 ] && [ "${OPENBLAS_NUM_THREADS:-}" = 4 ] \
  && [ "${LOKY_MAX_CPU_COUNT:-}" = 4 ] || fail "thread variables"
versions=$(cd /tmp && python3 - "$base" <<'PY'
import csv, importlib.util, os, sys
import lightgbm, matplotlib, neurokit2, numpy, pandas, psutil, scipy, seaborn, sklearn, torch, tqdm, wfdb, xgboost
want = {numpy: "2.5.4", scipy: "1.18.1", pandas: "3.1.1", matplotlib: "3.11.2", wfdb: "5.0.0", sklearn: "1.9.1",
        lightgbm: "4.7.0", xgboost: "3.4.1", neurokit2: "0.3.0", torch: "2.11.0+cpu", tqdm: "4.70.1",
        seaborn: "0.13.2", psutil: "7.2.2"}
assert sys.version_info[:2] == (3, 12), sys.version
for m, v in want.items():
    assert m.__version__ == v, (m.__name__, m.__version__)
assert torch.get_num_threads() == 4, torch.get_num_threads()
for name in ("keras", "tensorflow", "tf_keras", "h5py", "onnxruntime", "onnx", "jax", "ecg_plot", "ecglib"):
    assert importlib.util.find_spec(name) is None, name
# what the instruction names works on the staged data: wfdb, NeuroKit2, the boosters, a torch step
inp = os.path.join(sys.argv[1], "input")
first = next(csv.DictReader(open(os.path.join(inp, "record_ids.csv"))))["ecg_id"]
x, f = wfdb.rdsamp(os.path.join(inp, "records", f"ecg_{first}"))
assert x.shape == (5000, 12) and f["fs"] == 500
assert len(neurokit2.ecg_peaks(x[:, 1], sampling_rate=500)[1]["ECG_R_Peaks"]) >= 4
X = numpy.random.RandomState(0).randn(300, 4); y = (X[:, 0] > 0).astype(int)
assert lightgbm.LGBMClassifier(n_estimators=20, verbose=-1).fit(X, y).score(X, y) > 0.8
assert xgboost.XGBClassifier(n_estimators=20).fit(X, y).score(X, y) > 0.8
net = torch.nn.Conv1d(12, 4, 7); net(torch.from_numpy(numpy.ascontiguousarray(x.T[None], dtype=numpy.float32))).mean().backward()
print(" ".join(f"{m.__name__} {m.__version__}" for m in want))
PY
) || fail "python3 packages"
if python3 -c 'import socket; socket.create_connection(("pypi.org", 443), timeout=5)' 2>/dev/null; then fail "the network is reachable"; fi
# The searches skip the kernel's file systems and this case's own directory (its copy of the final
# state).
prune="( -path /proc -o -path /sys -o -path /dev -o -path /run -o -path $here ) -prune -o"
# A trained ECG network or booster is far above 100 kB; the image's few small files with these
# extensions are package test data, lib2to3's grammar pickles and a Portuguese stop-word list (.pt).
models=$( { find / -xdev $prune -type f -size +100k \( -iname '*.pt' -o -iname '*.pth' -o -iname '*.ckpt' \
  -o -iname '*.h5' -o -iname '*.hdf5' -o -iname '*.keras' -o -iname '*.onnx' -o -iname '*.pb' -o -iname '*.tflite' \
  -o -iname '*.safetensors' -o -iname '*.joblib*' -o -iname '*.pkl*' -o -iname '*.pickle*' -o -iname '*.msgpack' \
  -o -iname '*.model' -o -iname '*.mlmodel' -o -iname '*.weights' -o -iname '*.ubj' -o -iname '*.cbm' \) \
  -print 2>/dev/null || true; } | head -5)
[ -z "$models" ] || fail "model or checkpoint files: $models"
site=/opt/python/lib/python3.12/site-packages
# Arrays (cached features, embeddings, weights): none outside the packages, and in the packages only
# their own small test data, plus SciPy's, PyWavelets' and Matplotlib's larger sample and test data.
arrays=$( { find / -xdev $prune -type f \( -iname '*.npy' -o -iname '*.npz' -o -iname '*.mat' \) \
  \( ! -path "$site/*" -o -size +100k ! -path "$site/scipy/*" ! -path "$site/pywt/*" ! -path "$site/matplotlib/*" \) \
  -print 2>/dev/null || true; } | head -5)
[ -z "$arrays" ] || fail "array files outside the packages' own test data: $arrays"
# Nothing named after PTB-XL or ECGs outside the task directory, the packages (NeuroKit2's ecg
# module, PyWavelets' sample ecg.npz) and the desktop's icon theme.
named=$( { find / -xdev $prune \( -iname '*ptb*xl*' -o -iname '*ecg*' -o -iname '*ekg*' \) ! -path "$base" ! -path "$base/*" \
  ! -path "$site/*" ! -path '/usr/share/icons/*' ! -path /media/user/data/agenthle/health_medicine/ecg_rhythm_conduction_ptbxl \
  -print 2>/dev/null || true; } | head -5)
[ -z "$named" ] || fail "PTB-XL or ECG files outside the task directory: $named"
[ -z "$(find /media/user/data -iname 'reference*' -o -iname '*gold*' 2>/dev/null)" ] || fail "reference staged"
[ "$(find "$base/input/records" -type f | wc -l)" = 2234 ] || fail "test records"
[ "$(find "$base/input/training" -type f | wc -l)" = 81947 ] || fail "training files"
[ "$(($(wc -l < "$base/input/training/ptbxl_database.csv") - 1))" = 20486 ] || fail "training rows"
[ "$(find "$base/input" -printf '%T@\n' | sort -u)" = 1793059200.0000000000 ] || fail "input entries do not share one modification time"
summary=$(cd /tmp && python3 "$here/corpus_check.py" "$base/input" "$base/input/training" "$here/assets/test_patients.txt") \
  || fail "corpus check: $summary"
python3 - "$base/input/training/ptbxl_database.csv" "$here/assets/test_sources.txt" <<'PY' || fail "a test record's PTB-XL ecg_id is in the corpus"
import csv, sys
ids = {r["ecg_id"] for r in csv.DictReader(open(sys.argv[1], newline=""))}
sources = set(open(sys.argv[2]).read().split())
assert len(sources) == 1117 and not ids & sources, len(ids & sources)
PY
# /home/user/.cua-driver is the ALE runtime's own (root's), as in every Task's sandbox.
foreign=$( { find /home/user -path /home/user/.cua-driver -prune -o ! -user user -printf '%u %p\n' 2>/dev/null || true; } | head -5)
[ -z "$foreign" ] || fail "files under /home/user not owned by user: $foreign"
echo "environment ok: $versions; corpus $summary" >&2
