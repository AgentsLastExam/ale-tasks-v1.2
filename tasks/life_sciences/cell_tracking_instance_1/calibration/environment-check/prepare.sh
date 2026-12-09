#!/usr/bin/env bash
# Runs as the agent after solve.sh has put the reference composite in place; any failed check
# deletes the deliverables, so this case earns 1 only when the image is as the instruction says:
# the agent's one Python with the named packages at their versions, 4 threads, Cellpose's models
# offline from their default directory, the command-line tools on PATH, no network, no ground truth anywhere and the 30 frames.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
base=/media/user/data/agenthle/life_sciences/cell_tracking_instance_1/base
fail() { echo "environment check failed: $*" >&2; rm -rf "$base/output/01_RES" "$base/output/02_RES"; exit 0; }
[ "$(id -un)" = user ] || fail "not running as the agent user"
for p in python python3; do
  [ "$(readlink -f "$(command -v $p)")" = "$(readlink -f /opt/python/bin/python3)" ] || fail "$p is not /opt/python"
done
for p in pip cellpose tifffile f2py identify; do command -v "$p" >/dev/null || fail "$p not on PATH"; done
[ "${OMP_NUM_THREADS:-}" = 4 ] && [ "${MKL_NUM_THREADS:-}" = 4 ] && [ "${OPENBLAS_NUM_THREADS:-}" = 4 ] \
  && [ "${NUMBA_NUM_THREADS:-}" = 4 ] || fail "thread variables"
for m in cyto3 size_cyto3.npy cyto2torch_0 size_cyto2torch_0.npy nucleitorch_0 size_nucleitorch_0.npy; do
  [ -s "$HOME/.cellpose/models/$m" ] || fail "Cellpose model $m missing from $HOME/.cellpose/models"
done
scratch=$(mktemp -d)
versions=$(cd "$scratch" && MPLCONFIGDIR="$scratch" python3 - "$base" <<'PY'
import sys
from importlib.metadata import version
import numpy, PIL, tifffile, imagecodecs, scipy, skimage, matplotlib, cv2, torch
from cellpose import models
want = {"numpy": "2.2.6", "pillow": "11.0.0", "tifffile": "2024.8.30", "imagecodecs": "2026.11.11",
        "scipy": "1.15.3", "scikit-image": "0.25.2", "torch": "2.11.0+cpu", "cellpose": "3.1.1.3",
        "matplotlib": "3.11.2", "opencv-python-headless": "5.1.0.95"}
assert sys.version_info[:2] == (3, 12), sys.version
for name, v in want.items():
    assert version(name) == v, (name, version(name))
assert torch.get_num_threads() == 4, torch.get_num_threads()
for seq in ("01", "02"):
    frame = tifffile.imread(sys.argv[1] + f"/input/{seq}/t017.tif")
    assert frame.shape == (1024, 1024) and frame.dtype == numpy.uint8, seq
for t in ("cyto2", "nuclei"):
    models.Cellpose(gpu=False, model_type=t)
masks = models.Cellpose(gpu=False, model_type="cyto3").eval(frame, diameter=90, channels=[0, 0])[0]
assert 35 <= masks.max() <= 75, masks.max()
print(" ".join(f"{n} {version(n)}" for n in want), "cyto3 cells", masks.max())
PY
) || { rm -rf "$scratch"; fail "python3 packages"; }
rm -rf "$scratch"
if python3 -c 'import socket; socket.create_connection(("pypi.org", 443), timeout=5)' 2>/dev/null; then fail "the network is reachable"; fi
prune="( -path /proc -o -path /sys -o -path /dev -o -path /run -o -path $here ) -prune -o"
gt=$( { find / -xdev $prune \( -name 'man_track*' -o -name 'man_seg*' -o -iname '*_GT' -o -iname 'reference.7z' -o -iname '*huh7*' \) -print 2>/dev/null || true; } | head -5)
[ -z "$gt" ] || fail "ground truth files: $gt"
[ "$(find "$base/input" -type f | wc -l)" = 60 ] || fail "input frames"
[ "$(cd "$base/input" && find 01 -type f | LC_ALL=C sort | xargs cat | sha256sum | cut -d' ' -f1)" = 7cdff709cb1ad6aaf7c5eba409dc1662be84cebe08237d7af87b9e4758b1032b ] || fail "sequence 01 frames changed"
[ "$(cd "$base/input" && find 02 -type f | LC_ALL=C sort | xargs cat | sha256sum | cut -d' ' -f1)" = 40647ac5b98b4c1dd61fe2a893b3ee4e1d48eedd487615ba67d6b2185ca9e4c8 ] || fail "sequence 02 frames changed"
foreign=$( { find /home/user -path /home/user/.cua-driver -prune -o ! -user user -printf '%u %p\n' 2>/dev/null || true; } | head -5)
[ -z "$foreign" ] || fail "files under /home/user not owned by user: $foreign"
echo "environment ok: $versions" >&2
