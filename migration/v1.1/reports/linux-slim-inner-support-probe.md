# Linux slim candidate: inner-support setup probe

The Linux slimming script retained eight task trees, removed unrelated task
folders and removed six `reference.7z` files from the retained trees. Prior QEMU
checks on a candidate ran setup for the two BPMN tasks, k8s and scene2, captured
a desktop screenshot and checked several runtime paths. These checks did not
establish full application workflows or complete confidentiality.

The inner-support setup probe checks the task's input hashes and imports the
required Kratos modules at version 10.4.3. Its nine public setup files match
frozen v1.1 commit `c53bb8d57a8cb456db207377a9901bcefb364ec1`. Only the
probe's local input checks have passed; the inner-support setup has not been
run on the slim candidate.

Provide an existing standalone candidate, dedicated disposable overlay directory,
verified setup assets, a compatible runner image and an ALE Python environment:

```sh
"$ALE_PYTHON" migration/v1.1/tests/linux_slim_inner_support_probe.py \
  --image "$VM_IMAGE" \
  --overlay-dir "$VM_OVERLAY_DIR" \
  --setup-assets "$INNER_SUPPORT_SETUP_ASSETS" \
  --runner-image "$ALE_QEMU_RUNNER"
```

The probe verifies paths and hashes of the public setup assets, runs the
unmodified setup in one VM, checks access as the solver user and verifies that
its QEMU container and overlay are removed. The base is mounted read-only. The
fixture provider identifies the base by metadata rather than disk hash;
`qemu-img check` still reads its metadata. A successful run would establish
setup only, not native model execution, grading, confidentiality or model parity.

The QEMU runner used by the engine adds guestd network forwarding to its base
entrypoint. That compatible runner must exist in the selected Docker daemon;
the older base image alone is not equivalent. The candidate image requires a
complete integrity check and task-by-task qualification before publication.
