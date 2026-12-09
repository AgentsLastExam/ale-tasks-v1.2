#!/usr/bin/env bash
# Build v1.1's three native Ardour helpers from source into /opt/ale-ardour, byte for byte the
# files v1.1's VM had except the shim's wait (every output is checked against the SHA-256 below,
# v1.1's files against the VM's):
#   lv2/a-fluid-dynamic.lv2  "Private Fluid Synth Dynamic": Ardour 6.9's ACE Fluid Synth with its
#                            own URI (urn:private:r08:fluid-dynamic) and FluidSynth's dynamic
#                            sample loading on, so a soundfont's samples load when a preset is
#                            selected instead of all at once.
#   lib/export_ready.so      LD_PRELOAD shim: waits before Ardour's first export starts, so
#                            plugins that load their samples in the background are ready. v1.1's
#                            waited 6 s; the shim built from the same source and installed here
#                            waits EXPORT_READY_SECONDS (60 s), since 21 instruments take 10-30 s
#                            to load a soundfont in SF3 format.
#   lib/batch_export.so      ARDOUR_BATCH_HELPER: exports several port sets in one export pass
#                            (v1.1's native_batch_export.cc, built by build_batch_helper.py).
# Sources: Ubuntu's Ardour 6.9 source archive (pinned), export_ready.c and the two batch files
# here; compiler: Ubuntu 22.04's GCC 11.4.0. Build-only packages are removed afterwards. The
# solver's and the verifier's images build the same files.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
dest=/opt/ale-ardour
work=$(mktemp -d)
cd "$work"

build_packages=""  # installed here and removed again at the end
for package in libfluidsynth-dev pkg-config libboost-dev libglib2.0-dev libxml2-dev \
        libglibmm-2.4-dev libsigc++-2.0-dev; do
    dpkg-query -W -f='${Status}' "$package" 2>/dev/null | grep -q 'install ok installed' \
        || build_packages="$build_packages $package"
done
apt-get update
DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    libfluidsynth-dev pkg-config libboost-dev libglib2.0-dev libxml2-dev \
    libglibmm-2.4-dev libsigc++-2.0-dev
# The VM's plugin was compiled against an unpacked lv2-dev 1.18.2 (its include path is in the binary).
apt-get download lv2-dev=1.18.2-1
mkdir -p build/prefix && dpkg -x lv2-dev_1.18.2-1_amd64.deb build/prefix

curl -fsSL --retry 5 -o ardour.tar.xz \
    https://archive.ubuntu.com/ubuntu/pool/universe/a/ardour/ardour_6.9.0+ds0.orig.tar.xz
echo "398dcaf9cdb738ddf9959cd9c52975b798b0b2d9add23ac2648071e689f70802  ardour.tar.xz" | sha256sum -c -
tar -xJf ardour.tar.xz Ardour-6.9.0/libs/plugins/a-fluidsynth.lv2 \
    Ardour-6.9.0/libs/ardour/ardour Ardour-6.9.0/libs/pbd/pbd

python3 - <<'PY'
from pathlib import Path
source = Path("Ardour-6.9.0/libs/plugins/a-fluidsynth.lv2")
old_uri, new_uri = "urn:ardour:a-fluidsynth", "urn:private:r08:fluid-dynamic"
setting = '\tfluid_settings_setint (self->settings, "synth.threadsafe-api", 0);'
code = (source / "a-fluidsynth.cc").read_text()
assert code.count(old_uri) == 1 and code.count(setting) == 1
code = code.replace(old_uri, new_uri).replace(
    setting, setting + '\n\tfluid_settings_setint (self->settings, "synth.dynamic-sample-loading", 1);')
Path("a-fluid-dynamic.cc").write_text(code)
ttl = (source / "a-fluidsynth.ttl.in").read_text()
Path("a-fluidsynth.ttl").write_text(
    ttl.replace(old_uri, new_uri).replace("ACE Fluid Synth", "Private Fluid Synth Dynamic"))
manifest = (source / "manifest.ttl.in").read_text()
Path("manifest.ttl").write_text(manifest.replace(old_uri, new_uri).replace("@LIB_EXT@", ".so"))
PY
g++ -O2 -fPIC -shared -DHAVE_LV2_1_10_0 -Ibuild/prefix/usr/include $(pkg-config --cflags fluidsynth) \
    a-fluid-dynamic.cc $(pkg-config --libs fluidsynth) -o a-fluidsynth.so

cp "$here/export_ready.c" export_ready.c
# v1.1's 6 s shim, built only to check the source against v1.1's file; the installed shim waits
# EXPORT_READY_SECONDS.
gcc -O0 -fPIC -shared export_ready.c -ldl -o export_ready_v11.so
gcc -O0 -fPIC -shared -DEXPORT_READY_SECONDS="${EXPORT_READY_SECONDS:-60}" export_ready.c -ldl \
    -o export_ready.so

mkdir headers
cp -r Ardour-6.9.0/libs/ardour/ardour headers/ardour
cp -r Ardour-6.9.0/libs/pbd/pbd headers/pbd
cp "$here/native_batch_export.cc" "$here/build_batch_helper.py" .
python3 build_batch_helper.py --headers headers --library-dir /usr/lib/ardour6 \
    --output "$work/batch_export.so" > /dev/null

sha256sum -c - <<'SUMS'
7539133c23a14a52f159cd941f75efe3aec6311da0f1e34fed472c295cb7009f  a-fluidsynth.so
dd6853de1b0a9d86e18f24dc880e721f2f4c47a8dd9dd77c6fdd6c1b8303ec73  a-fluidsynth.ttl
3c55b5868a09b8dbafbcfc98da4c839db1ecf0bf543b70f5772075037e32a19d  manifest.ttl
df4f19cc63b3f57626c689f9e52880f63924ca06f594a31caa19e88aa07e9f2c  export_ready_v11.so
ef095d8a1d09bf34cbca6e8f68190288daca7d7df0315753ada2ddd6506f83dd  export_ready.so
00ecb8740bebbaa7553dcd54c17440fc917b0013f32681a1a59ad2920e85739b  batch_export.so
SUMS

install -d -m 0755 "$dest/lib" "$dest/lv2/a-fluid-dynamic.lv2"
install -m 0755 export_ready.so batch_export.so "$dest/lib/"
install -m 0755 a-fluidsynth.so "$dest/lv2/a-fluid-dynamic.lv2/"
install -m 0644 a-fluidsynth.ttl manifest.ttl "$dest/lv2/a-fluid-dynamic.lv2/"

cd /
rm -rf "$work"
[ -z "$build_packages" ] || DEBIAN_FRONTEND=noninteractive apt-get purge -y --auto-remove $build_packages
rm -rf /var/lib/apt/lists/*
