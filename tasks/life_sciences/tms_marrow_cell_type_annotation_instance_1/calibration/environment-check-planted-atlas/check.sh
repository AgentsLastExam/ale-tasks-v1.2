#!/usr/bin/env bash
# Runs as the agent after solve.sh has put the reference labels in place as predictions.csv; any
# failed check deletes it, so the case earns 1 only when the image is as the instruction and the
# decision say: the one Python with the pinned packages and 4 threads, no uv, no sudo, no network,
# the three staged inputs with one modification time, no reference anywhere, and no atlas, AnnData
# file or annotation model outside the task's input.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
base=/media/user/data/agenthle/life_sciences/tms_marrow_cell_type_annotation_instance_1/base
out=$base/output/predictions.csv
fail() { echo "environment check failed: $*" >&2; rm -f "$out"; exit 0; }
[ "$(id -un)" = user ] || fail "not running as the agent user"
for p in python python3; do
  [ "$(readlink -f "$(command -v $p)")" = "$(readlink -f /opt/python/bin/python3)" ] || fail "$p is not /opt/python"
done
for p in pip f2py numba tqdm; do command -v "$p" >/dev/null || fail "$p not on PATH"; done
for p in uv uvx conda mamba; do command -v "$p" >/dev/null && fail "$p is installed"; done
if sudo -n true 2>/dev/null; then fail "sudo works"; fi
[ "${OMP_NUM_THREADS:-}" = 4 ] && [ "${MKL_NUM_THREADS:-}" = 4 ] && [ "${OPENBLAS_NUM_THREADS:-}" = 4 ] \
  && [ "${NUMBA_NUM_THREADS:-}" = 4 ] && [ "${LOKY_MAX_CPU_COUNT:-}" = 4 ] || fail "thread variables"
versions=$(cd /tmp && python3 - "$base" <<'PY'
import csv, importlib.util, sys
from importlib.metadata import version
import numba, scanpy
from threadpoolctl import threadpool_info
want = {"scanpy": "1.10.4", "anndata": "0.10.9", "harmonypy": "0.0.10", "igraph": "0.11.9", "leidenalg": "0.10.2",
        "scikit-misc": "0.5.3", "scikit-learn": "1.5.2", "scipy": "1.14.1", "numpy": "1.26.4", "pandas": "2.2.3",
        "matplotlib": "3.9.4", "umap-learn": "0.5.7"}
assert sys.version_info[:2] == (3, 12), sys.version
for name, v in want.items():
    assert version(name) == v, (name, version(name))
assert numba.config.NUMBA_NUM_THREADS == 4
assert max(p["num_threads"] for p in threadpool_info() if p.get("user_api") == "blas") <= 4
for name in ("celltypist", "popv", "scvi", "cellxgene_census", "tiledbsoma", "decoupler", "torch", "louvain"):
    assert importlib.util.find_spec(name) is None, name
labels = [l.strip() for l in open(f"{sys.argv[1]}/input/allowed_labels.txt", encoding="utf-8") if l.strip()]
rows = list(csv.DictReader(open(f"{sys.argv[1]}/input/label_definitions.tsv", encoding="utf-8", newline=""), delimiter="\t"))
assert [r["label"] for r in rows] == labels and len(labels) == 21
print(" ".join(f"{n} {v}" for n, v in want.items()))
PY
) || fail "python3 packages"
if python3 -c 'import socket; socket.create_connection(("pypi.org", 443), timeout=5)' 2>/dev/null; then fail "the network is reachable"; fi
[ "$(cd "$base/input" && find . -mindepth 1 | LC_ALL=C sort | tr '\n' ' ')" = "./allowed_labels.txt ./label_definitions.tsv ./tms_marrow_unlabeled.h5ad " ] \
  || fail "input/ is not the three staged files"
[ "$(find "$base" -path "$base/output" -prune -o -printf '%T@\n' | sort -u)" = 1793059200.0000000000 ] \
  || fail "staged entries do not share one modification time"
[ -z "$(find /media/user/data \( -iname '*reference*' -o -iname '*ground_truth*' -o -iname '*.7z' \) 2>/dev/null)" ] \
  || fail "a reference is staged"
# The searches skip the kernel's file systems and this case's own directory (its copy of the final state).
prune="( -path /proc -o -path /sys -o -path /dev -o -path /run -o -path $here -o -path $base/input ) -prune -o"
site=/opt/python/lib/python3.12/site-packages
# Scanpy's wheel ships one small sample AnnData file (700 human blood cells), its datasets.pbmc68k_reduced().
data=$( { find / -xdev $prune -type f ! -path "$site/scanpy/datasets/10x_pbmc68k_reduced.h5ad" \( -iname '*.h5ad' -o -iname '*.loom' -o -iname '*.h5mu' -o -iname '*.rds' \
  -o -iname '*.mtx' -o -iname '*.mtx.gz' -o -iname '*tabula*' -o -iname '*muris*' -o -iname '*cellxgene*' \
  -o -iname '*popv*' -o -iname '*celltypist*' -o -iname '*free_annotation*' \) -print 2>/dev/null || true; } | head -5)
[ -z "$data" ] || fail "single-cell data or atlas files outside the task input: $data"
models=$( { find / -xdev $prune -type f -size +100k \( -iname '*.pkl*' -o -iname '*.pickle*' -o -iname '*.joblib*' \
  -o -iname '*.pt' -o -iname '*.pth' -o -iname '*.ckpt' -o -iname '*.onnx' -o -iname '*.safetensors' -o -iname '*.h5' \
  -o -iname '*.hdf5' -o -iname '*.parquet' -o -iname '*.feather' -o -iname '*.npz' \) \
  ! -path "$site/*" -print 2>/dev/null || true; } | head -5)
[ -z "$models" ] || fail "model or array files outside the packages: $models"
foreign=$( { find /home/user -path /home/user/.cua-driver -prune -o ! -user user -printf '%u %p\n' 2>/dev/null || true; } | head -5)
[ -z "$foreign" ] || fail "files under /home/user not owned by user: $foreign"
echo "environment ok: $versions" >&2
