# Linux slim candidate: inner-support setup probe

The Linux slimming script retained eight task trees, removed unrelated task
folders and removed six `reference.7z` files from the retained trees. Prior QEMU
checks on a candidate ran setup for the two BPMN tasks, k8s and scene2, captured
a desktop screenshot and checked several runtime paths. These checks did not
establish full application workflows or complete confidentiality.

The inner-support setup now stages its twelve original solver inputs from
`setup/assets/public/original_input` instead of copying them from the shared
image. The corresponding nine helpers and specifications are also staged.
Private draft #141, revision `2fa5446af97814e7f6ec2b1bd1c0a5f6bac007a9`,
contains all 21 files. The probe checks their pinned hashes and the setup
script before starting a guest, then the setup checks the input hashes and
imports the required Kratos modules at version 10.4.3. The local input checks
passed against a fresh ALE pull of that revision; the revised setup has not
been run on the slim candidate.

An offline disposable Linux container also ran the revised copy commands with
the pulled assets: all 16 resulting input files, four scripts and the source
manifest matched the staged bytes, and the output directory existed. The
container simulated the guest user, ownership commands and Kratos interpreter;
it did not test guest ownership, Kratos, QEMU, scoring or model behavior.

Provide an existing standalone candidate, dedicated disposable overlay directory,
verified setup assets, a compatible runner image and an ALE Python environment:

```sh
"$ALE_PYTHON" migration/v1.1/tests/linux_slim_inner_support_probe.py \
  --image "$VM_IMAGE" \
  --overlay-dir "$VM_OVERLAY_DIR" \
  --setup-assets "$INNER_SUPPORT_SETUP_ASSETS" \
  --runner-image "$ALE_QEMU_RUNNER"
```

The probe verifies paths and hashes of the public setup assets, supplies
`ALE_STAGE_DIR` as ALE does, runs the
unmodified setup in one VM, checks access as the solver user and verifies that
its QEMU container and overlay are removed. The base is mounted read-only. The
fixture provider identifies the base by metadata rather than disk hash;
`qemu-img check` still reads its metadata. A successful run would establish
setup only, not native model execution, grading, confidentiality or model parity.

The QEMU runner used by the engine adds guestd network forwarding to its base
entrypoint. That compatible runner must exist in the selected Docker daemon;
the older base image alone is not equivalent. The candidate image requires a
complete integrity check and task-by-task qualification before publication.
