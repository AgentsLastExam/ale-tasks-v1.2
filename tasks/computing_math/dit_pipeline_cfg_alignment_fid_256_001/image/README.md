# Reconstruct v1.1 assets

This Task uses the v1.1 inputs and software note, and a separate verifier with
the v1.1 hidden reference. The older bucket contains an earlier reference: the
materializer applies the local repair recorded in the v1.1 reference manifest,
then checks that its SHA-256 matches the decrypted v1.1 reference. The oracle
copies that reference, so it tests scoring rather than independent solvability.

With authorized Google Cloud access and `gcloud` installed, run from a clean
Task folder without existing asset roots:

```bash
python3 image/materialize_assets.py
ale prepare .
ale validate .
```

All source files and the repaired reference are hash checked before files are
moved into place. They are local, unversioned ALE assets and still need private
asset publication for normal reportable runs.
