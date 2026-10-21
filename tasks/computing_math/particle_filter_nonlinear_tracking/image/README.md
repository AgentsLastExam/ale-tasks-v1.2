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

The script checks all downloads before moving them into the three asset roots,
restores the wrapper's executable permission, and refuses to overwrite existing
roots. These local files are still unversioned
ALE assets: use ALE's asset checkpoint and private publication workflow before
claiming reportable runs. The oracle copies reference outputs and tests scoring;
it does not establish an independent solver-feasible solution.
