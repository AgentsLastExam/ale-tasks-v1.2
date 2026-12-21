#!/usr/bin/env bash
# Linux VM image of engineering/gcode on vm-ubuntu24-base. Runs as root in the build VM with
# environment/ as cwd and the network open (task-authoring.md).
#
# Offline software in assets/softwares/ (g2 only, mirrored to the Task's asset dataset):
#   freecad_1_1_3/FreeCAD_1.1.3-Linux-x86_64-py311.AppImage
#     github.com/FreeCAD/FreeCAD/releases/tag/1.1.3, the AppImage v1.1's VM ran (same sha256).
#   cpython_3_14_3/cpython-3.14.3+20260325-x86_64-unknown-linux-gnu-install_only.tar.gz
#     python-build-standalone release 20260325 (github.com/astral-sh/python-build-standalone),
#     the interpreter under v1.1's /opt/ale-cam/python (its BUILD file reads 20260325).
#   linuxcnc_2_9_10/*.deb
#     the five Debian archives v1.1's assets/linuxcnc-runtime.json pins by URL and sha256.
#   native_stock/native-stock
#     v1.1's tested CAMotics stock backend, /opt/ale-cam/native-stock of v1.1's image
#     (agentslastexam/ale-ubuntu22-docker:v1.1), which v1.1 built with its
#     scripts/build_stock_from_sources.sh (CAMotics e84665f, cbang f91bf30, its two patches and
#     driver) on Ubuntu 22.04. It links only libc, libstdc++, libm, libgcc_s, libz, libbz2 and
#     libexpat, so it runs unchanged here; a fresh build of that recipe on 22.04 also links
#     libre2.so.9, which Ubuntu 24.04 does not have.
set -euo pipefail
# Progress goes to stdout; stderr carries only the failing step, which ALE reports.
exec 3>&2 2>&1
trap 'echo "build.sh:$LINENO: $BASH_COMMAND exited $?" >&3' ERR
export DEBIAN_FRONTEND=noninteractive
BASE=/media/user/data/agenthle/engineering/gcode/125162_319
SOFTWARE=assets/softwares
APPIMAGE=$SOFTWARE/freecad_1_1_3/FreeCAD_1.1.3-Linux-x86_64-py311.AppImage
CPYTHON=$SOFTWARE/cpython_3_14_3/cpython-3.14.3+20260325-x86_64-unknown-linux-gnu-install_only.tar.gz
DEBS=$SOFTWARE/linuxcnc_2_9_10
NATIVE_STOCK=$SOFTWARE/native_stock/native-stock
CAM=/opt/ale-cam
FREECAD=/opt/ale-freecad

# ---- common tools: the set every v1.1 Linux Task gets ----
# /usr/local goes back to root: the base unpacks Node there with the tarball's uid 1000, the
# agent account, and root's PATH finds python3 there (AgentsLastExam/ale#135).
apt-get update
apt-get install -y --no-install-recommends \
    file unzip zip p7zip-full xz-utils bzip2 jq bc ripgrep tree sqlite3 poppler-utils \
    xdotool wmctrl xxd
# ---- end of the common tools ----
# bubblewrap: the replay runs LinuxCNC's rs274 in it (nc_replay.py). xvfb and xauth: xvfb-run
# gives the preview's FreeCAD a display when the caller has none, as in the verifier.
# libedit2 and libtirpc3t64: the system libraries rs274 takes from the host. binutils: strings,
# which three v1.1 configs ran on project files.
apt-get install -y --no-install-recommends bubblewrap xvfb xauth libedit2 libtirpc3t64 binutils
rm -rf /var/lib/apt/lists/*
chown -R root:root /usr/local

# Unprivileged user namespaces, which bwrap needs for the agent and the verifier's replay
# account, as on v1.1's Ubuntu 22.04 VM: Ubuntu 24.04's kernel refuses them to programs without
# an AppArmor profile that allows them (kernel.apparmor_restrict_unprivileged_userns), and this
# VM loads no AppArmor policy (securityfs is not mounted), so a profile for bwrap cannot apply.
echo "kernel.apparmor_restrict_unprivileged_userns = 0" > /etc/sysctl.d/60-ale-userns.conf
sysctl -w kernel.apparmor_restrict_unprivileged_userns=0

# ---- FreeCAD 1.1.3 with the CAM workbench, extracted (no FUSE needed) ----
echo "3a853eb69ee595f779f2255dbf80a765926981d8ff68903cefee4dfb03a8f5ef  $APPIMAGE" | sha256sum -c -
scratch=$(mktemp -d /var/tmp/freecad.XXXXXX)
install -m 0755 "$APPIMAGE" "$scratch/FreeCAD.AppImage"
(cd "$scratch" && ./FreeCAD.AppImage --appimage-extract >/dev/null)
rm -rf "$FREECAD"
mv "$scratch/squashfs-root" "$FREECAD"
rm -rf "$scratch"
chown -R root:root "$FREECAD"
chmod -R u+rwX,go+rX,go-w "$FREECAD"
# freecad (GUI) and freecadcmd (console) on PATH; AppRun sets FreeCAD's own Python up.
cat > /usr/local/bin/freecad <<'SH'
#!/bin/sh
exec /opt/ale-freecad/AppRun "$@"
SH
cat > /usr/local/bin/freecadcmd <<'SH'
#!/bin/sh
exec /opt/ale-freecad/AppRun freecadcmd "$@"
SH
chmod 0755 /usr/local/bin/freecad /usr/local/bin/freecadcmd

# ---- the CAM runtime at /opt/ale-cam, as v1.1's runtime.json describes it, root-owned ----
install -d -m 0755 "$CAM"
# One Python 3.14.3 (v1.1's collision interpreter): v1.1's geometry lock
# (requirements-native-lock.txt) plus rtree 1.4.1, which v1.1's environment had, and the
# standard package layer at versions that keep that lock's numpy and scipy.
echo "18270c5a7b1a572599df5e68b497ba5254811dac43ba6f542245807d821fcb44  $CPYTHON" | sha256sum -c -
install -d -m 0755 "$CAM/python"
tar -xzf "$CPYTHON" -C "$CAM/python" --strip-components=1 --no-same-owner
PIP_DISABLE_PIP_VERSION_CHECK=1 "$CAM/python/bin/python3" -m pip install --no-cache-dir \
    numpy==2.5.3 scipy==1.18.1 trimesh==5.1.0 shapely==2.1.2 python-fcl==0.7.0.10 cython==3.3.0 \
    rtree==1.4.1 \
    pandas==3.1.1 matplotlib==3.11.2 openpyxl==3.1.5 pyyaml==6.0.3
PIP_DISABLE_PIP_VERSION_CHECK=1 "$CAM/python/bin/python3" -m pip check
# The agent's single interpreter: python, python3 and pip are this one (v1.1 agents used it
# for trimesh and fcl and missed matplotlib in it). Ubuntu's python3.12 stays at /usr/bin.
for name in python python3 pip pip3; do
    ln -sfn "$CAM/python/bin/$name" "/usr/local/bin/$name"
done
# Console scripts the packages install, on the agent's PATH.
for name in cython cythonize trimesh f2py numpy-config; do
    if [ -x "$CAM/python/bin/$name" ]; then ln -sfn "$CAM/python/bin/$name" "/usr/local/bin/$name"; fi
done

# LinuxCNC 2.9.10's rs274 and its private libraries, extracted from the pinned archives by
# v1.1's installer, which checks every archive and the interpreter's sha256.
"$CAM/python/bin/python3" -I cam-runtime/install_interpreter.py \
    --manifest cam-runtime/linuxcnc-runtime.json --package-cache "$DEBS" --destination "$CAM/linuxcnc"

echo "6e232c92c34b7b2b6515ec77cfd010d853f376661449841fa92050b7c234af0c  $NATIVE_STOCK" | sha256sum -c -
install -m 0755 "$NATIVE_STOCK" "$CAM/native-stock"

cat > "$CAM/runtime.json" <<JSON
{
  "freecad": "$FREECAD/AppRun",
  "interpreter_runtime": "$CAM/linuxcnc",
  "collision_python": "$CAM/python/bin/python3",
  "stock_binary": "$CAM/native-stock"
}
JSON
chown -R root:root "$CAM"
chmod -R u+rwX,go+rX,go-w "$CAM"

# ---- the v1.1 task directory ----
# input/ from the v1.1 data release; software/ is the public helpers v1.1's setup copied from its
# source (2e91edd), with this rebuild's changes (overrides/software, see task.toml), and the
# preview configuration it wrote; output/ starts empty. All owned by the agent.
install -d -m 0755 /media/user /media/user/data
install -d -o user -g user -m 0755 /media/user/data/agenthle /media/user/data/agenthle/engineering \
    /media/user/data/agenthle/engineering/gcode "$BASE"
cp -r assets/base/125162_319/input "$BASE/input"
cp -r overrides/software "$BASE/software"
cat > "$BASE/software/preview.json" <<JSON
{"freecad": "$FREECAD/AppRun", "interpreter_runtime": "$CAM/linuxcnc", "collision_python": "$CAM/python/bin/python3", "stock_binary": "$CAM/native-stock", "source_document": "$BASE/input/blank.FCStd", "library_root": "$BASE/input/tool-library"}
JSON
install -d "$BASE/output"
chown -R user:user "$BASE"
find "$BASE" -type d -exec chmod 0755 {} +
find "$BASE" -type f -exec chmod 0644 {} +

# ---- smoke tests, as the agent with a scratch HOME and no display ----
# check_runtime.py (v1.1's setup check), the agent's Python, FreeCAD's CAM workbench and its
# bundled OpenCAMLib, then the whole preview on a one-move project: FreeCAD's LinuxCNC export,
# rs274 in bubblewrap, the FCL safety replay and the CAMotics stock.
smoke=$(runuser -u user -- mktemp -d /var/tmp/gcode-smoke.XXXXXX)
cp smoke/air.FCMacro "$smoke/air.FCMacro"
runuser -u user -- env -u DISPLAY HOME="$smoke" MPLCONFIGDIR="$smoke/mpl" \
    python3 "$BASE/software/check_runtime.py" "$BASE/software/preview.json" \
    "$BASE/input/geometry/machining-region.json"
runuser -u user -- env -u DISPLAY HOME="$smoke" MPLCONFIGDIR="$smoke/mpl" python3 - <<'PY'
import importlib.metadata as metadata
import io
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import fcl, numpy, openpyxl, pandas, rtree, scipy.spatial, shapely, trimesh, yaml  # noqa: E401,F401
from PIL import Image  # noqa: F401

assert sys.version_info[:3] == (3, 14, 3), sys.version
expected = {"numpy": "2.5.3", "scipy": "1.18.1", "trimesh": "5.1.0", "shapely": "2.1.2",
            "python-fcl": "0.7.0.10", "rtree": "1.4.1"}
for name, version in expected.items():
    assert metadata.version(name) == version, (name, metadata.version(name))
plt.plot([0, 1], [0, 1])
plt.savefig(io.BytesIO(), format="png")
print("python ok", sys.version.split()[0], numpy.__version__, matplotlib.__version__)
PY
cp smoke/console.py "$smoke/console.py"
chown user:user "$smoke/air.FCMacro" "$smoke/console.py"
runuser -u user -- env -u DISPLAY HOME="$smoke" freecadcmd "$smoke/console.py" > "$smoke/console.log" 2>&1 \
    || { tail -c 1500 "$smoke/console.log" >&3; exit 1; }
grep "freecad ok" "$smoke/console.log"
runuser -u user -- env -u DISPLAY HOME="$smoke" ALE_SMOKE_DIR="$smoke" BASE="$BASE" \
    xvfb-run -a freecad -u "$smoke/freecad.cfg" "$smoke/air.FCMacro" > "$smoke/air.log" 2>&1 || true
if [ ! -f "$smoke/air.FCStd" ]; then
    { echo "FreeCAD did not save the smoke project:"; ls -la "$smoke"; tail -c 1200 "$smoke/air.log"
      runuser -u user -- env -u DISPLAY HOME="$smoke" xvfb-run -a xdpyinfo 2>&1 | head -5; } >&3
    exit 1
fi
runuser -u user -- env -u DISPLAY HOME="$smoke" python3 "$BASE/software/preview_stock.py" \
    "$smoke/air.FCStd" "$smoke/preview" --config "$BASE/software/preview.json" > "$smoke/preview.json" \
    || { { echo "preview failed:"; tail -c 300 "$smoke/preview.json"
           echo "restrict=$(cat /proc/sys/kernel/apparmor_restrict_unprivileged_userns 2>&1)"
           echo "user-bwrap: $(runuser -u user -- bwrap --ro-bind / / true 2>&1; echo rc=$?)"
           tail -c 800 "$smoke/preview/export.log" "$smoke/preview/replay.log"
         } >&3 2>&1
         exit 1; }
python3 - "$smoke/preview.json" <<'PY'
import json, sys
summary = json.loads(open(sys.argv[1]).read().strip().splitlines()[-1])
assert summary["status"] == "native_replay_complete", summary
assert json.load(open(summary["result"]))["cutting"]["clear_exemptions"] >= 1
print("preview ok", summary["stock"])
PY
rm -rf "$smoke"
stray=$(find /home/user ! -user user -print)
if [ -n "$stray" ]; then
    echo "files in /home/user not owned by user:" >&3
    echo "$stray" >&3
    exit 1
fi
