# Atlas Outpost variant-0 local scoring probe

`tests/atlas_outpost_scoring_probe.py` loads the original `evaluate` and its
helpers directly from Git commit `c53bb8d57a8cb456db207377a9901bcefb364ec1`,
checks the migrated scorer is byte-identical to that commit, and calls the
migrated `verify.main()`. The original session and ALE verification writer are
simulated; the actual scorer executes locally in each case.

Run with the frozen commit available in a local checkout and the original
variant-0 input directory:

```sh
python3 migration/v1.1/tests/atlas_outpost_scoring_probe.py \
  --source-repo "$V11_SOURCE_REPO" --input-dir "$ATLAS_INPUT_DIR"
```

A local run with hash-pinned original starter inputs gave the same original/ALE scores:
0 for the starter, 1 for the diagnostic oracle, and 0 when the blend was
missing. The diagnostic oracle generates files satisfying the text-based
scoring checks; it is not a completed Blender/Godot level. The test copies
four small starter files into a temporary directory and changes only that copy.

This does not exercise Windows, Blender, Godot, QEMU, file transport, or the
real ALE verification writer. It does not establish that the final shared VM
contains the input and application dependencies or that an agent solution works.
