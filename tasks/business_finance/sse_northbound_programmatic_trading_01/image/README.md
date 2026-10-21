# Reconstruct v1.1 assets

The image contains the original input and software files. The verifier separately
uses two protected reference files. The manifest pins the SHA-256 of each file:
solver inputs come from the v1.1 task-data bucket, and references come from the
older task-data prefix after byte comparison with the decrypted v1.1 archive.
Access to both prefixes requires an authorized Google Cloud account.

From a clean Task folder with no materialized assets, run:

```bash
python3 image/materialize_assets.py
ale prepare .
ale validate .
```

The script checks all downloads before moving them into the stage asset roots,
and refuses to overwrite existing roots. It derives the oracle answers from the
positive fixtures in the original answer key; this tests the scoring path and is
not an independent solver-feasible solution. The task's private asset
draft is [#3](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/3)
at revision `10a2b150a9fc01dcc341b272f89bfdc665265766`. Full container
validation of the current artifact selection remains pending.
