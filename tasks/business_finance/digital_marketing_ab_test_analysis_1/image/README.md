# Reconstruct v1.1 assets

This Task's image needs its original input and software files. Its verifier and
oracle need reference files that must remain outside the solver image. The
versioned manifest pins the SHA-256 of every file: solver inputs come from the
v1.1 task-data bucket, and references come from the older task-data prefix after
byte comparison with the decrypted v1.1 reference archive. Access to both
prefixes requires an authorized Google Cloud account.

From a clean Task folder with no materialized assets, run:

```bash
python3 image/materialize_assets.py
ale prepare .
ale validate .
```

The script checks all downloads before moving them into the three asset roots
and refuses to overwrite existing roots. The complete private asset draft is
[#6](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/6),
at immutable revision `d3a82c5e65b62f899382d18cbca73b51a5ba0d7a`.
The oracle copies reference outputs and tests scoring; it does not establish an
independent solver-feasible solution. Full validation of the current artifact
selection is still pending.
