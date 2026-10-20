# Scene2 Linux image slimming: launcher dependency

## Follow-up: actual integration-image launcher

The earlier scenario below used the frozen source's generated launcher. A
subsequent single-file read of the already mounted, read-only integration
image `linux-ale-contract-probe-py312-standalone.qcow2` found a different
launcher: it resolves its own directory and executes the adjacent
`computer_use_benchmark_bundle/run_scene.sh`. The two files' SHA-256 values are
`b0f8ec55db731098f07717e87170fd893b9b7eadd53fb833e876adcbe9834ba3` and
`6f6e750bb9bbe4be5ad3a753d89fb5acba59464039d61be7420656737fc8c5a0`.
The latter locates its task and containers relative to its own directory,
selects a regular `slicer_*.simg`, and binds its task directory to `/task`.
The frozen generator's absolute-path failure therefore does **not** describe
this inspected integration image. It is not the final slim candidate.

The image's stat-map and 1 mm mask each have identical SHA-256 values between
the visible input tree and the bundle input tree. Its Slicer image is a regular
8,658,481,183-byte file; only its metadata was inspected. With the exact two
small integration-image scripts, current setup, synthetic inputs and image,
`migration/v1.1/tests/scene2_relative_launcher_probe.py --launcher PATH --runner PATH`
passed `--dry-run` after removing the synthetic source tree: it selected the
episode image and bound the episode task directory. The optional paths must
point to scripts with the two hashes above. With no arguments, the same probe
uses controlled stubs and can run without image files; its successful result
only validates the stub scenario. Both modes passed locally. The runtime was a dummy,
so this does not validate actual Apptainer, Slicer or a desktop. No task code
change was warranted by this evidence.

The final slim candidate still requires inspection of these same two files and
their hashes, and the real-QEMU checks below. Do not infer that candidate's
launcher bytes or GUI behavior from this separate integration disk.

## Earlier frozen-generator scenario

The frozen v1.1 base variant at `c53bb8d57a8cb456db207377a9901bcefb364ec1`
generates `software/launch_gui.sh` that calls
`/home/user/brain_science/computer_use_benchmark_bundle/run_scene.sh` with the
`scene2_resample` argument. The migrated setup copies that launcher verbatim
from the image's scene2 software tree, while also copying a separate bundle and
the Slicer 5.0.3 image into the episode's software tree. The frozen and
migrated scoring scripts are byte-identical; the scorer reads the mutable
`input/statmap_z_2mm.nii.gz`, submitted output and staged reference statistics.

A small synthetic test used the exact frozen launcher shape and the current
setup script. With the episode Slicer image present but the historical raw
bundle absent, the copied launcher exited 127. Restoring a stub historical raw
bundle made it run that bundle rather than the episode copy. Reproduce with
`python3 migration/v1.1/tests/scene2_frozen_launcher_probe.py`. The
existing setup isolation probe also passed on small files. These tests did not
boot QEMU or inspect the shared image; in particular, the actual candidate's
launcher may have been modified or redirected independently of the frozen
source. The historical candidate smoke checked that the episode image exists,
but did not launch Slicer, so it does not decide this question.

Before removing the historical raw bundle from a disposable final-image build:

1. Read the actual scene2 `launch_gui.sh` and `run_scene.sh`, resolve every
   path and symlink they use, and record hashes and exact required assets. Check
   whether the launcher uses the historical or episode bundle and whether the
   input scene matches the agent-visible files. Inspect the tree for references,
   outputs, other tasks and credentials before allowing it into a solver image.
2. If it still calls the historical path, either retain a reviewed minimal raw
   bundle there, or explicitly relocate the launcher and every dependency to the
   episode bundle and demonstrate equivalent behavior. Merely copying the Slicer
   image into the episode cannot establish that relocation. Avoid hard links
   that couple writable episode files to shared source ownership or content.
3. On a fresh disposable QEMU guest, validate launcher `--dry-run`, an actual
   Slicer GUI load of both volumes, an open/edit/save workflow, and untouched,
   oracle and partial submissions with fixed task, image and asset identities.
   Test agent-modified input since the original evaluator reads it. Verify
   Python 3.10 plus scorer packages, guestd, desktop, screenshot and the exact
   Apptainer/Singularity dependency. Measure setup time and storage if reflink
   falls back to copying the Slicer image.

The shared image, source/asset confidentiality, final QEMU validation and
same-model comparison remain open. The final slim VM image was not inspected;
no VM disk was modified.
