# Draft reconstruction of released project assets

This materializer stages the selected v1.1 Celeste project and its private
reference into separate ALE image and verifier assets. By default, six native
runtime files must still be supplied from the original VM. An experimental
source mode stages the native build inputs instead; its Dockerfiles have not
yet been built or validated end to end. The
original evaluator has been checked on an empty submission and, with native
Ardour disabled, on a small linked-media fixture. A valid positive fixture,
full ALE validation, other symlink cases and same-model parity are still
outstanding.

The retained v1.1 variant-0 Codex/atlas-alpha runs scored 0.5002573211114025
on QEMU (`20261017_060125`) and 0.5086389440712239 on GCloud
(`20261018_013940`), against release task revision
`sha256:6021a19e9fa20026561237dd275af5ac1d0a0d6a9356fd07b0b4f79690caff4e`.
Their `eval_result.json` files record successful evaluation, but their event
logs say `output_gather_skipped` because `output_path_unconfigured`; the local
`output/` directories are empty. The QEMU trajectory calls its repair partial;
the GCloud trajectory describes a General MIDI replacement, 21 rendered stems,
and a mix. These trajectories include build/export commands, but the actual
evaluated projects, stems, and mix were not retained and have not been replayed.
Neither score is full credit, and neither log by itself supplies an oracle.
The evaluator also checks the native reopened project and independently rendered
stems, so the private reference WAVs alone are not a complete valid fixture.

To repeat the small capture/restore comparison, run the following from an ALE
checkout with the directory-selection and missing-root changes, pointing to
this task repository and the frozen v1.1 source checkout:

```sh
ALE_V11_SOURCE_REPO=/path/to/v1.1 TMPDIR=/dev/shm \
  uv run --with numpy==1.26.4 --with soundfile==0.14.0 --with mido==1.3.3 \
  python /path/to/ale-tasks-152/migration/v1.1/tests/project_capture_probe.py
```

The probe uses the real project and audio-delivery checks on synthetic files;
it disables native Ardour and does not call the model judge.

From a clean task copy, run `materialize_assets.py` with `py7zr==1.0.0`,
`gcloud` authenticated for the v1.1 release bucket, and the release password
in `ALE_REFERENCE_ARCHIVE_PASSWORD`. Set `ALE_V11_PROJECT_RUNTIME_DIR` to the
VM's `/opt/ale-ardour` tree. The script checks all six required helper files
against the frozen VM hashes. It refuses to overwrite existing task assets.

For the experimental source build, set `ALE_V11_PROJECT_SOURCE_RUNTIME=1`
instead of `ALE_V11_PROJECT_RUNTIME_DIR`. From a clean task copy, materialize
the assets, then use `image/Dockerfile.source` and `verify/Dockerfile.source`
as their respective `Dockerfile` files. Both build the native helpers from
source; neither requires the VM runtime. The shared build stage is structured
for Docker layer reuse. The mode has passed a synthetic asset-materialization
test with 212 public files and 20 isolated private references; real release
materialization, the full image builds, and task validation remain pending.

The 202 input files use SHA-256 values from the v1.1 source manifest. The ten
public scripts are SHA-256 pinned after comparison with release object
metadata. Release downloads use pinned GCS object generations and both size
and hash checks. The encrypted reference archive is checked against its pinned
GCS MD5 and size; its 20 extracted stem files are checked against the archive's
member sizes and CRCs. References are never placed in the solver image. A copy
of the source project is staged as the verifier baseline. No oracle asset is
provided because a valid complete migration fixture is not available.

The public input cache defaults to a directory under `ALE_CACHE_DIR` or
`~/.cache/ale`. Set `ALE_V11_PROJECT_CACHE_DIR` to select a different cache,
`ALE_V11_PROJECT_WORKERS` for 1–8 download workers (default 2), and optionally
`ALE_V11_PROJECT_RELEASE_DIR` for an existing `input/` and `software/` tree.
`ALE_V11_PROJECT_REFERENCE_ARCHIVE` may point to a local encrypted release
archive; its contents are checked just like a download. Materialize on the same
filesystem as the cache to let verified public files be hard linked.

A small test exercised real GCS files, private-reference extraction with a
synthetic archive, baseline sharing, the six VM helper hashes and rejection of
corrupted caches and existing assets. The complete release archive has not yet
been downloaded and compared with the current verifier references.

## FluidSynth plugin source draft

`native/rebuild_fluid_source.py` downloads three Ardour 6.9 source files,
checks their SHA-256 hashes, and reconstructs the private FluidSynth plugin
source and LV2 metadata. The metadata bytes match the VM files. The source
changes its URI and enables FluidSynth's dynamic sample loading, as observed
in the VM plugin. Set `ALE_V11_ARDOUR_SOURCE_DIR` to a directory containing the
three pinned upstream files to reconstruct without network access; the script
will refuse changed inputs or an existing output directory.

For example, with the Ubuntu Jammy `libfluidsynth-dev` 2.2.5-1 and `lv2-dev`
1.18.2-1 packages, a C++ compiler and `pkg-config` installed:

```sh
python3 native/rebuild_fluid_source.py /tmp/fluid-plugin
c++ -O2 -fPIC -shared -DHAVE_LV2_1_10_0 $(pkg-config --cflags fluidsynth) \
  /tmp/fluid-plugin/a-fluid-dynamic.cc $(pkg-config --libs fluidsynth) \
  -o /tmp/fluid-plugin/a-fluidsynth.so
c++ -O2 native/test-fluid.cpp -ldl -o /tmp/test-fluid
/tmp/test-fluid /path/to/vm/a-fluidsynth.so /path/to/soundfont.sf2 /tmp/vm.raw
/tmp/test-fluid /tmp/fluid-plugin/a-fluidsynth.so /path/to/soundfont.sf2 /tmp/rebuilt.raw
cmp /tmp/vm.raw /tmp/rebuilt.raw
```

The test host sends notes, expression, pitch bend, and sustain events and
checks that output is finite and non-silent. Using the same FluidSynth library
from the VM and the TimGM6mb soundfont, the reconstructed plugin produced
the same samples as the VM plugin for this sequence. The host emitted GLib
warnings in both runs. This is a limited plugin test, not a full Ardour project
replay or proof of complete behavioral equivalence.

## Export readiness interposer draft

`native/export_ready.c` reconstructs the VM interposer's observed x86-64
System V calling convention: it resolves Ardour's export-handler method,
waits six seconds on its first call, and forwards both hidden-return storage
and session pointers. It exits with status 70 if the next symbol is missing.
`native/with-env` is the original VM environment wrapper, checked against the
VM hash in `asset-sources.json`.

The interposer's ABI and one-time delay can be checked against the VM library
using the small C++ stub and client in `native/test-export-ready.cpp`:

```sh
build_dir=$(mktemp -d)
cc -O0 -fPIC -shared native/export_ready.c -ldl -o "$build_dir/export_ready.so"
c++ -O2 -fPIC -shared -DBUILD_STUB native/test-export-ready.cpp \
  -o "$build_dir/libready_test_stub.so"
c++ -O2 native/test-export-ready.cpp -L"$build_dir" -lready_test_stub \
  '-Wl,-rpath,$ORIGIN' -o "$build_dir/test-export-ready"
LD_PRELOAD=/path/to/vm/export_ready.so "$build_dir/test-export-ready"
LD_PRELOAD="$build_dir/export_ready.so" "$build_dir/test-export-ready"
```

Both libraries passed this stub test and the missing-symbol exit check. The
test is not a real Ardour export or complete task parity check.

## Batch export helper source draft

`native/rebuild_batch_headers.py` extracts 419 Ardour and PBD headers from
Ubuntu's Ardour 6.9 source archive after checking its pinned SHA-256. It can
download the archive or use a local copy supplied by
`ALE_V11_ARDOUR_ARCHIVE`; it rejects corrupt inputs, symlinks and existing
output directories. The original helper source and build script are included
in the release's software assets and are also under `verify/scripts`.

On Ubuntu 22.04, with Ardour 6.9, the corresponding development packages for
Boost, GLib, glibmm, sigc++, and libxml2, GCC 11, and pkg-config installed:

```sh
python3 native/rebuild_batch_headers.py /tmp/ardour-headers
python3 ../verify/scripts/build_batch_helper.py --headers /tmp/ardour-headers \
  --library-dir /usr/lib/ardour6 --output /tmp/batch_export.so
```

Using the VM's GCC 11 toolchain and Ardour libraries with the pinned Ubuntu
headers, this compiled successfully after checking all six required Ardour
symbols. The reconstructed binary requires the same C++ runtime symbol
versions as the VM binary. The following compares both libraries using a mock
Ardour/PBD API, including two outputs and failure cases:

```sh
python3 native/test_batch_rebuild.py --headers /tmp/ardour-headers \
  --vm-library /path/to/vm/batch_export.so --rebuilt-library /tmp/batch_export.so
```

All seven mock cases matched. A real Ardour export, complete task-level
parity, and validation of the source-build images remain outstanding.
